# feature: F12
"""Structured completion and signature observations over the shared LSP client."""
from _helpers import source_position, HelperError
import ast
import re
from F04_helpers import expression_type


def completion(client, uri, text, marker, *, occurrence=0, end=False, position=None):
    result = client.at('textDocument/completion', uri,
                       position or source_position(text, marker, occurrence=occurrence, offset=len(marker.rstrip('\n')) if end else 0),
                       extra={'context': {'triggerKind': 1}})
    if result is None:
        raise HelperError('Completion request returned null', {'uri': uri, 'marker': marker})
    items = result.get('items') if isinstance(result, dict) else result
    if not isinstance(items, list):
        raise HelperError('Completion result has no item list', result)
    return items


def item(items, label):
    matches = [entry for entry in items if entry.get('label') == label]
    assert matches, (label, [entry.get('label') for entry in items])
    return matches[0]


def signature(client, uri, text, marker, *, occurrence=0, end=False):
    return client.at('textDocument/signatureHelp', uri,
                     source_position(text, marker, occurrence=occurrence, offset=len(marker) if end else 0))


def signature_type(label):
    # The label contains the callable display; it may also name the callable.
    match = re.search(r'\([^()]*\)\s*->\s*.+$', label)
    assert match, label
    return expression_type(match[0])


def parameter_label(sig, parameter):
    label = parameter['label']
    if isinstance(label, list):
        assert len(label) == 2 and all(type(i) is int for i in label), parameter
        start, end = label
        assert 0 <= start < end <= len(sig['label']), parameter
        return sig['label'][start:end]
    assert isinstance(label, str) and label.strip(), parameter
    return label


def imported_references(tree, module, symbol):
    """Resolve fixture import bindings without relying on the checker itself."""
    direct, qualified = set(), set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == module:
            for alias in node.names:
                if alias.name == symbol:
                    direct.add(alias.asname or alias.name)
                elif alias.name == '*':
                    direct.add(symbol)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == module:
                    qualified.add(alias.asname or alias.name)
    return [node for node in ast.walk(tree)
            if (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in direct)
            or (isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load)
                and node.attr == symbol and isinstance(node.value, ast.Name)
                and node.value.id in qualified)]
