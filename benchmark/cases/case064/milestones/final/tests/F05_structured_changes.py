# feature: F05
"""Structured edits, recursive state, detached trees and content exports."""

from _helpers import run_js
from F04_helpers import text_positions
from F05_helpers import (TREE_SETUP, apply_plain_change, assert_semantic_equal, decode_delta,
                         parse_named_markup, _expected_tree)


def test_f05_t01():
    result = run_js(r'''
import * as delta from 'lib0/delta';
const root = new Y.Doc().get();
root.insert(0, 'abcdef', {old: true});
root.applyDelta(delta.create().retain(1).insert('XY', {fresh: true})
  .retain(2, {old: null, mark: 'yes'}).delete(2)
  .insert([{token: 8}], {embed: true}).retain(1, {tail: false}).done());
const first = root.toDeltaDeep().toJSON();
root.applyDelta(delta.create().delete(1).retain(2).insert('!').delete(1).done());
emit({first, second: root.toDeltaDeep().toJSON()});
''').value
    expected = apply_plain_change(text_positions('abcdef', {'old': True}), [
        ('retain', 1), ('insert', text_positions('XY', {'fresh': True})),
        ('retain', 2, {'old': None, 'mark': 'yes'}), ('delete', 2),
        ('insert', [('embed', {'token': 8}, {'embed': True})]),
        ('retain', 1, {'tail': False})])
    assert_semantic_equal(decode_delta(result['first'])['positions'], expected)
    expected = apply_plain_change(expected, [('delete', 1), ('retain', 2),
                                             ('insert', text_positions('!')),
                                             ('delete', 1)])
    assert_semantic_equal(decode_delta(result['second'])['positions'], expected)


def test_f05_t02():
    result = run_js(r'''
import * as delta from 'lib0/delta';
const root = new Y.Doc().get('root', 'Box');
root.insert(0, ['left', new Y.Node('Child'), new Y.Node('Sibling')]);
const child = root.get(1), sibling = root.get(2);
child.insert(0, 'abcd'); sibling.insert(0, 'untouched');
root.setAttr('detail', new Y.Node('Detail'));
root.getAttr('detail').insert(0, 'note');
root.setAttr('remove', 'old'); root.setAttr('keep', 4);
root.applyDelta(delta.create().retain(1)
  .modify(delta.create().retain(1).delete(2).insert('XY').setAttr('edited', true).done(), {role: 'active'})
  .setAttr('added', {flag: false}).deleteAttr('remove')
  .modifyAttr('detail', delta.create().retain(4).insert('!').setAttr('kind', 'meta').done()).done());
emit(root.toDeltaDeep().toJSON());
''').value
    assert_semantic_equal(decode_delta(result), {'name': 'Box', 'attrs': {
        'keep': 4, 'added': {'flag': False}, 'detail': {
            'name': 'Detail', 'attrs': {'kind': 'meta'},
            'positions': text_positions('note!')}}, 'positions': [
        ('embed', 'left', {}),
        ('node', {'name': 'Child', 'attrs': {'edited': True},
                  'positions': text_positions('aXYd')}, {'role': 'active'}),
        ('node', {'name': 'Sibling', 'attrs': {},
                  'positions': text_positions('untouched')}, {})]})


def test_f05_t03():
    result = run_js(TREE_SETUP + r'''
const shallow = root.toDelta().toJSON();
// Shallow state exposes editable child references, not recursively expanded deltas.
const shallowChildren = shallow.children.map(op => ({...op,
  insert: typeof op.insert === 'string' ? op.insert : op.insert.map(v =>
    v instanceof Y.Node ? {sharedNode: true, name: v.name} : v)}));
const shallowLeaf = shallow.children.flatMap(op =>
  Array.isArray(op.insert) ? op.insert : []).find(value => value instanceof Y.Node);
const deep = root.toDeltaDeep();
const rebuilt = doc.get('rebuilt', deep.name);
rebuilt.applyDelta(deep);
const beforeDeep = structuredClone(deep.toJSON());
shallowLeaf.insert(shallowLeaf.length, '!');
const sourceAfterShallowEdit = root.toDeltaDeep().toJSON();
emit({sourceAfterShallowEdit, shallow: {...shallow, children: shallowChildren}, deep: beforeDeep,
      rebuilt: rebuilt.toDeltaDeep().toJSON()});
''').value
    expected = _expected_tree()
    assert_semantic_equal(decode_delta(result['deep']), expected)
    assert_semantic_equal(decode_delta(result['rebuilt']), expected)
    edited = _expected_tree()
    edited['positions'][2][1]['positions'] += text_positions('!')
    assert_semantic_equal(decode_delta(result['sourceAfterShallowEdit']), edited)
    shallow_expected = _expected_tree()
    shallow_expected['positions'][2] = ('embed', {
        'sharedNode': True, 'name': 'Leaf'}, {'role': 'child'})
    assert_semantic_equal(decode_delta(result['shallow']), shallow_expected)


def test_f05_t04():
    result = run_js(r'''
import * as delta from 'lib0/delta';
const prepared = () => delta.create('Prepared').setAttr('data', {count: 2})
  .insert('A', {bold: true})
  .insert([delta.create('Inner').setAttr('flag', false).insert('B', {ink: 'red'}).done()])
  .insert(['last']).done();
const doc = new Y.Doc(); const host = doc.get('host');
const output = [];
for (const method of ['from', 'apply']) {
  for (const attachment of ['child', 'attribute']) {
    const node = method === 'from' ? Y.Node.from(prepared()) : new Y.Node('Prepared');
    if (method === 'apply') node.applyDelta(prepared());
    if (attachment === 'child') host.insert(host.length, [node]);
    else host.setAttr(method, node);
    output.push(node.toDeltaDeep().toJSON());
  }
}
emit(output);
''').value
    expected = {'name': 'Prepared', 'attrs': {'data': {'count': 2}},
                'positions': text_positions('A', {'bold': True}) + [
                    ('node', {'name': 'Inner', 'attrs': {'flag': False},
                              'positions': text_positions('B', {'ink': 'red'})}, {}),
                    ('embed', 'last', {})]}
    assert_semantic_equal(len(result), 4)
    for state in result:
        assert_semantic_equal(decode_delta(state), expected)


def test_f05_t05():
    result = run_js(TREE_SETUP + r'''
const clone = root.clone();
doc.get('copies').setAttr('copy', clone);
const initial = clone.toDeltaDeep().toJSON();
root.setAttr('count', 9); leaf.insert(6, '!'); root.delete(3, 1);
const copyAfterSourceEdit = clone.toDeltaDeep().toJSON();
clone.setAttr('copyOnly', true); clone.get(2).insert(0, '?'); clone.insert(clone.length, '+');
emit({initial, copyAfterSourceEdit, source: root.toDeltaDeep().toJSON(),
      copy: clone.toDeltaDeep().toJSON()});
''').value
    assert_semantic_equal(decode_delta(result['initial']), _expected_tree())
    assert_semantic_equal(decode_delta(result['copyAfterSourceEdit']), _expected_tree())
    source = _expected_tree()
    source['attrs']['count'] = 9
    source['positions'][2][1]['positions'] += text_positions('!')
    del source['positions'][3]
    assert_semantic_equal(decode_delta(result['source']), source)
    copy = _expected_tree()
    copy['attrs']['copyOnly'] = True
    copy['positions'][2][1]['positions'] = (text_positions('?')
                                          + copy['positions'][2][1]['positions'])
    copy['positions'] += text_positions('+')
    assert_semantic_equal(decode_delta(result['copy']), copy)


def test_f05_t06():
    result = run_js(r'''
const root = new Y.Doc().get();
const child = new Y.Node('Item'), detail = new Y.Node('Info');
root.insert(0, 'lead'); root.insert(4, [child]); root.insert(5, 'tail');
child.setAttr('rank', 2); child.insert(0, ['literal', {key: [1, false]}]);
root.setAttr('title', 'Report'); root.setAttr('detail', detail);
detail.setAttr('active', false); detail.insert(0, 'metadata');
emit({tree: root.toJSON(), empty: new Y.Doc().get('empty', 'Empty').toJSON()});
''').value
    # These two nodes contain text runs. Their public tree form does not pin
    # adjacent text chunk boundaries; the child's embedded values stay exact.
    for node in (result['tree'], result['tree']['attrs']['detail']):
        children = []
        for value in node.get('children', []):
            if isinstance(value, str) and children and isinstance(children[-1], str):
                children[-1] += value
            else:
                children.append(value)
        node['children'] = children
    assert_semantic_equal(result, {'tree': {'attrs': {'title': 'Report', 'detail': {
        'name': 'Info', 'attrs': {'active': False}, 'children': ['metadata']}},
        'children': ['lead', {'name': 'Item', 'attrs': {'rank': 2},
                              'children': ['literal', {'key': [1, False]}]}, 'tail']},
        'empty': {'name': 'Empty'}})


def test_f05_t07():
    result = run_js(r'''
const doc = new Y.Doc(); const root = doc.get('markup', 'Panel');
root.setAttr('title', 'two words'); root.setAttr('count', 2);
root.setAttr('config', {ready: false});
const detail = new Y.Node('Info'); root.setAttr('detail', detail);
detail.setAttr('active', true); detail.insert(0, 'metadata');
const child = new Y.Node('Leaf'), empty = new Y.Node('Empty');
root.insert(0, 'before'); root.insert(6, [child, empty]); root.insert(8, 'after');
child.setAttr('label', 'quoted "value"'); child.insert(0, 'inside');
const plain = doc.get('plain'); plain.insert(0, 'plain text');
emit({markup: root.toString(), plain: plain.toString()});
''').value
    assert_semantic_equal(parse_named_markup(result['markup']), [{
        'name': 'Panel', 'attrs': {'title': 'two words', 'count': 2,
                                  'config': {'ready': False},
                                  'detail': {'name': 'Info', 'attrs': {'active': True},
                                             'children': ['metadata']}},
        'children': ['before', {'name': 'Leaf', 'attrs': {'label': 'quoted "value"'},
                                'children': ['inside']},
                     {'name': 'Empty', 'attrs': {}, 'children': []}, 'after']}])
    assert_semantic_equal(parse_named_markup(result['plain']), ['plain text'])


def test_f05_t08():
    result = run_js(r'''
import * as delta from 'lib0/delta';
const doc = new Y.Doc();
const root = doc.get('noop', 'Keep'); root.insert(0, 'live', {b: true});
root.setAttr('v', 3); root.applyDelta(delta.create().done());
const failures = [];
for (const target of ['missingAttr', 'plainAttr', 'missingChild', 'plainChild']) {
  const node = doc.get(target);
  if (target === 'plainAttr') node.setAttr('value', {plain: true});
  if (target === 'plainChild') node.insert(0, [17]);
  const edit = delta.create().insert('nested').done();
  const change = target.endsWith('Attr')
    ? delta.create().modifyAttr('value', edit).done()
    : delta.create().modify(edit).done();
  let threw = false;
  try { node.applyDelta(change); } catch (error) { threw = true; }
  failures.push({target, threw});
}
emit({state: root.toDeltaDeep().toJSON(), failures});
''').value
    assert_semantic_equal(decode_delta(result['state']), {
        'name': 'Keep', 'attrs': {'v': 3}, 'positions': text_positions('live', {'b': True})})
    assert_semantic_equal(result['failures'], [{'target': target, 'threw': True} for target in
                                  ['missingAttr', 'plainAttr', 'missingChild', 'plainChild']])
