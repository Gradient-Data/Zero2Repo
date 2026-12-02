# feature: F11
"""Audit metadata through the public report command."""

import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from F01_helpers import journal_txn, register_quantities
from F02_storage import config, invoke
from _helpers import digest, git_commit, git_init, read_json, read_text, write_text


def audit_run(directory, journal, algorithm, selectors=(), filter_description=None,
              reports=('register',), report_selectors=None):
    directory.mkdir(parents=True, exist_ok=True)
    journal_path = write_text(directory / 'journal.txn', journal)
    cfg = config(directory / 'config.toml', '{ storage = "fs", fs = { dir = ".", ext = "txn" } }')
    text = read_text(cfg).replace('mode = false, hash = "SHA-256"',
                                  f'mode = true, hash = {json.dumps(algorithm)}')
    text = text.replace('accounts = []\ntargets', 'accounts = ' + json.dumps(selectors) + '\ntargets')
    text = text.replace('targets = ["register"]', 'targets = ' + json.dumps(reports))
    for report, expressions in (report_selectors or {}).items():
        text = text.replace(report + ' = { ', report + ' = { accounts = ' + json.dumps(expressions) + ', ')
    write_text(cfg, text)
    args = ['--input.file', str(journal_path), '--output.dir', str(directory), '--output.prefix', 'result']
    if filter_description is not None:
        args += ['--api-filter-def', json.dumps({'txnFilter': {'TxnFilterTxnDescription': {'regex': filter_description}}})]
    result = invoke(Path.cwd(), cfg, *args)
    return result, directory / 'result.reg.json'


def metadata(report, name):
    items = [item[name] for item in report['metadata']['items'] if name in item]
    assert len(items) == 1
    item = items[0]
    if name in ('TxnSetChecksum', 'AccountSelectorChecksum'):
        # reports.md: algorithm/value strings, including the select-all branch;
        # only genuine digests prescribe an algorithm name.
        assert isinstance(item['hash']['algorithm'], str)
        assert isinstance(item['hash']['value'], str)
        if name == 'TxnSetChecksum':
            assert type(item['size']) is int
    return item


def test_audit_checksums_and_validation(tmp_path):
    ids = ['f3096c18-5cb8-42b1-93da-cb4c8da64512', '13096c18-5cb8-42b1-93da-cb4c8da64512']
    journal = ''.join(journal_txn(f" Assets:{'Cash' if i == 0 else 'Bank'}  3 EUR\n Equity:Opening\n",
                                  header=f"2024-02-{12+i} '{label}", metadata=f' # uuid: {uid.upper()}\n')
                      for i, (uid, label) in enumerate(zip(ids, ['keep', 'other'])))
    algorithms = [('SHA-256', 'sha256'), ('SHA-512/256', 'sha512_256'),
                  ('SHA-512', 'sha512'), ('SHA3-256', 'sha3_256'), ('SHA3-512', 'sha3_512')]
    # FP-11.02: hash the sorted selector expressions, each followed by a line feed.
    for algo, standard in algorithms:
        for i, selectors in enumerate(([], ['Equity:Opening', 'Assets:Cash', 'Assets:Cash'], ['Assets:Cash'])):
            result, path = audit_run(tmp_path / f'{standard}-{i}', journal, algo, selectors)
            assert result.returncode == 0, (result.stdout, result.stderr)
            report = read_json(path)
            entries = report['transactions']
            # FP-11.01: accounting set includes transactions with no visible
            # postings. Independently pin each visible entry by its input UUID.
            expected_entries = {}
            for uid, account in zip(ids, ('Assets:Cash', 'Assets:Bank'), strict=True):
                postings = Counter((name, Decimal(amount), 'EUR')
                                   for name, amount in ((account, 3), ('Equity:Opening', -3))
                                   if not selectors or name in selectors)
                if postings:
                    expected_entries[UUID(uid)] = postings
            assert Counter(UUID(t['txn']['uuid']) for t in entries) == Counter(expected_entries.keys())
            for entry in entries:
                assert register_quantities({'transactions': [entry]}) == expected_entries[UUID(entry['txn']['uuid'])]
            txn = metadata(report, 'TxnSetChecksum')
            assert txn['size'] == 2
            assert txn['hash']['algorithm'] == algo
            assert txn['hash']['value'].lower() == digest(standard, ''.join(x + '\n' for x in sorted(ids)).encode())
            account = metadata(report, 'AccountSelectorChecksum')
            if selectors:
                assert account['hash']['algorithm'] == algo
                assert account['hash']['value'].lower() == digest(standard, ''.join(x + '\n' for x in sorted(selectors)).encode())
            else:
                assert account['hash']['value'] == 'select all'
    result, path = audit_run(tmp_path / 'filtered', journal, 'SHA-256', filter_description='keep')
    assert result.returncode == 0, (result.stdout, result.stderr)
    report = read_json(path)
    assert [UUID(t['txn']['uuid']) for t in report['transactions']] == [UUID(ids[0])]
    assert register_quantities(report) == Counter({('Assets:Cash', Decimal(3), 'EUR'): 1,
                                                   ('Equity:Opening', Decimal(-3), 'EUR'): 1})
    txn = metadata(report, 'TxnSetChecksum')
    assert txn['size'] == 1
    assert txn['hash']['value'].lower() == digest('sha256', (ids[0] + '\n').encode())
    bad_journals = [journal_txn(header="2024-02-12 'keep", metadata=f' # uuid: {ids[0]}\n') +
                    journal_txn(header="2024-02-13 'other", metadata=metadata_text)
                    for metadata_text in ('', f' # uuid: {ids[0]}\n')]
    for i, bad in enumerate(bad_journals):
        result, _ = audit_run(tmp_path / f'invalid-{i}', bad, 'SHA-256', filter_description='keep')
        assert result.returncode == 1, (result.stdout, result.stderr)
        assert result.stderr.strip()
    result, _ = audit_run(tmp_path / 'unsupported', journal, 'unsupported')
    assert result.returncode == 1, (result.stdout, result.stderr)
    assert result.stderr.strip()


def test_each_report_account_selector_audit(tmp_path):
    ids = ['f3096c18-5cb8-42b1-93da-cb4c8da64512', '13096c18-5cb8-42b1-93da-cb4c8da64512']
    journal = ''.join(journal_txn(header=f'2024-0{month}-12', metadata=f' # uuid: {uid}\n')
                      for month, uid in zip((1, 2), ids, strict=True))
    selectors = {'register': ['Assets:Cash'], 'balance': ['Equity:Opening'],
                 'balance-group': ['Equity:Opening', 'Assets:Cash']}
    for label, overrides in [('selected', selectors), ('all', {name: [] for name in selectors})]:
        result, path = audit_run(tmp_path / label, journal, 'SHA3-256', selectors=['Assets:Cash'],
                                 reports=tuple(selectors), report_selectors=overrides)
        assert result.returncode == 0, (result.stdout, result.stderr)
        for name, suffix in [('register', 'reg'), ('balance', 'bal'), ('balance-group', 'balgrp')]:
            report = read_json(path.parent / f'result.{suffix}.json')
            txn = metadata(report, 'TxnSetChecksum')
            assert txn['size'] == len(ids)
            assert txn['hash']['algorithm'] == 'SHA3-256'
            assert txn['hash']['value'].lower() == digest('sha3_256', ''.join(x + '\n' for x in sorted(ids)).encode())
            account = metadata(report, 'AccountSelectorChecksum')
            if overrides[name]:
                assert account['hash']['algorithm'] == 'SHA3-256'
                material = ''.join(x + '\n' for x in sorted(overrides[name])).encode()
                assert account['hash']['value'].lower() == digest('sha3_256', material)
            else:
                assert account['hash']['value'] == 'select all'


def test_git_provenance_without_checksum_audit(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    git_init('git', repo, cwd=tmp_path)
    journal = repo / 'ledger/a.txn'
    write_text(journal, journal_txn(' Assets:First  3 EUR\n Equity:Opening\n'))
    env = {'GIT_AUTHOR_DATE': '2024-02-12T10:20:30+00:00', 'GIT_COMMITTER_DATE': '2024-02-14T10:20:30+00:00'}
    first = git_commit('git', repo, 'First revision', cwd=tmp_path, name='First Author', email='first@example.org', env=env)
    write_text(journal, journal_txn(' Assets:Second  7 EUR\n Equity:Opening\n'))
    env = {'GIT_AUTHOR_DATE': '2024-03-13T11:21:31+00:00', 'GIT_COMMITTER_DATE': '2024-03-15T11:21:31+00:00'}
    second = git_commit('git', repo, 'Second revision', cwd=tmp_path, name='Second Author', email='second@example.org', env=env)
    cfg = config(tmp_path / 'config.toml', '{ storage = "git", git = { repo = "repo/.git", dir = "ledger", ext = "txn", ref = "HEAD" } }')
    for label, commit, author, date, subject, account in [
        ('head', second, 'Second Author <second@example.org>', '2024-03-13 11:21:31 +0000', 'Second revision', 'Assets:Second'),
        ('first', first, 'First Author <first@example.org>', '2024-02-12 10:20:30 +0000', 'First revision', 'Assets:First')]:
        args = [] if label == 'head' else ['--input.git.repository', str(repo / '.git'), '--input.git.dir', 'ledger', '--input.git.ext', 'txn', '--input.git.commit', commit]
        result = invoke(tmp_path, cfg, *args, '--output.dir', str(tmp_path), '--output.prefix', label)
        assert result.returncode == 0, (result.stdout, result.stderr)
        report = read_json(tmp_path / f'{label}.reg.json')
        source = metadata(report, 'GitInputReference')
        assert source['commit'].lower() == commit.lower()
        assert (source['author'], source['date'], source['subject']) == (author, date, subject)
        assert account in {p['account'] for t in report['transactions'] for p in t['postings']}
