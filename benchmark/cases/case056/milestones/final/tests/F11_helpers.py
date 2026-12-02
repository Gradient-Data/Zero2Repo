# feature: F11
"""Live analysis observations over the published CLI and LSP shells."""
import contextlib
import threading
from concurrent.futures import ThreadPoolExecutor
import json
import time
from pathlib import Path
from _helpers import LspClient, HelperError, file_uri, source_position, write_files
from F04_helpers import expression_type


@contextlib.contextmanager
def live_server(roots, *, settings=None):
    settings = {} if settings is None else settings
    def configuration(params):
        return [settings.get(item['section'], {}) for item in params['items']]
    with LspClient(['node', str(Path.cwd() / 'packages/velnora/langserver.index.js'), '--stdio'],
                   configuration=configuration, timeout=40) as client:
        client.initialize({'processId': None, 'rootUri': file_uri(roots[0]),
            'workspaceFolders': [{'uri': file_uri(r), 'name': r.name} for r in roots],
            'capabilities': {'workspace': {'configuration': True, 'workspaceFolders': True},
                'textDocument': {'hover': {'contentFormat': ['plaintext']},
                    'publishDiagnostics': {'versionSupport': True, 'tagSupport': {'valueSet': [1, 2]}}}},
            'initializationOptions': {'disablePullDiagnostics': True}})
        yield client


def live_diagnostics(client, uri, *, after=0, version=None, accept=lambda ds: True):
    result = client.diagnostics(uri, after=after, predicate=lambda p:
        (version is None or p.get('version') == version) and accept(p['diagnostics']))
    return result['diagnostics']


def live_rule(diagnostics, rule, *, severity=1, line=None):
    matches = [d for d in diagnostics if d.get('code') == rule and
               (line is None or d['range']['start']['line'] == line)]
    assert matches, (rule, line, diagnostics)
    assert all(d['severity'] == severity for d in matches), matches
    return matches


def live_hover(client, uri, text, marker, expected):
    result = client.at('textDocument/hover', uri, source_position(text, marker))
    assert result is not None, (uri, marker)
    contents = result['contents']
    assert contents['kind'] == 'plaintext', result
    # The hover's first line is the type/signature carrier; documentation is free.
    label, separator, actual_type = contents['value'].splitlines()[0].partition(': ')
    expected_label, _, expected_type = expected.partition(': ')
    assert separator and label == expected_label, result
    assert expression_type(actual_type) == expression_type(expected_type), result
    return result


def live_refresh(client, changes):
    client.notify('workspace/didChangeWatchedFiles', {'changes': [
        {'uri': file_uri(path), 'type': kind} for path, kind in changes]})


def watch_json(raw):
    text = raw.decode('utf-8')
    stripped = text.lstrip()
    if not stripped:
        return None
    try:
        value, end = json.JSONDecoder().raw_decode(stripped)
    except json.JSONDecodeError:
        return None
    return value, len(text[:len(text) - len(stripped) + end].encode('utf-8'))


def watch_until(process, cursor, accept):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        report, cursor = process.observe(watch_json, start=cursor, timeout=max(.01, deadline-time.monotonic()))
        assert isinstance(report['generalDiagnostics'], list), report
        if accept(report):
            return report, cursor
    raise HelperError('No watch report for requested state', process.evidence())


def watch_change(process, cursor, root, files, accept):
    # Directory-watch startup has no public readiness acknowledgement. Repeat
    # the same client save while observing, rather than imposing a startup time.
    stop = threading.Event()
    def save():
        while not stop.is_set():
            write_files(root, files)
            stop.wait(4)
    with ThreadPoolExecutor(max_workers=1) as executor:
        writer = executor.submit(save)
        try:
            return watch_until(process, cursor, accept)
        finally:
            stop.set()
            writer.result()  # A failed client write must never become absence.
