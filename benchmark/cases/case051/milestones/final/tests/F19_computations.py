# feature: F19
"""Registered scalar, grouped and table-producing computations used by SQL."""
from F18_helpers import P, I, S, integration_api
from _helpers import unordered_equal
from F19_helpers import (run_computation, scalar_definition, register_scalar,
                         register_aggregate, register_table, computation_error)


def test_scalar_types_overloads_nulls_and_errors():
    run_computation('_scalar_types_overloads_nulls_and_errors')


def _scalar_types_overloads_nulls_and_errors():
    with integration_api() as a:
        a.rows('SET errors_as_json=true')
        definitions = [scalar_definition(a, 'f19_choose', 5, lambda x: x*7-2),
                       scalar_definition(a, 'f19_choose', 11, lambda x: int(x*10)+91)]
        overloads = P(a.call('create_scalar_function_set', P, [S], b'f19_choose'))
        for handle, callback, failures in definitions:
            assert a.call('add_scalar_function_to_set', I, [P, P], overloads, handle) == 0
        assert a.call('register_scalar_function_set', I, [P, P], a.con, overloads) == 0
        for handle, _, _ in definitions:
            a.destroy('scalar_function', handle)
        a.destroy('scalar_function_set', overloads)
        r = a.query('SELECT f19_choose(i::BIGINT) AS answer FROM (VALUES (-8),(0),(19)) t(i)')
        assert r.status == 0 and r.error is None
        assert unordered_equal(r.rows, ((-58,), (-2,), (131,))), r.rows
        assert a.rows('SELECT f19_choose(NULL::BIGINT)') == ((None,),)
        assert r.columns[0].logical_type.name == 'BIGINT'
        assert unordered_equal(a.rows('SELECT f19_choose(x::DOUBLE) FROM (VALUES (1.5),(-2.25)) t(x)'), ((106,), (69,)))
        computation_error(a, 'SELECT f19_choose([1,2])', 'Binder')
        special = register_scalar(a, 'f19_null', lambda x: 812 if x is None else x*7-2, special=True)
        assert unordered_equal(a.rows('SELECT f19_null(i::BIGINT) FROM (VALUES (NULL),(4),(-2)) t(i)'), ((812,), (26,), (-16,)))
        assert a.rows('SELECT f19_null(NULL::BIGINT)') == ((812,),)
        failing = register_scalar(a, 'f19_scalar_error', lambda x: x, cause='caller scalar sentinel 19')
        computation_error(a, 'SELECT f19_scalar_error(i) FROM range(10) t(i)', 'Invalid Input', 'caller scalar sentinel 19')
        assert a.rows('SELECT f19_choose(3::BIGINT)') == ((19,),)
        assert not any(item[2] for item in definitions)
        varying = register_scalar(a, 'f19_validity',
                                  lambda x: 415 if x is None else (None if x == 4 else x*7-2),
                                  caller_nulls=True)
        assert a.rows('SELECT f19_validity(i::BIGINT) FROM (VALUES (1,NULL),(2,4),(3,-2),(4,NULL),(5,7)) t(k,i) ORDER BY k') == ((415,),(None,),(-16,),(415,),(47,))
        assert a.rows('SELECT f19_validity(NULL::BIGINT)') == ((None,),)
        assert not special[1] and not failing[1] and not varying[1]


def test_registered_grouped_aggregate_and_error():
    run_computation('_registered_grouped_aggregate_and_error')


def _registered_grouped_aggregate_and_error():
    with integration_api() as a:
        a.rows('SET errors_as_json=true')
        live = register_aggregate(a, 'f19_energy')
        expected = tuple((g, sum(i*i+3 for i in range(5031) if i%9 == g and i%11 != 0)) for g in range(9))
        assert a.rows('SELECT i%9 AS g, f19_energy(CASE WHEN i%11=0 THEN NULL ELSE i END) FROM range(5031) t(i) GROUP BY g ORDER BY g') == expected
        assert a.rows('SELECT f19_energy(i) FROM (VALUES (2::BIGINT),(-7),(NULL),(4)) t(i)') == ((78,),)
        failed = register_aggregate(a, 'f19_aggregate_error', cause='caller aggregate sentinel 23')
        computation_error(a, 'SELECT i%3, f19_aggregate_error(i) FROM range(100) t(i) GROUP BY 1', 'Invalid Input', 'caller aggregate sentinel 23')
        assert a.rows('SELECT f19_energy(5::BIGINT)') == ((28,),)
        assert not live[1] and not failed[1]


def test_registered_table_relation_and_consumption_error():
    run_computation('_registered_table_relation_and_consumption_error')


def _registered_table_relation_and_consumption_error():
    with integration_api() as a:
        a.rows('SET errors_as_json=true')
        live = register_table(a, 'f19_rows')
        r = a.query('SELECT * FROM f19_rows(691) ORDER BY ordinal')
        assert r.status == 0 and r.error is None
        assert tuple((c.name, c.logical_type.name) for c in r.columns) == (('ordinal','BIGINT'),('payload','BIGINT'))
        assert r.rows == tuple((i, i*i-2*i) for i in range(691))
        assert a.rows('SELECT t.ordinal, t.payload, v.tag FROM f19_rows(691) t JOIN (VALUES (3,99),(128,71),(690,42)) v(k,tag) ON t.ordinal=v.k WHERE t.payload>0 ORDER BY t.ordinal') == ((3,3,99),(128,16128,71),(690,474720,42))
        assert a.rows('SELECT * FROM f19_rows(0)') == ()
        failed = register_table(a, 'f19_table_error', cause='caller table sentinel 31')
        computation_error(a, 'SELECT * FROM f19_table_error(691)', 'Invalid Input', 'caller table sentinel 31')
        assert a.rows('SELECT * FROM f19_rows(2) ORDER BY ordinal') == ((0,0),(1,-1))
        assert not live[1] and not failed[1]
        for registration in (live, failed):
            a.destroy('logical_type', registration[0][-1])
