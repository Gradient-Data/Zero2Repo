# feature: F07
"""Reactive node state, delta streams, bindings, and teardown."""

from _helpers import run_js
from F04_helpers import text_positions
from F05_helpers import assert_semantic_equal, decode_delta
from F06_helpers import replay_event


def test_f07_t01():
    result = run_js(r'''
const doc = new Y.Doc(), root = doc.get('root');
const child = new Y.Node('child');
root.insert(0, 'ab'); root.insert(2, [child]); child.insert(0, 'xy');
const initial = root.delta.toJSON();
const events = [], checkpoints = [];
root.on('delta', d => events.push(d.toJSON()));
root.insert(1, 'Q'); checkpoints.push({end: events.length, state: root.delta.toJSON()});
child.insert(1, 'Z'); checkpoints.push({end: events.length, state: root.delta.toJSON()});
root.setAttr('kind', 'live'); checkpoints.push({end: events.length, state: root.delta.toJSON()});
doc.transact(() => { root.insert(0, '!'); child.insert(0, '?'); root.setAttr('kind', 'grouped'); });
checkpoints.push({end: events.length, state: root.delta.toJSON()});
emit({initial, events, checkpoints});
''').value
    before = {'name': None, 'attrs': {}, 'positions': text_positions('ab') + [
        ('node', {'name': 'child', 'attrs': {}, 'positions': text_positions('xy')}, {})]}
    assert_semantic_equal(decode_delta(result['initial']), before)
    # FP-07.01 requires one combined delivered change per transaction.
    assert len(result['events']) == len(result['checkpoints']) == 4
    assert [c['end'] for c in result['checkpoints']] == [1, 2, 3, 4]
    state, start = before, 0
    for checkpoint, text, nested, attrs in zip(result['checkpoints'],
            ['aQb', 'aQb', 'aQb', '!aQb'], ['xy', 'xZy', 'xZy', '?xZy'],
            [{}, {}, {'kind': 'live'}, {'kind': 'grouped'}]):
        expected = {'name': None, 'attrs': attrs, 'positions': text_positions(text) + [
            ('node', {'name': 'child', 'attrs': {}, 'positions': text_positions(nested)}, {})]}
        for change in result['events'][start:checkpoint['end']]:
            state = replay_event(state, change)
        start = checkpoint['end']
        assert_semantic_equal(state, expected)
        assert_semantic_equal(decode_delta(checkpoint['state']), expected)


def test_f07_t02():
    result = run_js(r'''
const doc = new Y.Doc(), root = doc.get('root'), child = new Y.Node();
root.insert(0, 'A'); root.insert(1, [child]); child.insert(0, 'x');
const held = root.delta;
root.insert(1, 'B'); child.insert(1, 'y');
const whileHeld = held.toJSON();
root.clearCache();
const fresh = root.delta.toJSON();
emit({whileHeld, fresh, document: root.toDeltaDeep().toJSON()});
''').value
    expected = {'name': None, 'attrs': {}, 'positions': text_positions('AB') + [
        ('node', {'name': None, 'attrs': {}, 'positions': text_positions('xy')}, {})]}
    assert_semantic_equal(decode_delta(result['whileHeld']), expected)
    assert_semantic_equal(decode_delta(result['fresh']), expected)
    assert_semantic_equal(decode_delta(result['document']), expected)


def test_f07_t03():
    result = run_js(r'''
import { bind } from 'lib0/delta/rdt';
import * as delta from 'lib0/delta';
const a = new Y.Doc().get('text'), b = new Y.Doc().get('text');
const binding = bind(a, b), oa = {}, ob = Symbol('editor');
const origins = {a: [], b: []};
a.on('delta', (_d, origin) => origins.a.push(origin === oa));
b.on('delta', (_d, origin) => origins.b.push(origin === ob));
a.applyDelta(delta.create().insert('one').insert([delta.create('leaf').setAttr('rank', 1).insert('xy').done()]).setAttr('settings', {enabled: false}).done(), oa);
const first = {a: a.delta.toJSON(), b: b.delta.toJSON()};
b.doc.transact(() => { b.insert(3, ' two'); b.setAttr('settings', {enabled: true}); b.get(7).insert(1, 'Z'); }, ob);
const second = {a: a.delta.toJSON(), b: b.delta.toJSON()};
emit({first, second, origins});
''').value
    for phase, text, enabled in [('first', 'one', False), ('second', 'one two', True)]:
        expected = {'name': None, 'attrs': {'settings': {'enabled': enabled}},
                    'positions': text_positions(text) + [
                        ('node', {'name': 'leaf', 'attrs': {'rank': 1},
                                  'positions': text_positions('xy' if phase == 'first' else 'xZy')}, {})]}
        for side in ('a', 'b'):
            assert_semantic_equal(decode_delta(result[phase][side]), expected)
    # Each edit reaches each side once, and the source retains caller identity.
    assert result['origins'] == {'a': [True, False], 'b': [False, True]}


def test_f07_t04():
    result = run_js(r'''
const doc = new Y.Doc(), root = doc.get('root'), child = new Y.Node();
root.insert(0, [child]); child.insert(0, 'a');
let oldDelta = 0, destroyed = 0, direct = 0, deep = 0, newDelta = 0;
root.on('delta', () => oldDelta++);
root.on('destroy', () => destroyed++);
root.observe(() => direct++);
root.observeDeep(() => deep++);
root.insert(1, 'L'); child.insert(1, 'b');
const baseline = {oldDelta, direct, deep};
root.destroy();
const atDestroy = root.toDeltaDeep().toJSON();
child.insert(2, 'c'); root.insert(2, '!');
const afterDestroy = {oldDelta, destroyed, direct, deep};
const fresh = root.delta;
const acquired = fresh.toJSON();
root.on('delta', () => newDelta++);
root.insert(3, '?'); child.insert(3, 'd');
const final = fresh.toJSON();
// A second destroy also shows that the old destroy listener was released.
root.destroy();
emit({baseline, atDestroy, afterDestroy, acquired, final,
      oldDelta, destroyed, direct, deep, newDelta});
''').value
    assert result['baseline'] == {'oldDelta': 2, 'direct': 1, 'deep': 2}
    assert result['afterDestroy'] == {'oldDelta': 2, 'destroyed': 1, 'direct': 2, 'deep': 4}
    for key, child_text, tail in [('atDestroy', 'ab', 'L'),
                                  ('acquired', 'abc', 'L!'), ('final', 'abcd', 'L!?')]:
        expected = {'name': None, 'attrs': {}, 'positions': [
            ('node', {'name': None, 'attrs': {}, 'positions': text_positions(child_text)}, {})]
            + text_positions(tail)}
        assert_semantic_equal(decode_delta(result[key]), expected)
    assert result['oldDelta'] == 2 and result['destroyed'] == 1
    assert result['direct'] == 3 and result['deep'] == 6
    assert result['newDelta'] == 2
