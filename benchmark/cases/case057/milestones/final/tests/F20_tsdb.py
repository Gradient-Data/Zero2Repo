# feature: F20
import json
import shutil
from collections import Counter
from urllib.parse import urlsplit

from _helpers import HTTPPeer, PeerResponse, write_file
from F01_helpers import ConfigServer, config_file
from F03_helpers import (StorageServer, storage_series, send_storage, float_ledger,
                         persisted_ranges, import_storage)
from F19_helpers import operator, operator_failure, api_response, request_params
from F20_helpers import (tsdb_import, tsdb_dump_records, tsdb_openmetrics_records,
                         tsdb_analysis)

BASE = 1700006400000


def test_f20_t01(tmp_path):
    points = [('inventory', 'steady', BASE + t, v) for t, v in [(1, 2), (1001, 3), (2001, 4)]]
    points += [('inventory', 'brief', BASE + 1001, 8), ('other', 'brief', BASE + 501, 9)]
    points += [('later', 'isolated', BASE + 7200501, 17),
               ('later', 'isolated', BASE + 7201501, 21)]
    database = import_storage(tmp_path, points)
    inventory = persisted_ranges(database)
    assert sum(r['samples'] for r in inventory) == len(points)
    listed = operator('tsdb', 'list', database).stdout_text().splitlines()
    series_counts = {row.split()[0]: int(row.split()[6]) for row in listed[1:]}
    seen = []
    for index, block in enumerate(inventory):
        # A listed block is a restorable persisted range. Read its public export,
        # so alternate implementations may choose different range boundaries.
        isolated = tmp_path / f'range-{index}' / 'data'
        isolated.mkdir(parents=True)
        shutil.copytree(database / block['id'], isolated / block['id'])
        with ConfigServer(isolated.parent, {'scrape_configs': []}):
            pass
        records = tsdb_dump_records(operator('tsdb', 'dump', isolated).stdout_text())
        seen.extend(records)
        identities = {labels for labels, _, _ in records}
        assert records and all(block['start'] <= t < block['end'] for _, t, _ in records)
        assert block['samples'] == len(records)
        assert series_counts[block['id']] == len(identities)
        limit = len({pair for labels in identities for pair in labels})
        scalar, tables = tsdb_analysis(operator('tsdb', 'analyze', '--limit='+str(limit), database, block['id']).stdout_text())
        assert int(scalar['Total Series']) == len(identities)
        names = {key for labels in identities for key, _ in labels}
        assert int(scalar['Label names']) == len(names)
        assert tables['Highest cardinality labels'] == {
            name: len({dict(labels)[name] for labels in identities}) for name in names}
        assert tables['Highest cardinality metric names'] == dict(Counter(
            dict(labels)['__name__'] for labels in identities))
        assert tables['Most common label pairs'] == dict(Counter(
            key+'='+value for labels in identities for key,value in labels))
        # Singleton, short-lived series have more churn than a series covering
        # the range. No ordering is required among equally ranked label pairs.
        by_group = {}
        for labels, timestamp, _ in records:
            by_group.setdefault(dict(labels)['group'], []).append(timestamp)
        if ('brief' in by_group and 'steady' in by_group
                and min(by_group['steady']) < min(by_group['brief'])
                and max(by_group['steady']) > max(by_group['brief'])):
            churn = tables['Label pairs most involved in churning']
            assert churn['group=brief'] > churn.get('group=steady', 0)
        # FP20.01: caller-selected ranking size, without fixing a default or ties.
        limited_scalar, limited_tables = tsdb_analysis(operator(
            'tsdb', 'analyze', '--limit=1', database, block['id']).stdout_text())
        assert {key:int(value) for key,value in limited_scalar.items()} == {
            key:int(value) for key,value in scalar.items()}
        for title, entries in tables.items():
            limited = limited_tables[title]
            assert len(limited) == min(1, len(entries))
            assert all(key in entries and value == entries[key] == max(entries.values())
                       for key,value in limited.items())
    assert sorted(seen) == sorted((tuple(sorted({'__name__': n, 'group': g}.items())), t, v)
                                  for n,g,t,v in points)
    operator_failure('tsdb', 'analyze', database, '00000000000000000000000000')
    unreadable = write_file(tmp_path / 'not-a-database', 'not a directory')
    for command in ('list', 'analyze'):
        operator_failure('tsdb', command, unreadable)


def test_f20_t02(tmp_path):
    with StorageServer(tmp_path) as server:
        assert send_storage(server,
            storage_series({'__name__': 'export_float', 'site': 'east'},
                           [(BASE+1, 2.5), (BASE+1001, -7), (BASE+2001, 11)]),
            storage_series({'__name__': 'export_float', 'site': 'west'}, [(BASE+1001, 99)]),
            storage_series({'__name__': 'export_hist', 'site': 'east'},
                           histograms=[BASE+2, BASE+1002, BASE+2002])).status == 204
    database = tmp_path / 'data'
    flags = ['--min-time='+str(BASE+1000), '--max-time='+str(BASE+1500),
             '--match={site="east"}']
    records = tsdb_dump_records(operator('tsdb', 'dump', *flags, database).stdout_text())
    expected_hist = dict(count=6, sum=.75, buckets={
        ('[', -2., -1., ')', 1.), ('[', -.001, .001, ']', 2.), ('(', .5, 1., ']', 3.)})
    assert sorted(records, key=lambda r: r[0]) == [
        ((('__name__', 'export_float'), ('site', 'east')), BASE+1001, -7.),
        ((('__name__', 'export_hist'), ('site', 'east')), BASE+1002, expected_hist)]
    # Prove both filters suppress actual data, rather than an empty source.
    all_records = tsdb_dump_records(operator('tsdb', 'dump', database).stdout_text())
    assert len(all_records) == 7
    for command in ('dump', 'dump-openmetrics'):
        operator_failure('tsdb', command, '--match={', database)
        operator_failure('tsdb', command, write_file(tmp_path/'bad-db', 'file'))


def test_f20_t03(tmp_path):
    points = [('roundtrip', 'a', BASE+123, 1.25), ('roundtrip', 'a', BASE+1456, -8.5),
              ('roundtrip', 'b', BASE+2345, 13), ('different', 'a', BASE+3456, 21.75)]
    source = import_storage(tmp_path/'original', points)
    expected = sorted((tuple(sorted({'__name__': n, 'group': g}.items())), t, v)
                      for n, g, t, v in points)
    with ConfigServer(source.parent, {'scrape_configs': []}):
        pass
    exported = operator('tsdb', 'dump-openmetrics', source).stdout_text()
    assert sorted(tsdb_openmetrics_records(exported)) == expected
    restored = tsdb_import(tmp_path/'restored', exported)
    with ConfigServer(restored.parent, {'scrape_configs': []}) as server:
        actual = float_ledger(server, '{__name__=~"roundtrip|different"}', BASE, BASE+4000)
        assert sorted((labels, t, v) for labels, samples in actual.items() for t, v in samples) == expected
    selected = operator('tsdb', 'dump-openmetrics', '--match=roundtrip{group="a"}',
                        '--min-time='+str(BASE+1000), '--max-time='+str(BASE+2000), source).stdout_text()
    assert tsdb_openmetrics_records(selected) == [
        (labels, t, v) for labels, t, v in expected
        if dict(labels) == {"__name__": "roundtrip", "group": "a"} and BASE+1000 <= t <= BASE+2000]


def test_f20_t04(tmp_path):
    source = ('historical{site="old",sensor="one"} 3.25 1700006400.123\n'
              'historical{site="old",sensor="one"} -4.5 1700006401.987\n'
              'historical{site="else",sensor="two"} 19 1700006402.456\n# EOF\n')
    database = tsdb_import(tmp_path/'historical', source,
                           flags=['--label=site=new', '--label=owner=operator'])
    with ConfigServer(database.parent, {'scrape_configs': []}) as server:
        actual = float_ledger(server, 'historical', BASE, BASE+3000)
        assert {labels: sorted(samples) for labels,samples in actual.items()} == {
            (('__name__','historical'),('owner','operator'),('sensor','one'),('site','new')):
                [(BASE+123,3.25),(BASE+1987,-4.5)],
            (('__name__','historical'),('owner','operator'),('sensor','two'),('site','new')):
                [(BASE+2456,19.)]}
    empty = tsdb_import(tmp_path/'empty', '# EOF\n')
    with ConfigServer(empty.parent, {'scrape_configs': []}) as server:
        assert float_ledger(server, '{__name__=~".+"}', 0, 4102444800000) == {}
    for name, text in [('malformed','historical{broken 3 1700006400\n# EOF\n'),
                        ('untimestamped','historical 3\n# EOF\n')]:
        tsdb_import(tmp_path/name, text, status=1)


def test_f20_t05(tmp_path):
    rules = config_file(tmp_path/'rules.yml', {'groups':[
        {'name':'inherited', 'labels':{'group':'retained','priority':'group'}, 'rules':[
            {'record':'backfilled_one','expr':'source_one','labels':{'priority':'rule'}}]},
        {'name':'explicit', 'interval':'30s', 'rules':[
            {'record':'backfilled_two','expr':'source_two'}]}]})
    start, end = BASE//1000 + 17, BASE//1000 + 197
    captures = []
    def responder(request):
        assert urlsplit(request.target).path == '/api/v1/query_range'
        params = request_params(request)
        query = params['query'][0].strip()
        assert query in ('source_one', 'source_two'), params
        lo = float(params['start'][0])
        hi = float(params['end'][0])
        step = float(params['step'][0])
        assert start <= lo <= hi <= end, params
        assert step == (17 if query == 'source_one' else 30), params
        stamps = []
        stamp = lo
        while stamp <= hi:
            stamps.append(round(stamp*1000)/1000)
            stamp += step
        values = [[t, str(i + (4 if query == 'source_one' else 9))] for i,t in enumerate(stamps)]
        labels = {'__name__':'source_name', 'priority':'source','sensor':'kept'}
        captures.append((query, labels, values))
        return api_response([dict(metric=labels,values=values)], 'matrix')
    def backfill(url, output, rule=rules, status=0):
        return operator('tsdb', 'create-blocks-from', 'rules', '--url='+url,
                        '--start='+str(start), '--end='+str(end), '--eval-interval=17s',
                        '--output-dir='+str(output/'data'), rule, status=status, timeout=60)
    with HTTPPeer(responder) as peer:
        backfill(peer.url, tmp_path/'output')
        assert {q for q, _, _ in captures} == {'source_one', 'source_two'}
    for query, step in [('source_one',17), ('source_two',30)]:
        times = sorted(t for q, _, values in captures if q == query for t, _ in values)
        assert start <= times[0] < start+step
        assert end-step < times[-1] <= end
        assert all(b-a == step for a,b in zip(times,times[1:])), times
    expected = {}
    for query, labels, values in captures:
        labels = dict(labels)
        labels['__name__'] = 'backfilled_one' if query == 'source_one' else 'backfilled_two'
        if query == 'source_one':
            labels.update(group='retained', priority='rule')
        expected.setdefault(tuple(sorted(labels.items())), []).extend((round(t*1000),float(v)) for t,v in values)
    with ConfigServer(tmp_path/'output', {'scrape_configs': []}) as server:
        actual = float_ledger(server, '{__name__=~"backfilled_.*"}', BASE, (end+60)*1000)
        assert {labels: sorted(samples) for labels,samples in actual.items()} == {
            labels: sorted(samples) for labels,samples in expected.items()}
    invalid = config_file(tmp_path/'invalid.yml', {'groups':[{'name':'bad','rules':[{'record':'bad','expr':'('}]}]})
    # Every failing arm requires the command's failure status and diagnostic channel.
    result = backfill('http://127.0.0.1:1', tmp_path/'invalid-output', invalid, status=1)
    assert result.stderr.strip()
    result = backfill('http://127.0.0.1:1', tmp_path/'unavailable', status=1)
    assert result.stderr.strip()
    with HTTPPeer(lambda request: PeerResponse(422, (('Content-Type','application/json'),),
            json.dumps({'status':'error','errorType':'execution','error':'source evaluation failed'}).encode())) as peer:
        result = backfill(peer.url, tmp_path/'failed', status=1)
        assert result.stderr.strip()
        assert peer.requests
