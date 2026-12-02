# feature: F06
"""Transaction grouping, scoped observation, net deltas and callback lifecycle."""

from _helpers import run_js
from F04_helpers import text_positions
from F05_helpers import assert_semantic_equal, decode_delta
from F06_helpers import replay_event, event_content_counts, event_content_effects


def test_f06_t01():
    result = run_js(r'''
const doc = new Y.Doc(), a = doc.get('a'), b = doc.get('b');
a.insert(0, 'abcd'); b.insert(0, 'pq');
const events = {a: [], b: []};
a.observe(e => events.a.push(e.delta.toJSON()));
b.observe(e => events.b.push(e.delta.toJSON()));
doc.transact(() => {
  a.delete(1, 2); a.insert(1, 'XY');
  doc.transact(() => { b.insert(1, '!'); a.insert(4, '?'); });
  b.delete(0, 1); b.setAttr('done', true);
});
emit({events, a: a.toDeltaDeep().toJSON(), b: b.toDeltaDeep().toJSON()});
''').value
    for key, old, new, attrs in [('a', 'abcd', 'aXYd?', {}),
                                 ('b', 'pq', '!q', {'done': True})]:
        assert len(result['events'][key]) == 1
        expected = {'name': None, 'attrs': attrs, 'positions': text_positions(new)}
        before = {'name': None, 'attrs': {}, 'positions': text_positions(old)}
        assert_semantic_equal(replay_event(before, result['events'][key][0]), expected)
        assert_semantic_equal(decode_delta(result[key]), expected)


def test_f06_t02():
    result = run_js(r'''
import * as delta from 'lib0/delta';
const doc = new Y.Doc(), root = doc.get();
const outer = {binding: 1}, inner = {binding: 1}, standalone = Symbol('origin');
let expected; const origins = [];
root.observe((event, transaction) => origins.push({
  event: event.transaction.origin === expected, argument: transaction.origin === expected
}));
expected = outer;
doc.transact(() => {
  root.insert(0, 'a');
  doc.transact(() => root.insert(1, 'b'), inner);
  root.applyDelta(delta.create().retain(2).insert('c').done(), inner);
}, outer);
expected = standalone;
root.applyDelta(delta.create().retain(3).insert('d').done(), standalone);
expected = null; root.insert(4, 'e');
emit({origins, text: root.toString()});
''').value
    assert result == {'origins': [{'event': True, 'argument': True}] * 3,
                      'text': 'abcde'}


def test_f06_t03():
    result = run_js(r'''
const doc = new Y.Doc(), parent = doc.get('parent'), other = doc.get('other');
const child = new Y.Node(); parent.insert(0, [child]);
const records = {parent: [], child: [], deep: []};
const read = (e, node) => ({target: e.target === node, current: e.currentTarget === node,
  keys: Array.from(e.keysChanged).sort(), content: e.childListChanged,
  delta: e.deltaDeep.toJSON()});
const p = e => records.parent.push(read(e, parent));
const c = e => records.child.push(read(e, child));
const deep = e => records.deep.push(read(e, parent));
parent.observe(p); child.observe(c); parent.observeDeep(deep);
child.setAttr('color', 'green'); parent.insert(1, 'tail'); other.insert(0, 'unrelated');
const live = structuredClone(records);
parent.unobserve(p); child.unobserve(c); parent.unobserveDeep(deep);
child.setAttr('color', 'blue'); parent.insert(5, '!');
emit({live, after: records, state: parent.toDeltaDeep().toJSON(), color: child.getAttr('color')});
''').value
    live = result['live']
    assert len(live['parent']) == len(live['child']) == 1
    assert len(live['deep']) == 2
    for key in live:
        for record in live[key]:
            assert record['target'] is True and record['current'] is True
    assert live['parent'][0]['keys'] == []
    assert live['parent'][0]['content'] is True
    assert live['child'][0]['keys'] == ['color']
    assert live['child'][0]['content'] is False
    before = {'name': None, 'attrs': {}, 'positions': [
        ('node', {'name': None, 'attrs': {}, 'positions': []}, {})]}
    expected = {'name': None, 'attrs': {}, 'positions': [
        ('node', {'name': None, 'attrs': {'color': 'green'}, 'positions': []}, {})]}
    assert_semantic_equal(replay_event(before, live['deep'][0]['delta']), expected)
    expected['positions'] += text_positions('tail')
    assert_semantic_equal(replay_event(replay_event(before, live['deep'][0]['delta']),
                                       live['deep'][1]['delta']), expected)
    assert result['after'] == live
    assert result['color'] == 'blue'
    expected['positions'][0][1]['attrs']['color'] = 'blue'
    expected['positions'] += text_positions('!')
    assert_semantic_equal(decode_delta(result['state']), expected)


def test_f06_t04():
    result = run_js(r'''
const doc = new Y.Doc(), root = doc.get(), child = new Y.Node();
root.insert(0, 'abcd'); root.insert(4, [child]); child.insert(0, 'old');
const sibling = new Y.Node(); root.insert(5, [sibling]); sibling.insert(0, 'side');
const ordinary = [], deep = [];
root.observe(e => ordinary.push(e.delta.toJSON()));
root.observeDeep(e => deep.push(e.deltaDeep.toJSON()));
doc.transact(() => {
  root.delete(1, 1); root.insert(1, 'X'); child.insert(3, '!');
  sibling.delete(1, 2); sibling.insert(1, 'XY');
  root.insert(6, 'temporary'); root.delete(6, 9);
});
emit({ordinary, deep, state: root.toDeltaDeep().toJSON()});
''').value
    before = {'name': None, 'attrs': {}, 'positions': text_positions('abcd') + [
        ('node', {'name': None, 'attrs': {}, 'positions': text_positions('old')}, {}),
        ('node', {'name': None, 'attrs': {}, 'positions': text_positions('side')}, {})]}
    expected = {'name': None, 'attrs': {}, 'positions': text_positions('aXcd') + [
        ('node', {'name': None, 'attrs': {}, 'positions': text_positions('old!')}, {}),
        ('node', {'name': None, 'attrs': {}, 'positions': text_positions('sXYe')}, {})]}
    assert len(result['ordinary']) == len(result['deep']) == 1
    assert event_content_counts(result['ordinary'][0]) == (1, 1)
    # Both versions must describe the direct edit; only the deep version is
    # required to carry the nested edit.
    shallow = replay_event(before, result['ordinary'][0])
    assert_semantic_equal(shallow['positions'][:4], text_positions('aXcd'))
    assert len(shallow['positions']) == 6
    assert_semantic_equal(replay_event(before, result['deep'][0]), expected)
    # FP-06.04: survivors are retained, at every depth; packing is immaterial.
    effects = event_content_effects(result['deep'][0])
    assert {path: counts for path, counts in effects.items() if counts != (0, 0)} == {
        (): (1, 1), (4,): (1, 0), (5,): (2, 2)}
    assert_semantic_equal(decode_delta(result['state']), expected)


def test_f06_t05():
    result = run_js(r'''
const root = new Y.Doc().get(), trace = []; let calls = 0;
root.observe(() => {
  const n = ++calls; trace.push(['enter', n, root.toString()]);
  if (n === 1) root.insert(1, 'B');
  trace.push(['leave', n, root.toString()]);
});
root.insert(0, 'A'); trace.push(['returned', root.toString()]);
emit(trace);
''').value
    assert result == [['enter', 1, 'A'], ['leave', 1, 'AB'],
                      ['enter', 2, 'AB'], ['leave', 2, 'AB'], ['returned', 'AB']]


def test_f06_t06():
    result = run_js(r'''
const doc = new Y.Doc(), root = doc.get(), peer = new Y.Doc();
const callbacks = []; let updates = 0;
const fail = () => { throw new Error('deliberate observer failure'); };
root.observe(fail);
root.observe(e => callbacks.push(e.delta.toJSON()));
doc.on('update', bytes => { updates++; Y.applyUpdate(peer, bytes); });
let threw = false;
try { root.insert(0, 'first'); } catch (error) { threw = true; }
const first = {threw, text: root.toString(), peer: peer.get().toString(),
               callbacks: callbacks.length, updates};
root.unobserve(fail); root.insert(5, '!');
emit({first, text: root.toString(), peer: peer.get().toString(), callbacks, updates});
''').value
    first = result['first']
    assert first['threw'] is True
    assert first['text'] == first['peer'] == 'first'
    assert first['callbacks'] == 1
    assert first['updates'] >= 1
    assert result['text'] == result['peer'] == 'first!'
    assert result['updates'] > first['updates']
    assert len(result['callbacks']) == 2
    state = {'name': None, 'attrs': {}, 'positions': []}
    for change, expected in zip(result['callbacks'], ['first', 'first!']):
        state = replay_event(state, change)
        assert_semantic_equal(state['positions'], text_positions(expected))
