# feature: F11
"""Live recording results, validation, limits, and skipped group evaluations."""
import datetime
import math
import pathlib
import time

from _helpers import http_request, run_command, wait_for
from F01_helpers import ConfigServer, config_file, exposition_samples
from F09_helpers import rule_state, DelayedReadPeer
from F11_helpers import recording_config, recording_history, recorded_points


def test_f11_t01(tmp_path):
    source = 'label_replace(label_replace(vector(time()), "tier", "expression", "", ""), "keep", "source", "", "")'
    groups = [{'name': 'ordered', 'labels': {'tier': 'group', 'owner': 'group'}, 'rules': [
        {'record': 'record_first', 'expr': source, 'labels': {'tier': 'rule'}},
        {'record': 'record_second', 'expr': 'record_first + 7'}]}]
    with ConfigServer(tmp_path, recording_config(tmp_path, groups)) as s:
        rule_state(s, 'record_second', 'ok')
        second = recorded_points(s, 'record_second', 4)
        first = recording_history(s, 'record_first')
        assert first[0]['metric'] == {'__name__': 'record_first', 'tier': 'rule', 'owner': 'group', 'keep': 'source'}
        assert recording_history(s, 'record_second')[0]['metric'] == {'__name__': 'record_second', 'tier': 'group', 'owner': 'group', 'keep': 'source'}
        by_time = dict(first[0]['values'])
        for stamp, value in second:
            assert stamp in by_time
            assert abs(by_time[stamp] - stamp) < .002
            assert value == by_time[stamp] + 7
        assert len({v for _, v in second}) == len(second)


def test_f11_t02(tmp_path):
    groups = []
    for name, interval, offset in [('default', None, None), ('zero', '700ms', '0s'), ('past', '700ms', '8s')]:
        group = {'name': name, 'rules': [{'record': 'clock_' + name, 'expr': 'vector(time())'}]}
        if interval:
            group['interval'] = interval
        if offset is not None:
            group['query_offset'] = offset
        groups.append(group)
    with ConfigServer(tmp_path, recording_config(tmp_path, groups)) as s:
        for name, interval, offset in [('default', .4, 0), ('zero', .7, 0), ('past', .7, 8)]:
            points = recorded_points(s, 'clock_' + name, 8)
            for (a, av), (b, bv) in zip(points, points[1:]):
                assert b > a
                assert abs(av - a) < .002 and abs(bv - b) < .002
            # FP-11.01 promises the effective cadence. Across at least seven
            # idle slots, 350ms scheduling reserve permits ordinary jitter but
            # rejects missing alternate evaluations or a wrong base interval.
            assert abs((points[-1][0] - points[0][0]) - (len(points)-1)*interval) <= .35, points
            group = next(g for g in s.data('rules')['groups'] if g['name'] == name)
            assert math.isclose(group['interval'],interval,rel_tol=1e-12,abs_tol=1e-12)
            # The API gives wall-clock evaluation start, while raw samples carry
            # query time. Allow scheduling/read latency, not a missing 8s shift.
            evaluated = datetime.datetime.fromisoformat(group['lastEvaluation'].replace('Z', '+00:00')).timestamp()
            assert offset - .1 <= evaluated - points[-1][0] < offset + 3


def test_f11_t03(tmp_path):
    good = {'name': 'reuse', 'rules': [{'record': 'valid_record', 'expr': 'vector(19)'}]}
    invalid = [
        {'groups': [good, good]},
        {'groups': [{'rules': good['rules']}]},
        {'groups': [{'name': 'bad', 'rules': [{'expr': 'vector(1)'}]}]},
        {'groups': [{'name': 'bad', 'rules': [{'record': 'missing_expr'}]}]},
        {'groups': [{'name': 'bad', 'rules': [{'record': 'bad_expr', 'expr': 'sum('}]}]},
        {'groups': 'malformed'},
    ]
    tool = str(pathlib.Path.cwd() / 'velmoratool')
    for index, definition in enumerate(invalid):
        path = config_file(tmp_path / f'invalid-{index}.json', definition)
        result = run_command([tool, 'check', 'rules', str(path)])
        assert result.returncode == 1, result
        assert 'FAILED:' in result.stderr_text(), result
    paths = [config_file(tmp_path / f'valid-{i}.json', {'groups': [good]}) for i in range(2)]
    result = run_command([tool, 'check', 'rules', *map(str, paths)])
    assert result.returncode == 0, result
    with ConfigServer(tmp_path / 'reuse', {'rule_files': list(map(str, paths)), 'global': {'evaluation_interval': '400ms'}}) as s:
        s.expect_value('valid_record', 19)
        assert len(s.data('rules')['groups']) == 2
    expr = 'label_replace(vector(3), "side", "a", "", "") or label_replace(vector(5), "side", "b", "", "")'
    groups = [{'name': 'collision', 'rules': [
        {'record': 'collision_record', 'expr': expr, 'labels': {'side': 'same'}},
        {'record': 'distinct_record', 'expr': expr}]}]
    with ConfigServer(tmp_path / 'collision', recording_config(tmp_path / 'collision', groups)) as s:
        rule_state(s, 'collision_record', 'err')
        rule_state(s, 'distinct_record', 'ok')
        wait_for(lambda: s.vector('distinct_record'), lambda rows: len(rows) == 2)
        assert {float(r['value'][1]) for r in s.vector('distinct_record')} == {3, 5}
        assert recording_history(s, 'collision_record') == []


def test_f11_t04(tmp_path):
    expr = 'label_replace(vector(3), "side", "a", "", "") or label_replace(vector(5), "side", "b", "", "")'
    groups = []
    for name, limit in [('limited', 1), ('unlimited', 0), ('default', None)]:
        group = {'name': name, 'rules': [
            {'record': name + '_many', 'expr': expr},
            {'record': name + '_one', 'expr': 'vector(11)'},
            {'record': name + '_other', 'expr': 'vector(13)'},
            {'record': name + '_empty', 'expr': 'vector(1) > 2'},
            {'alert': name + '_alerts', 'expr': expr},
            {'alert': name + '_single_alert', 'expr': 'vector(17)'}]}
        if limit is not None:
            group['limit'] = limit
        groups.append(group)
    with ConfigServer(tmp_path, recording_config(tmp_path, groups)) as s:
        for name in ['limited', 'unlimited', 'default']:
            rule_state(s, name + '_many', 'err' if name == 'limited' else 'ok')
            for suffix, value in [('one', 11), ('other', 13)]:
                rule_state(s, name + '_' + suffix, 'ok')
                s.expect_value(name + '_' + suffix, value)
            alerts = rule_state(s, name + '_alerts', 'err' if name == 'limited' else 'ok')
            assert len(alerts['alerts']) == (0 if name == 'limited' else 2)
            if name != 'limited':
                assert {(a['labels']['side'], float(a['value'])) for a in alerts['alerts']} == {('a', 3), ('b', 5)}
            single = rule_state(s, name + '_single_alert', 'ok')
            assert len(single['alerts']) == 1 and float(single['alerts'][0]['value']) == 17
            rule_state(s, name + '_empty', 'ok')
            assert recording_history(s, name + '_empty') == []
            if name == 'limited':
                assert recording_history(s, name + '_many') == []
            else:
                rows = s.vector(name + '_many')
                assert {(r['metric']['side'], float(r['value'][1])) for r in rows} == {('a', 3), ('b', 5)}


def test_f11_t05(tmp_path):
    # A real remote selector blocks each evaluation for several group intervals.
    # Observation queries are local-only through required_matchers.
    expr = 'vector(time()) + scalar(count(slow_source) or vector(0))'
    with DelayedReadPeer(delay=.85) as peer:
        groups = [{'name': 'slow', 'interval': '200ms', 'rules': [
            {'record': 'slow_record', 'expr': expr, 'labels': {'purpose': 'skip'}}]}]
        config = recording_config(tmp_path, groups)
        config['remote_read'] = [{'url': peer.url + '/read', 'read_recent': True,
                                  'required_matchers': {'__name__': 'slow_source'}}]
        started = time.time()
        with ConfigServer(tmp_path, config) as s:
            points = recorded_points(s, 'slow_record', 4)
            assert peer.requests
            rule = rule_state(s, 'slow_record', 'ok')
            group = s.data('rules')['groups'][0]
            assert group['name'] == 'slow' and pathlib.Path(group['file']).name == 'rules.json'
            assert len(group['rules']) == 1
            assert rule['name'] == 'slow_record' and rule['type'] == 'recording'
            assert rule['query'] == expr
            assert rule['labels'] == {'purpose': 'skip'}
            assert started <= datetime.datetime.fromisoformat(rule['lastEvaluation'].replace('Z', '+00:00')).timestamp() <= time.time()
            response = http_request(s.url + '/metrics')
            assert response.status == 200
            counters = [(labels, value) for labels, value in exposition_samples(response.text())
                        if labels['__name__'] == 'velmora_rule_group_iterations_missed_total']
            assert len(counters) == 1 and counters[0][1] > 0, counters
            # Raw range-vector samples expose real stored timestamps, without
            # query_range's lookback-filled steps. Every observed gap omits slots.
            for (a, av), (b, bv) in zip(points, points[1:]):
                assert abs(av - a) < .002 and abs(bv - b) < .002
                assert b - a >= .6, points
                # The omitted slots and lower gap bound above measure skipped work;
                # no sub-millisecond scheduler grid is prescribed.
