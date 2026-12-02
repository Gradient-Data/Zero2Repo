# feature: F12
"""Historical snapshots through public capture, read and restoration entries."""

from _helpers import run_js
from F04_helpers import text_positions
from F05_helpers import decode_delta, assert_semantic_equal
from F08_helpers import UPDATE_JS


def test_f12_t01():
    result = run_js(r'''
const doc = new Y.Doc();
const root = doc.get();
const snaps = [Y.snapshot(doc)];
root.insert(0, 'oak');
snaps.push(Y.snapshot(doc));
const unchanged = Y.snapshot(doc);
root.delete(0, 3);
snaps.push(Y.snapshot(doc));
root.insert(0, 'oak');
snaps.push(Y.snapshot(doc));
const codecs = [[Y.encodeSnapshot, Y.decodeSnapshot],
                [Y.encodeSnapshotV2, Y.decodeSnapshotV2]];
const saved = codecs.map(([encode, decode]) => snaps.map(s => decode(encode(s))));
// More edits after capture and serialization must not change either record.
root.delete(0, 1);
const replica = new Y.Doc();
Y.applyUpdate(replica, Y.encodeStateAsUpdate(doc));
emit({same: Y.equalSnapshots(snaps[1], unchanged),
  matrix: snaps.map(a => snaps.map(b => Y.equalSnapshots(a, b))),
  roundtrips: saved.map(row => row.map(a => snaps.map(b => Y.equalSnapshots(a, b)))),
  replicated: Y.equalSnapshots(Y.snapshot(doc), Y.snapshot(replica)),
  latestDifferent: snaps.map(s => Y.equalSnapshots(s, Y.snapshot(doc)))});
''').value
    diagonal = [[i == j for j in range(4)] for i in range(4)]
    assert_semantic_equal(result, {'same': True, 'matrix': diagonal,
        'roundtrips': [diagonal, diagonal], 'replicated': True,
        'latestDifferent': [False] * 4})


def test_f12_t02():
    payload = run_js(r'''
import * as delta from 'lib0/delta';
const doc = new Y.Doc({gc: false});
const root = doc.get('tree');
root.setAttr('version', 1);
root.insert(0, 'ab', {bold: true});
const child = new Y.Node('Branch');
root.insert(2, [child], {role: 'branch'});
child.setAttr('label', 'old');
const leaf = new Y.Node('Leaf');
child.insert(0, [leaf]);
leaf.insert(0, 'seed', {ink: 'green'});
root.insert(3, ['tail']);
const first = Y.snapshot(doc);
root.delete(0, 1);
root.applyDelta(delta.create().retain(1, {bold: null, italic: true}).done());
child.setAttr('label', 'middle');
leaf.delete(0, 1);
root.delete(2, 1);
const second = Y.snapshot(doc);
root.setAttr('version', 3);
root.delete(1, 1); // Delete the entire shared subtree after the snapshot.
root.insert(1, 'now');
// Capture bytes only; no live snapshot, object identity or source document
// crosses the process boundary.
emit({history: Y.encodeStateAsUpdate(doc), snapshots:
  [Y.encodeSnapshot, Y.encodeSnapshotV2].map(encode => [first, second].map(s => encode(s)))});
''').value
    assert isinstance(payload['history'], bytes)
    assert all(isinstance(b, bytes) for row in payload['snapshots'] for b in row)
    result = run_js(r'''
const read = d => d.get('tree').toDeltaDeep().toJSON();
const decoders = [Y.decodeSnapshot, Y.decodeSnapshotV2];
emit(input.snapshots.map((encoded, i) => {
  const doc = new Y.Doc({gc: false}); Y.applyUpdate(doc, input.history);
  const before = read(doc);
  const restored = encoded.map(bytes => Y.createDocFromSnapshot(doc, decoders[i](bytes)));
  const historical = restored.map(read);
  const after = read(doc);
  restored[0].get('tree').insert(0, '!');
  return {historical, before, after, afterIndependentEdit: read(doc),
    separate: restored.map(d => d !== doc)};
}));
''', input=payload).value
    leaf = {'name': 'Leaf', 'attrs': {},
            'positions': text_positions('seed', {'ink': 'green'})}
    branch = {'name': 'Branch', 'attrs': {'label': 'old'},
              'positions': [('node', leaf, {})]}
    first = {'name': None, 'attrs': {'version': 1},
             'positions': text_positions('ab', {'bold': True}) + [
                 ('node', branch, {'role': 'branch'}), ('embed', 'tail', {})]}
    second_leaf = dict(leaf, positions=text_positions('eed', {'ink': 'green'}))
    second_branch = dict(branch, attrs={'label': 'middle'},
                         positions=[('node', second_leaf, {})])
    second = dict(first, positions=text_positions('b', {'italic': True}) + [
        ('node', second_branch, {'role': 'branch'})])
    current = {'name': None, 'attrs': {'version': 3},
               'positions': text_positions('b', {'italic': True}) + text_positions('now')}
    assert len(result) == 2
    for restored_family in result:
        assert len(restored_family['historical']) == 2
        for actual, expected in zip(restored_family['historical'], [first, second]):
            assert_semantic_equal(decode_delta(actual), expected)
        for key in ('before', 'after', 'afterIndependentEdit'):
            assert_semantic_equal(decode_delta(restored_family[key]), current)
        assert_semantic_equal(restored_family['separate'], [True, True])


def test_f12_t03():
    result = run_js(r'''
const outcomes = [];
for (const options of [undefined, {gc: false}]) {
  const doc = new Y.Doc(options);
  doc.get().insert(0, 'kept');
  const snap = Y.snapshot(doc);
  // Even without deleted content, disabled retention must refuse restoration.
  let outcome;
  try {
    const restored = Y.createDocFromSnapshot(doc, snap);
    outcome = {kind: 'returned', content: restored.get().toArray().join('')};
  } catch (error) {
    if (!(error instanceof Error)) throw error;
    outcome = {kind: 'thrown'};
  }
  outcomes.push({outcome, source: doc.get().toArray().join('')});
}
emit(outcomes);
''').value
    assert result == [
        {'outcome': {'kind': 'thrown'}, 'source': 'kept'},
        {'outcome': {'kind': 'returned', 'content': 'kept'}, 'source': 'kept'}]


def test_f12_t04():
    result = run_js(r'''
const doc = new Y.Doc({gc: false});
const node = doc.get();
const snaps = [Y.snapshot(doc)];
node.setAttr('color', 'red'); node.setAttr('removed', 7);
node.setAttr('stable', false);
snaps.push(Y.snapshot(doc));
node.setAttr('color', 'blue'); node.deleteAttr('removed');
node.setAttr('added', {count: 2});
snaps.push(Y.snapshot(doc));
node.setAttr('color', 'green'); node.deleteAttr('added');
node.setAttr('removed', 9);
emit({historical: snaps.map(s => node.getAttrs(s)), current: node.getAttrs()});
''').value
    assert_semantic_equal(result, {'historical': [{},
        {'color': 'red', 'removed': 7, 'stable': False},
        {'color': 'blue', 'stable': False, 'added': {'count': 2}}],
        'current': {'color': 'green', 'removed': 9, 'stable': False}})


def test_f12_t05():
    result = run_js(UPDATE_JS + r'''
const doc = new Y.Doc();
const family = updateFamily(1);
const updates = captureUpdates(doc, family);
const snaps = [Y.snapshot(doc)];
doc.get().insert(0, 'abcd');
snaps.push(Y.snapshot(doc));
doc.get().delete(0, 2);
snaps.push(Y.snapshot(doc));
const combined = family.encode(doc);
doc.get().delete(0, 1);
snaps.push(Y.snapshot(doc));
emit({count: updates.length, matrix: snaps.map(s =>
  [updates[0], updates[1], combined, updates[2]].map(u => Y.snapshotContainsUpdate(s, u)))});
''').value
    assert_semantic_equal(result, {'count': 3, 'matrix': [
        [False, False, False, False],
        [True, False, False, False],
        [True, True, True, False],
        [True, True, True, True]]})
