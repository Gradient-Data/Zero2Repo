# feature: F11
"""Membership, cardinality and distribution summaries through public RESP."""
import math
import random

from F01_helpers import Server, error_code
from F11_helpers import (summary_fields, population, nonmember, batch,
                         add_observations, statistical_run)
from _helpers import RespError


def test_f11_t01():
    with Server() as server, server.client() as c:
        assert c.execute('BF.EXISTS', 'absent', 'x') == 0
        assert c.execute('BF.MEXISTS', 'absent', 'x', 'y') == [0, 0]
        error_code(c.execute('BF.INSERT', 'absent', 'NOCREATE', 'ITEMS', 'x'))
        assert c.execute('EXISTS', 'absent') == 0
        for cap in (0, -1, 4294967296, 1.5, 'bad'):
            error_code(c.execute('BF.RESERVE', 'bad', .01, cap))
        for p in (0, 1, -.1, 1.1, 'bad'):
            error_code(c.execute('BF.RESERVE', 'bad', p, 10))
        assert c.execute('BF.RESERVE', 'maximum', .9999999999999999, 4294967295) == b'OK'
        assert summary_fields(c, 'BF.INFO', 'maximum')[b'Capacity'] == 4294967295
        assert c.execute('DEL', 'maximum') == 1
        assert c.execute('BF.ADD', 'default', b'x\x00') == 1
        fields = summary_fields(c, 'BF.INFO', 'default')
        assert fields[b'Capacity'] == 100
        assert fields[b'Number of items inserted'] == 1
        assert c.execute('BF.ADD', 'default', b'x\x00') == 0
        assert summary_fields(c, 'BF.INFO', 'default')[b'Number of items inserted'] == 1
        assert c.execute('BF.INSERT', 'explicit', 'CAPACITY', 37, 'ERROR', .001,
                         'ITEMS', 'one') == [1]
        present = c.execute('BF.EXISTS', 'explicit', 'two')
        assert present in (0, 1)
        assert c.execute('BF.INSERT', 'explicit', 'ITEMS', 'two', 'two') == [1 - present, 0]
        assert c.execute('BF.MEXISTS', 'explicit', 'one', 'two') == [1, 1]
        assert summary_fields(c, 'BF.INFO', 'explicit')[b'Capacity'] == 37
        # Six uniform candidates reach the crossing/refusal opportunity with
        # probability >= 1 - 6*.003 (union bound before capacity five).
        # Eight independent populations miss every opportunity with probability
        # <= .018**8 < 2e-14. No particular hash of decimal text is required.
        rng = random.Random(11001)
        for key, options in [('grow', ['EXPANSION', 3]), ('fixed', ['NONSCALING'])]:
            witnessed = False
            for attempt in range(8):
                assert c.execute('DEL', key) in (0, 1)
                assert c.execute('BF.RESERVE', key, .001, 5, *options) == b'OK'
                assert summary_fields(c, 'BF.INFO', key)[b'Capacity'] == 5
                error_code(c.execute('BF.RESERVE', key, .001, 5))
                accepted = []
                full = False
                for value in population(rng, 80):
                    present = c.execute('BF.EXISTS', key, value)
                    assert present in (0, 1)
                    before = summary_fields(c, 'BF.INFO', key)[b'Number of items inserted']
                    result = c.execute('BF.ADD', key, value)
                    if key == 'fixed' and before == 5 and not present:
                        error_code(result)
                        full = True
                        assert summary_fields(c, 'BF.INFO', key)[b'Number of items inserted'] == before
                        break
                    assert result == 1 - present
                    accepted.append(value)
                    assert summary_fields(c, 'BF.INFO', key)[b'Number of items inserted'] == before + result
                assert c.execute('BF.MEXISTS', key, *accepted) == [1] * len(accepted)
                admitted = summary_fields(c, 'BF.INFO', key)[b'Number of items inserted']
                if key == 'fixed':
                    if full:
                        assert c.execute('BF.ADD', key, accepted[0]) == 0
                        assert admitted == 5
                        assert summary_fields(c, 'BF.INFO', key)[b'Capacity'] == 5
                        witnessed = True
                elif admitted > 5:
                    assert summary_fields(c, 'BF.INFO', key)[b'Capacity'] > 5
                    witnessed = True
                if witnessed:
                    break
            assert witnessed, (key, 'no growth/fullness witness across independent populations')
        assert c.execute('BF.ADD', 'batch', 'a') == 1
        present = c.execute('BF.EXISTS', 'batch', 'b')
        assert present in (0, 1)
        assert c.execute('BF.MADD', 'batch', 'b', 'b', 'a') == [1 - present, 0, 0]
        assert c.execute('BF.MEXISTS', 'batch', 'a', 'b') == [1, 1]


def test_f11_t02():
    # This tests accuracy, not latency. Allow storage/scheduling pauses during
    # the long population experiment, as the batch helper already does.
    with Server() as server, server.client(timeout=120) as c:
        # Sparse/small and large/dense regimes, including both probability
        # edges; no Cartesian expansion. One probe per fresh population.
        for cap, p, default in [(1, .001, False), (100, .001, False),
                                (100, .01, True), (10000, .1, False)]:
            def trial(rng, i):
                values = population(rng, cap)
                probe = nonmember(rng, values)
                commands = [('DEL', 'b')]
                if not default:
                    commands.append(('BF.RESERVE', 'b', p, cap))
                commands.append(('BF.MADD', 'b', *values))
                batch(c, commands)
                assert c.execute('BF.EXISTS', 'b', values[0]) == 1
                slot = rng.randrange(len(values) + 1)
                queries = values[:slot] + [probe] + values[slot:]
                members = c.execute('BF.MEXISTS', 'b', *queries)
                assert isinstance(members, list) and len(members) == len(values) + 1, members
                assert members[:slot] + members[slot+1:] == [1] * len(values)
                assert members[slot] in (0, 1), members
                result = c.execute('BF.EXISTS', 'b', probe)
                assert result in (0, 1), result
                return result, members[slot]
            statistical_run(f'bloom/{cap}/{p}/default={default}', 3*p, 11020 + cap, trial, client=c,
                            channels=('individual', 'batch'))


def test_f11_t03():
    with Server() as server, server.client() as c:
        assert c.execute('CF.EXISTS', 'absent', 'x') == 0
        assert c.execute('CF.MEXISTS', 'absent', 'x', 'y') == [0, 0]
        error_code(c.execute('CF.DEL', 'absent', 'x'))
        for cap in (0, 1, -1, 2.5, 'bad'):
            error_code(c.execute('CF.RESERVE', 'bad', cap))
        assert c.execute('CF.ADD', 'auto', 'x') == 1
        assert c.execute('CF.EXISTS', 'auto', 'x') == 1
        for key, cap, expansion, count in [('growing', 4, 2, 60), ('fixed', 4, 0, 100)]:
            assert c.execute('CF.RESERVE', key, cap, 'EXPANSION', expansion) == b'OK'
            error_code(c.execute('CF.RESERVE', key, cap))
            inserted = []
            failed = False
            for i in range(count):
                value = f'item-{i % 7}'
                result = c.execute('CF.ADD', key, value)
                if isinstance(result, RespError):
                    error_code(result)
                    assert expansion == 0
                    failed = True
                    break
                assert result == 1
                inserted.append(value)
            assert c.execute('CF.MEXISTS', key, *inserted) == [1] * len(inserted)
            if expansion == 0:
                assert failed
            for i, value in enumerate(inserted):
                assert c.execute('CF.DEL', key, value) == 1
                remaining = inserted[i+1:]
                if remaining:
                    assert c.execute('CF.MEXISTS', key, *remaining) == [1] * len(remaining)


def test_f11_t04():
    # This tests accuracy, not latency. Allow storage/scheduling pauses during
    # the long population experiment, as the batch helper already does.
    with Server() as server, server.client(timeout=120) as c:
        for deleted in (False, True):
            def trial(rng, i):
                values = population(rng, 1024)
                probe = values[0] if deleted else nonmember(rng, values)
                batch(c, [('DEL', 'c')] + [('CF.ADD', 'c', v) for v in values])
                assert c.execute('CF.EXISTS', 'c', values[0]) == 1
                if deleted:
                    assert c.execute('CF.DEL', 'c', probe) == 1
                retained = values[1:] if deleted else values
                slot = rng.randrange(len(retained) + 1)
                queries = retained[:slot] + [probe] + retained[slot:]
                members = c.execute('CF.MEXISTS', 'c', *queries)
                assert isinstance(members, list) and len(members) == len(retained) + 1, members
                assert members[:slot] + members[slot+1:] == [1] * len(retained)
                assert members[slot] in (0, 1), members
                result = c.execute('CF.EXISTS', 'c', probe)
                assert result in (0, 1), result
                return result, members[slot]
            statistical_run(f'cuckoo/deleted={deleted}', .05, 11040 + deleted, trial, client=c,
                            channels=('individual', 'batch'))


def test_f11_t05():
    with Server() as server, server.client() as c:
        assert c.execute('PFCOUNT', 'missing') == 0
        assert c.execute('PFADD', 'empty') in (0, 1)
        assert c.execute('PFCOUNT', 'empty', 'missing') == 0
        a = [f'v{i}' for i in range(2000)]
        b = [f'v{i}' for i in range(1000, 3000)]
        assert c.execute('PFADD', 'a', *a) in (0, 1)
        estimate = c.execute('PFCOUNT', 'a')
        assert estimate > 0
        assert c.execute('PFADD', 'a', *a) in (0, 1)
        assert c.execute('PFCOUNT', 'a') == estimate
        assert c.execute('PFADD', 'b', *b) in (0, 1)
        union = c.execute('PFCOUNT', 'a', 'b', 'missing')
        assert union > 0
        assert c.execute('PFMERGE', 'dest', 'a', 'b', 'a') == b'OK'
        merged = c.execute('PFCOUNT', 'dest')
        assert merged > 0
        assert c.execute('PFMERGE', 'dest', 'a', 'b') == b'OK'
        assert c.execute('PFCOUNT', 'dest') == merged
        assert c.execute('PFADD', 'dest', *[f'z{i}' for i in range(2000)]) in (0, 1)
        updated = c.execute('PFCOUNT', 'dest')
        assert c.execute('PFADD', 'dest', *[f'z{i}' for i in range(2000)]) in (0, 1)
        assert c.execute('PFCOUNT', 'dest') == updated


def test_f11_t06():
    # This tests accuracy, not latency. Allow storage/scheduling pauses during
    # the long population experiment, as the batch helper already does.
    with Server() as server, server.client(timeout=120) as c:
        for path, seed in [('single', 11060), ('union', 11061), ('merge', 11062)]:
            def trial(rng, i):
                n = (1000, 10000)[i] if i < 2 else rng.randrange(1000, 10001)
                values = population(rng, n)
                if path == 'single':
                    batch(c, [('DEL', 'h'), ('PFADD', 'h', *values)])
                    estimate = c.execute('PFCOUNT', 'h')
                else:
                    # The overlap has an independently known distinct union.
                    batch(c, [('DEL', 'h', 'h1', 'h2'),
                              ('PFADD', 'h1', *values[:3*n//4]),
                              ('PFADD', 'h2', *values[n//4:])])
                    if path == 'union':
                        estimate = c.execute('PFCOUNT', 'h1', 'h2')
                    else:
                        assert c.execute('PFMERGE', 'h', 'h1', 'h2', 'h1') == b'OK'
                        estimate = c.execute('PFCOUNT', 'h')
                assert isinstance(estimate, int), estimate
                return abs(estimate - n) > .05*n
            statistical_run(f'hll/1000..10000/{path}', .01, seed, trial, client=c)


def test_f11_t07():
    with Server() as server, server.client() as c:
        for key, values in [('a', [-7, 2, 2, 19]), ('b', [40, 50, 90]), ('dest', [-100])]:
            assert c.execute('TDIGEST.CREATE', key, 'COMPRESSION', 237) == b'OK'
            add_observations(c, key, values)
            assert summary_fields(c, 'TDIGEST.INFO', key)[b'Observations'] == len(values)
            assert float(c.execute('TDIGEST.MIN', key)) == min(values)
            assert float(c.execute('TDIGEST.MAX', key)) == max(values)
        assert c.execute('TDIGEST.MERGE', 'dest', 2, 'a', 'b') == b'OK'
        assert summary_fields(c, 'TDIGEST.INFO', 'dest')[b'Observations'] == 8
        assert float(c.execute('TDIGEST.MIN', 'dest')) == -100
        assert float(c.execute('TDIGEST.MAX', 'dest')) == 90
        assert c.execute('TDIGEST.MERGE', 'dest', 1, 'a', 'OVERRIDE') == b'OK'
        assert summary_fields(c, 'TDIGEST.INFO', 'dest')[b'Observations'] == 4
        assert float(c.execute('TDIGEST.MIN', 'dest')) == -7
        assert float(c.execute('TDIGEST.MAX', 'dest')) == 19
        assert c.execute('TDIGEST.MERGE', 'dest', 2, 'dest', 'b', 'OVERRIDE') == b'OK'
        assert summary_fields(c, 'TDIGEST.INFO', 'dest')[b'Observations'] == 7
        assert c.execute('TDIGEST.RESET', 'a') == b'OK'
        info = summary_fields(c, 'TDIGEST.INFO', 'a')
        assert info[b'Observations'] == 0
        assert info[b'Compression'] == 237
        assert math.isnan(float(c.execute('TDIGEST.MIN', 'a')))
        add_observations(c, 'a', [11, 11, 15])
        assert summary_fields(c, 'TDIGEST.INFO', 'a')[b'Observations'] == 3
        assert float(c.execute('TDIGEST.MIN', 'a')) == 11
        assert float(c.execute('TDIGEST.MAX', 'a')) == 15
        assert list(map(float, c.execute('TDIGEST.QUANTILE', 'a', 0, 1))) == [11, 15]
        # Interleaved sources expose a merge that combines only metadata.
        for key, values in [('even', list(range(0, 200, 2))),
                            ('odd', list(range(1, 200, 2)))]:
            assert c.execute('TDIGEST.CREATE', key, 'COMPRESSION', 100) == b'OK'
            add_observations(c, key, values)
        assert c.execute('TDIGEST.MERGE', 'merged', 2, 'even', 'odd', 'COMPRESSION', 100) == b'OK'
        results = c.execute('TDIGEST.QUANTILE', 'merged', .1, .5, .9)
        assert isinstance(results, list) and len(results) == 3, results
        for q, result in zip([.1, .5, .9], results):
            assert abs(float(result) - q*199) <= 2


def test_f11_t08():
    with Server() as server, server.client() as c:
        for n, low, step in [(100, -80, .5), (1000, 17, 2), (10000, -30000, 7)]:
            values = [low + step*i for i in range(n)]
            assert c.execute('DEL', 't') in (0, 1)
            assert c.execute('TDIGEST.CREATE', 't', 'COMPRESSION', 100) == b'OK'
            add_observations(c, 't', values)
            fractions = [0, .01, .13, .5, .82, .99, 1]
            results = list(map(float, c.execute('TDIGEST.QUANTILE', 't', *fractions)))
            assert len(results) == len(fractions)
            assert results[0] == values[0] and results[-1] == values[-1]
            for q, result in zip(fractions, results):
                assert abs(result - (low + q*(n-1)*step)) <= 2*step
            ranks = [0, 1, n//7, n//2, n-2, n-1]
            for command, reverse in [('TDIGEST.BYRANK', False), ('TDIGEST.BYREVRANK', True)]:
                results = list(map(float, c.execute(command, 't', *ranks, n, n+10)))
                assert len(results) == len(ranks) + 2
                for rank, result in zip(ranks, results):
                    expected = values[n-1-rank if reverse else rank]
                    assert abs(result - expected) <= .05*(values[-1]-values[0])
                assert results[-2:] == [-math.inf if reverse else math.inf] * 2
            queries = [low-step, values[0], values[n//4], values[n//2] + step/3, values[-1], values[-1]+step]
            for command, reverse in [('TDIGEST.RANK', False), ('TDIGEST.REVRANK', True)]:
                results = c.execute(command, 't', *queries)
                assert len(results) == len(queries)
                for x, result in zip(queries, results):
                    empirical = sum(v > x if reverse else v < x for v in values)
                    assert abs(float(result) - empirical) <= .05*n
            results = list(map(float, c.execute('TDIGEST.CDF', 't', *queries)))
            assert len(results) == len(queries)
            for x, result in zip(queries, results):
                empirical = (sum(v < x for v in values) + .5*values.count(x))/n
                assert abs(result - empirical) <= .05
            for lower, upper in [(0, 1), (.1, .6), (.7, .95)]:
                empirical = sum(values[int(n*lower):int(n*upper)]) / (int(n*upper)-int(n*lower))
                result = float(c.execute('TDIGEST.TRIMMED_MEAN', 't', lower, upper))
                assert abs(result - empirical) <= .05*(values[-1]-values[0])


def test_f11_t09():
    with Server() as server, server.client() as c:
        for compression in (None, 1, 1000):
            key = str(compression)
            options = [] if compression is None else ['COMPRESSION', compression]
            assert c.execute('TDIGEST.CREATE', key, *options) == b'OK'
            assert summary_fields(c, 'TDIGEST.INFO', key)[b'Compression'] == (100 if compression is None else compression)
        for compression in (0, -1, 1001, 1.5, 'bad'):
            error_code(c.execute('TDIGEST.CREATE', 'invalid', 'COMPRESSION', compression))
        for command, args in [('MIN', []), ('MAX', []), ('QUANTILE', [0, .5, 1]),
                              ('RANK', [0]), ('REVRANK', [0]), ('BYRANK', [0]),
                              ('BYREVRANK', [0]), ('CDF', [0]), ('TRIMMED_MEAN', [0, 1])]:
            error_code(c.execute('TDIGEST.' + command, 'missing', *args))
            result = c.execute('TDIGEST.' + command, 'None', *args)
            if command in ('MIN', 'MAX', 'TRIMMED_MEAN'):
                assert isinstance(result, bytes), (command, result)
                numbers = [result]
            else:
                assert isinstance(result, list) and len(result) == len(args), (command, result)
                numbers = result
            for number in numbers:
                if command in ('RANK', 'REVRANK'):
                    assert isinstance(number, int) and number == -2, (command, result)
                else:
                    assert math.isnan(float(number)), (command, result)
        for q in (-.1, 1.1):
            result = c.execute('TDIGEST.QUANTILE', 'None', q)
            assert isinstance(result, list) and len(result) == 1, result
            assert math.isnan(float(result[0])), result
        error_code(c.execute('TDIGEST.QUANTILE', 'None', 'bad'))
        for value in ('bad', 'not-a-number'):
            error_code(c.execute('TDIGEST.ADD', 'None', value))
        assert summary_fields(c, 'TDIGEST.INFO', 'None')[b'Observations'] == 0
        add_observations(c, 'None', [-5, 6])
        for q in (-.1, 1.1, 'bad'):
            error_code(c.execute('TDIGEST.QUANTILE', 'None', q))
        for lo, hi in [(-.1, .9), (.1, 1.1), (.6, .4), (.5, .5)]:
            error_code(c.execute('TDIGEST.TRIMMED_MEAN', 'None', lo, hi))
        assert summary_fields(c, 'TDIGEST.INFO', 'None')[b'Observations'] == 2
        assert list(map(float, c.execute('TDIGEST.BYRANK', 'None', 2))) == [math.inf]
        assert list(map(float, c.execute('TDIGEST.BYREVRANK', 'None', 2))) == [-math.inf]
