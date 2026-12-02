# feature: F10
"""Finite identity oracles and direct public range projections."""
from F08_helpers import UPDATE_JS, coverage_ids, Coverage
from F05_helpers import assert_semantic_equal

SELECTION_JS = UPDATE_JS + r'''
function buildSet(ops) {
  const s = Y.createIdSet();
  for (const [c, k, n] of ops) s.add(c, k, n);
  return s;
}
function buildMap(ops) {
  const m = Y.createIdMap();
  for (const [c, k, n, attrs] of ops)
    m.add(c, k, n, attrs.map(([name, val]) => Y.createContentAttribute(name, val)));
  return m;
}
function rangeRows(s, metadata = false) {
  const rows = [];
  s.forEach((r, client) => rows.push(metadata ?
    {client, clock:r.clock, len:r.len, attrs:r.attrs.map(a => [a.name,a.val])} :
    {client, clock:r.clock, len:r.len}));
  return rows;
}
function inspectRanges(s, client, clock, len, metadata = false) {
  return {covered:s.coveredLength(client,clock,len),
    slices:s.slice(client,clock,len).map(r => metadata ?
      {clock:r.clock,len:r.len,attrs:r.attrs == null ? null : r.attrs.map(a=>[a.name,a.val])} :
      {clock:r.clock,len:r.len,exists:r.exists})};
}
function selectPublicHistory(bytes, family, direction = 'inserts') {
  return family.coverage(bytes)[direction];
}
'''


def identity_model(ops):
    return {(c, k) for c, start, n, *rest in ops for k in range(start, start+n)}


def association_model(ops):
    result = {}
    for c, start, n, attrs in ops:
        for k in range(start, start+n):
            result.setdefault((c, k), [])
            for attr in attrs:
                if not any(_same_value(attr, old) for old in result[c, k]):
                    result[c, k].append(attr)
    return result


def _same_value(a, b):
    try:
        assert_semantic_equal(a, b)
    except AssertionError:
        return False
    return True


def associations_equal(actual, expected):
    # Association order is immaterial; JS booleans and numbers are distinct,
    # including inside arrays and objects transported through a codec.
    assert all(any(_same_value(a, b) for b in expected) for a in actual), (actual, expected)
    assert all(any(_same_value(a, b) for a in actual) for b in expected), (actual, expected)


def assert_map_rows(rows, expected):
    assert coverage_ids(rows) == set(expected)
    for r in rows:
        for (client, clock), attrs in expected.items():
            if client == r['client'] and r['clock'] <= clock < r['clock']+r['len']:
                associations_equal(r['attrs'], attrs)


def assert_inspection(observation, client, start, length, expected, metadata=False):
    """Exact partition comparison, bounded by row count, never returned length."""
    query = Coverage([(client, start, start+length)])
    selected = Coverage.coerce(set(expected) if isinstance(expected, dict) else expected)
    seen = Coverage()
    for r in observation['slices']:
        assert type(r['clock']) in (int, float) and type(r['len']) is int and r['len'] > 0, r
        assert start <= r['clock'] < r['clock']+r['len'] <= start+length, r
        portion = Coverage([(client,r['clock'],r['clock']+r['len'])])
        assert seen.isdisjoint(portion), (seen,portion)
        seen = seen | portion
        present = portion <= selected
        assert present or portion.isdisjoint(selected), (r,selected)
        if metadata:
            if present:
                assert r['attrs'] is not None
                # Equality to the finite expected coverage bounds this enumeration.
                for (writer, clock), attrs in expected.items():
                    if writer == client and r['clock'] <= clock < r['clock']+r['len']:
                        associations_equal(r['attrs'], attrs)
            else:
                assert r['attrs'] is None
        else:
            assert r['exists'] is present
    assert seen == query, (seen,query)
    assert type(observation['covered']) in (int,float)
    assert observation['covered'] == (selected & query).length
