# feature: F09
"""Public row-pattern output, resumption and specification validation."""
from F01_helpers import sql_rows
from F02_helpers import scalar_error
from F05_helpers import relational_connection


def test_match_output_empty_and_unmatched_rows(relational_connection):
    c = relational_connection
    source = '(VALUES (4,9),(2,7),(1,3),(3,-2),(5,-4)) t(seq,v)'
    prefix = f'''SELECT seq,n,cls,m FROM {source} MATCH_RECOGNIZE (
        ORDER BY seq MEASURES count(*) AS n, CLASSIFIER() AS cls,
        MATCH_NUMBER() AS m '''
    suffix = ' PATTERN (A*) DEFINE A AS v>0) ORDER BY seq'
    shown = ((1,1,'A',1),(2,2,'A',1),(3,0,None,2),(4,1,'A',3),(5,0,None,4))
    for output in ('ALL ROWS PER MATCH', 'ALL ROWS PER MATCH SHOW EMPTY MATCHES'):
        assert sql_rows(c, prefix+output+suffix) == shown
    assert sql_rows(c, prefix+'ALL ROWS PER MATCH OMIT EMPTY MATCHES'+suffix) == (shown[0],shown[1],shown[3])
    assert sql_rows(c, prefix+'ALL ROWS PER MATCH WITH UNMATCHED ROWS'+suffix.replace('A*','A+')) == (
        (1,1,'A',1),(2,2,'A',1),(3,None,None,None),(4,1,'A',2),(5,None,None,None))
    # Project named measures explicitly; decoration column positions are irrelevant.
    one = f'''SELECT start_at,end_at,n FROM {source} MATCH_RECOGNIZE (
        ORDER BY seq MEASURES FIRST(seq) AS start_at,LAST(seq) AS end_at,count(*) AS n
        {{output}} PATTERN (A+) DEFINE A AS v>0) ORDER BY start_at'''
    for output in ('', 'ONE ROW PER MATCH'):
        assert sql_rows(c, one.format(output=output)) == ((1,2,2),(4,4,1))
    excluded = prefix+'ALL ROWS PER MATCH PATTERN ({- A -} A) DEFINE A AS v>0) ORDER BY seq'
    assert sql_rows(c, excluded) == ((2,2,'A',1),)
    scalar_error(c, excluded.replace('ALL ROWS PER MATCH', 'ALL ROWS PER MATCH WITH UNMATCHED ROWS'), 'Binder')


def test_resumption_positions_and_invalid_targets(relational_connection):
    c = relational_connection
    template = '''SELECT start_at,end_at FROM (VALUES (6),(2),(5),(1),(4),(3)) t(i)
        MATCH_RECOGNIZE (ORDER BY i MEASURES FIRST(i) AS start_at,LAST(i) AS end_at
        {skip} PATTERN (A B B) DEFINE A AS true,B AS true) ORDER BY start_at'''
    for skip,expected in (
        ('',((1,3),(4,6))),
        ('AFTER MATCH SKIP PAST LAST ROW',((1,3),(4,6))),
        ('AFTER MATCH SKIP TO NEXT ROW',((1,3),(2,4),(3,5),(4,6))),
        ('AFTER MATCH SKIP TO FIRST B',((1,3),(2,4),(3,5),(4,6))),
        ('AFTER MATCH SKIP TO LAST B',((1,3),(3,5))),
    ):
        assert sql_rows(c, template.format(skip=skip)) == expected
    for target in ('FIRST A','LAST A'):
        scalar_error(c, template.format(skip='AFTER MATCH SKIP TO '+target), 'Invalid Input')
    absent = template.replace('(A B B)', '(A B?)').replace('B AS true','B AS false')
    scalar_error(c, absent.format(skip='AFTER MATCH SKIP TO LAST B'), 'Invalid Input')


def test_invalid_specifications_and_unbound_variable_comparison(relational_connection):
    c = relational_connection
    template = '''SELECT n FROM (VALUES (1,3),(2,5),(3,8)) t(i,v)
        MATCH_RECOGNIZE (ORDER BY i MEASURES {measures}
        PATTERN ({pattern}) {subset} DEFINE {definitions})'''
    valid = dict(measures='count(*) AS n',pattern='A B',subset='',definitions='A AS v>0,B AS v>0')
    assert sql_rows(c, template.format(**valid)) == ((2,),)
    invalid = (
        ({'pattern':'A{3,2}'}, 'Parser'),
        ({'definitions':'A AS true,A AS false,B AS true'}, 'Binder'),
        ({'measures':'count(*) AS n,sum(v) AS n'}, 'Binder'),
        ({'subset':'SUBSET U=(A,Z)'}, 'Binder'),
        ({'definitions':'A AS v>(SELECT 0),B AS true'}, 'Binder'),
        ({'definitions':'A AS v>FINAL LAST(A.v),B AS true'}, 'Binder'),
    )
    for changes,category in invalid:
        scalar_error(c, template.format(**(valid | changes)), category)
    unavailable = valid | {'definitions':'A AS B.v>0,B AS true'}
    assert sql_rows(c, template.format(**unavailable)) == ()
    # Same data and pattern, a bound reference instead: the successful match is live.
    assert sql_rows(c, template.format(**(valid | {'definitions':'A AS v>0,B AS A.v>0'}))) == ((2,),)


def test_partitioned_pattern_constructs(relational_connection):
    # Independent regular-language judgments apply because the predicates are
    # disjoint, ordering is total and no tested expression has a nullable loop.
    from itertools import permutations
    from F09_helpers import regular_partition_matches

    c = relational_connection
    records = []
    for p, text in ((1,'AABAAACABBACABACBA'), (2,'BACAAABBACAB')):
        records.extend((p,i,label,10*p+i) for i,label in enumerate(text,1))
    # Deliberately supply the relation in the opposite physical order.
    values = ','.join(f"({p},{i},'{label}',{v})" for p,i,label,v in reversed(records))
    source = f'(VALUES {values}) t(p,seq,tag,v)'
    cases = (
        ('A B', 'AB', (), 'A AS tag=\'A\',B AS tag=\'B\''),
        ('(A B | C A)', '(AB|CA)', (), "A AS tag='A',B AS tag='B',C AS tag='C'"),
        ('A (B A)?', 'A(BA)?', (), "A AS tag='A',B AS tag='B'"),
        ('A{2}', 'A{2}', (), "A AS tag='A'"),
        ('A{1,2}', 'A{1,2}', (), "A AS tag='A'"),
        ('A{2,}', 'A{2,}', (), "A AS tag='A'"),
        ('A+ B?', 'A+B?', (), "A AS tag='A',B AS tag='B'"),
        ('A+? B?', 'A+?B?', (), "A AS tag='A',B AS tag='B'"),
        ('A B* C', 'AB*C', (), "A AS tag='A',B AS tag='B',C AS tag='C'"),
        ('A B*? C', 'AB*?C', (), "A AS tag='A',B AS tag='B',C AS tag='C'"),
        ('^ A+', '^A+', (), "A AS tag='A'"),
        ('A+ $', 'A+$', (), "A AS tag='A'"),
        ('A {- B -} A', 'ABA', ('B',), "A AS tag='A',B AS tag='B'"),
        ('PERMUTE(A,B,C)', '('+'|'.join(''.join(x) for x in permutations('ABC'))+')', (),
         "A AS tag='A',B AS tag='B',C AS tag='C'"),
        # U has no predicate and therefore accepts any physical row.
        ('A U B', 'A.B', (), "A AS tag='A',B AS tag='B'"),
    )
    for pattern, expression, excluded, definitions in cases:
        matches = regular_partition_matches(records, expression)
        expected = []
        for p, number, ordered, start, stop in matches:
            for seq, tag, value in ordered[start:stop]:
                if tag not in excluded:
                    expected.append((p,seq,ordered[start][0],ordered[stop-1][0],stop-start))
        # Every construct has a live match; an empty/constant implementation
        # cannot pass even those cases that also exclude some input rows.
        assert expected, pattern
        sql = f'''SELECT p,seq,ms,me,n FROM {source} MATCH_RECOGNIZE (
            PARTITION BY p ORDER BY seq
            MEASURES FINAL FIRST(seq) AS ms,FINAL LAST(seq) AS me,FINAL count(*) AS n
            ALL ROWS PER MATCH OMIT EMPTY MATCHES PATTERN ({pattern}) DEFINE {definitions}
        ) ORDER BY p,seq'''
        assert sql_rows(c, sql) == tuple(expected), pattern


    # Both variables accept each positive row. Greedy A+ must give its final
    # row back to B after initially consuming the whole positive run.
    assert sql_rows(c, """SELECT first_seq,last_seq,a_total,b_total
        FROM (VALUES (4,13),(2,5),(7,7),(1,3),(5,-1),(6,2),(3,8)) t(i,v)
        MATCH_RECOGNIZE (ORDER BY i MEASURES
            FINAL FIRST(i) AS first_seq,FINAL LAST(i) AS last_seq,
            FINAL sum(A.v) AS a_total,FINAL sum(B.v) AS b_total
            PATTERN (A+ B) DEFINE A AS v>0,B AS v>0)
        ORDER BY first_seq""") == ((1,4,16,13),(6,7,2,7))


def test_named_measures_navigation_subsets_and_scopes(relational_connection):
    from F09_helpers import regular_partition_matches

    c = relational_connection
    records = [
        (1,1,'C',4),(1,2,'A',11),(1,3,'B',3),(1,4,'B',8),(1,5,'C',6),
        (1,6,'A',17),(1,7,'B',2),(1,8,'C',13),(1,9,'B',19),
        (2,1,'A',23),(2,2,'B',5),(2,3,'C',7),(2,4,'A',31),
        (2,5,'B',9),(2,6,'B',12),(2,7,'C',15),
    ]
    values = ','.join(f"({p},{i},'{tag}',{v})" for p,i,tag,v in reversed(records))
    source = f'(VALUES {values}) t(p,seq,tag,v)'
    expected = []
    for p, number, ordered, start, stop in regular_partition_matches(records, 'AB+C'):
        whole = ordered[start:stop]
        bs = [r for r in whole if r[1]=='B']
        union = [r for r in whole if r[1] in ('A','C')]
        for offset in range(start, stop):
            seq, tag, value = ordered[offset]
            prefix = ordered[start:offset+1]
            prefix_b = [r for r in prefix if r[1]=='B']
            expected.append((p,seq,number,tag,
                bs[0][2],bs[-1][2],
                prefix_b[-1][2] if prefix_b else None,
                ordered[offset-1][2] if offset else None,
                ordered[offset+1][2] if offset+1<len(ordered) else None,
                sum(r[2] for r in prefix),sum(r[2] for r in whole),
                sum(r[2] for r in bs),sum(r[2] for r in union),
                len(prefix_b),len(bs)))
    sql = f'''SELECT p,seq,m,cls,b_first,b_last,b_running,prev_v,next_v,
        run_sum,fin_sum,b_sum,u_sum,run_b_count,fin_b_count
        FROM {source} MATCH_RECOGNIZE (
        PARTITION BY p ORDER BY seq MEASURES
        MATCH_NUMBER() AS m,CLASSIFIER() AS cls,
        FINAL FIRST(B.v) AS b_first,FINAL LAST(B.v) AS b_last,
        RUNNING LAST(B.v) AS b_running,PREV(v) AS prev_v,NEXT(v) AS next_v,
        RUNNING sum(v) AS run_sum,FINAL sum(v) AS fin_sum,
        FINAL sum(B.v) AS b_sum,FINAL sum(U.v) AS u_sum,
        RUNNING count(B.v) AS run_b_count,FINAL count(B.v) AS fin_b_count
        ALL ROWS PER MATCH PATTERN (A B+ C) SUBSET U=(A,C)
        DEFINE A AS tag='A',B AS tag='B',C AS tag='C') ORDER BY p,seq'''
    assert sql_rows(c, sql) == tuple(expected)
