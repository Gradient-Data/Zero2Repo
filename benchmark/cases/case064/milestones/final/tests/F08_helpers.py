# feature: F08
"""Public update-family dispatch, capture and coverage projection for later features."""

UPDATE_JS = r'''
function updateFamily(v) {
  return v === 1 ? {encode: Y.encodeStateAsUpdate, apply: Y.applyUpdate,
    coverage: Y.createContentIdsFromUpdate, channel: 'update'} :
    {encode: Y.encodeStateAsUpdateV2, apply: Y.applyUpdateV2,
    coverage: Y.createContentIdsFromUpdateV2, channel: 'updateV2'};
}
function captureUpdates(doc, family) {
  const updates = [];
  doc.on(family.channel, bytes => updates.push(bytes.slice()));
  return updates;
}
function readUpdateCoverage(bytes, family) {
  const selected = family.coverage(bytes);
  const read = set => {
    const ranges = [];
    set.forEach((range, client) => ranges.push({client, clock: range.clock, len: range.len}));
    return ranges;
  };
  return {inserts: read(selected.inserts), deletes: read(selected.deletes)};
}
'''


class Coverage:
    """Canonical half-open identity intervals; work depends on row count.

    Never enumerate a product-chosen length. Finite caller-owned point sets can
    be compared without placing a limit on valid identity coordinates.
    """
    def __init__(self, intervals=()):
        merged = []
        for client, start, end in sorted(intervals):
            assert type(client) in (int, float)
            assert all(type(x) in (int, float) for x in (start, end))
            assert start <= end
            if start == end:
                continue
            if merged and merged[-1][0] == client and start <= merged[-1][2]:
                merged[-1] = (client, merged[-1][1], max(end, merged[-1][2]))
            else:
                merged.append((client, start, end))
        self.intervals = tuple(merged)

    @staticmethod
    def coerce(value):
        if isinstance(value, Coverage):
            return value
        assert isinstance(value, (set, frozenset)), value
        return Coverage((c, k, k+1) for c, k in value)

    def __bool__(self):
        return bool(self.intervals)

    @property
    def length(self):
        return sum(end-start for _, start, end in self.intervals)

    def __contains__(self, point):
        client, clock = point
        return any(c == client and start <= clock < end for c, start, end in self.intervals)

    def __repr__(self):
        return f'Coverage({self.intervals!r})'

    def __eq__(self, other):
        return self.intervals == self.coerce(other).intervals

    def __or__(self, other):
        return Coverage(self.intervals + self.coerce(other).intervals)

    def __and__(self, other):
        return Coverage((c, max(a, x), min(b, y))
                        for c, a, b in self.intervals
                        for d, x, y in self.coerce(other).intervals
                        if c == d and max(a, x) < min(b, y))

    def __sub__(self, other):
        result = []
        for c, a, b in self.intervals:
            cursor = a
            for d, x, y in self.coerce(other).intervals:
                if c != d or y <= cursor or x >= b:
                    continue
                if cursor < x:
                    result.append((c, cursor, x))
                cursor = max(cursor, y)
                if cursor >= b:
                    break
            if cursor < b:
                result.append((c, cursor, b))
        return Coverage(result)

    def __le__(self, other):
        return not (self - other)

    def isdisjoint(self, other):
        return not (self & other)


def coverage_ids(ranges):
    """Read exact coverage without expanding numeric lengths supplied by product."""
    intervals = []
    for item in ranges:
        assert type(item['client']) in (int, float), item
        assert type(item['clock']) in (int, float), item
        assert type(item['len']) is int, item
        assert item['len'] > 0, item
        intervals.append((item['client'], item['clock'], item['clock']+item['len']))
    return Coverage(intervals)


def coverage_progress(ranges):
    """Endpoints of captured, complete insertion history, without text-size assumptions."""
    result = {}
    for item in ranges:
        client = item['client']
        result[client] = max(result.get(client, 0), item['clock'] + item['len'])
    return result
