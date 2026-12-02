# feature: F09
"""Binary processing is judged by content/history, never canonical bytes."""

import secrets

from _helpers import run_js
from F04_helpers import rich_positions, text_positions
from F05_helpers import TREE_SETUP, _expected_tree, decode_delta, assert_semantic_equal
from F08_helpers import UPDATE_JS, coverage_ids, coverage_progress
from F09_helpers import legacy_cases, assert_obfuscated_tree, generated_legacy_tree


def test_f09_t01():
    for version in (1, 2):
        result = run_js(UPDATE_JS + f'const f = updateFamily({version});\n' + r'''
const merge = f.channel === 'update' ? Y.mergeUpdates : Y.mergeUpdatesV2;
const source = new Y.Doc({gc: false}), stream = captureUpdates(source, f);
source.get().insert(0, 'anchor|erase');
const overlap = f.encode(source);
source.get().insert(12, '|late|gone');
const laterOverlap = f.encode(source);
source.get().delete(18, 4);
source.get().delete(7, 5);
const other = new Y.Doc(); other.get('separate').insert(0, ['independent', 41]);
const disjoint = f.encode(other);
const batches = [stream[3], stream[1], disjoint, stream[2], stream[1]];
const pending = new Y.Doc(); f.apply(pending, merge(batches));
const before = {text: pending.get().toString(), other: pending.get('separate').toArray()};
f.apply(pending, merge([overlap, stream[0], overlap]));
const combined = new Y.Doc();
f.apply(combined, merge([...batches, overlap, stream[0], laterOverlap]));
const individual = new Y.Doc();
for (const bytes of [...batches, overlap, stream[0], laterOverlap]) f.apply(individual, bytes);
// A separate deletion-only merge after a live insertion baseline.
const deleted = new Y.Doc(); f.apply(deleted, merge([stream[0], stream[1]]));
const live = deleted.get().toString();
f.apply(deleted, merge([stream[2], stream[3], stream[2]]));
emit({merged: merge([...batches, overlap, stream[0], laterOverlap]),
  before, live, deletionOnly: deleted.get().toString(),
  final: [pending, combined, individual].map(d => ({text: d.get().toString(),
    other: d.get('separate').toArray()}))});
''').value
        assert result['before'] == {'text': '', 'other': ['independent', 41]}
        assert result['live'] == 'anchor|erase|late|gone'
        assert result['deletionOnly'] == 'anchor||late|'
        assert result['final'] == [{'text': 'anchor||late|', 'other': ['independent', 41]}] * 3
        portable = run_js(UPDATE_JS + r'''
const doc = new Y.Doc(); updateFamily(input.version).apply(doc, input.bytes);
emit({text: doc.get().toString(), other: doc.get('separate').toArray()});
''', input={'version': version, 'bytes': result['merged']}).value
        assert portable == {'text': 'anchor||late|', 'other': ['independent', 41]}



def test_f09_t02():
    for version in (1, 2):
        result = run_js(UPDATE_JS + f'const f = updateFamily({version});\n' + r'''
const merge = f.channel === 'update' ? Y.mergeUpdates : Y.mergeUpdatesV2;
const progress = f.channel === 'update' ? Y.encodeStateVectorFromUpdate : Y.encodeStateVectorFromUpdateV2;
const diff = f.channel === 'update' ? Y.diffUpdate : Y.diffUpdateV2;
const source = new Y.Doc({gc: false}), u = captureUpdates(source, f);
source.get().insert(0, 'abc'); source.get().insert(3, 'DEF'); source.get().insert(6, 'ghi');
source.get().delete(1, 4);
const readProgress = bytes => Array.from(Y.decodeStateVector(progress(bytes)),
  ([client, clock]) => ({client, clock}));
const gapped = merge([u[2], u[0]]), all = merge(u);
const recipient = new Y.Doc(); f.apply(recipient, u[0]);
const sv = Y.encodeStateVector(recipient);
const difference = diff(all, sv), gapDiff = diff(gapped, sv);
f.apply(recipient, difference);
const pending = new Y.Doc(); f.apply(pending, u[0]); f.apply(pending, gapDiff);
const pendingText = pending.get().toString(); f.apply(pending, u[1]);
const deletionDiff = diff(all, Y.encodeStateVector(source));
emit({edits: u.map(bytes => readUpdateCoverage(bytes, f)),
  nonzero: readProgress(u[2]), gap: readProgress(gapped),
  complete: readProgress(all), deletionProgress: readProgress(u[3]),
  coverage: readUpdateCoverage(difference, f), gapCoverage: readUpdateCoverage(gapDiff, f),
  deletionCoverage: readUpdateCoverage(deletionDiff, f),
  text: recipient.get().toString(), pendingText, completedText: pending.get().toString()});
''').value
        first, second, third, deletion = result['edits']
        first_ids, second_ids, third_ids = [coverage_ids(edit['inserts'])
                                            for edit in (first, second, third)]
        deleted_ids = coverage_ids(deletion['deletes'])
        assert first_ids and second_ids and third_ids and deleted_ids
        assert first_ids.isdisjoint(second_ids | third_ids) and second_ids.isdisjoint(third_ids)
        assert deleted_ids <= first_ids | second_ids
        assert result['nonzero'] == result['deletionProgress'] == []
        assert {r['client']: r['clock'] for r in result['gap']} == coverage_progress(first['inserts'])
        assert {r['client']: r['clock'] for r in result['complete']} == coverage_progress(
            first['inserts'] + second['inserts'] + third['inserts'])
        assert coverage_ids(result['coverage']['inserts']) == second_ids | third_ids
        assert coverage_ids(result['coverage']['deletes']) == deleted_ids
        assert coverage_ids(result['gapCoverage']['inserts']) == third_ids
        assert coverage_ids(result['gapCoverage']['deletes']) == set()
        assert coverage_ids(result['deletionCoverage']['inserts']) == set()
        assert coverage_ids(result['deletionCoverage']['deletes']) == deleted_ids
        assert result['text'] == 'aFghi'
        assert result['pendingText'] == 'abc'
        assert result['completedText'] == 'abcDEFghi'


def test_f09_t03():
    for version in (1, 2):
        result = run_js(UPDATE_JS + f'const f = updateFamily({version}), dest = updateFamily({3-version});\n' + TREE_SETUP + r'''
const convert = f.channel === 'update' ? Y.convertUpdateFormatV1ToV2 : Y.convertUpdateFormatV2ToV1;
const prefix = f.encode(doc), nativePrefix = dest.encode(doc), sv = Y.encodeStateVector(doc);
const empty = new Y.Doc(); empty.get('source', 'Panel'); dest.apply(empty, convert(prefix));
const before = empty.get('source', 'Panel').toDeltaDeep().toJSON();
root.delete(0, 1); root.setAttr('count', 9); leaf.insert(6, '!');
const increment = convert(f.encode(doc, sv));
const partial = new Y.Doc(); partial.get('source', 'Panel'); dest.apply(partial, nativePrefix);
for (const d of [empty, partial]) dest.apply(d, increment);
const full = new Y.Doc(); full.get('source', 'Panel'); dest.apply(full, convert(f.encode(doc)));
const portable = {prefix: convert(prefix), increment, full: convert(f.encode(doc))};
// Native later edits must still refer to the converted history correctly.
leaf.delete(0, 2);
const later = dest.encode(doc, Y.encodeStateVector(partial));
dest.apply(partial, later);
emit({portable, before, after: [empty, full].map(d => d.get('source', 'Panel').toDeltaDeep().toJSON()),
  partial: partial.get('source', 'Panel').toDeltaDeep().toJSON()});
''').value
        assert_semantic_equal(decode_delta(result['before']), _expected_tree())
        expected = _expected_tree()
        expected['attrs']['count'] = 9
        expected['positions'].pop(0)
        expected['positions'][1][1]['positions'] += text_positions('!')
        for state in result['after']:
            assert_semantic_equal(decode_delta(state), expected)
        restored = run_js(UPDATE_JS + r'''
const f = updateFamily(input.version);
emit([[input.bytes.prefix, input.bytes.increment], [input.bytes.full]].map(stream => {
  const doc = new Y.Doc(); doc.get('source', 'Panel');
  for (const bytes of stream) f.apply(doc, bytes);
  return doc.get('source', 'Panel').toDeltaDeep().toJSON();
}));
''', input={'version': 3-version, 'bytes': result['portable']}).value
        assert len(restored) == 2
        for state in restored:
            assert_semantic_equal(decode_delta(state), expected)
        expected['positions'][1][1]['positions'] = expected['positions'][1][1]['positions'][2:]
        assert_semantic_equal(decode_delta(result['partial']), expected)


def test_f09_t04():
    for kind, update, expected in legacy_cases():
        marker, key = 'live-' + secrets.token_hex(16), 'key-' + secrets.token_hex(8)
        result = run_js(r'''
const doc = new Y.Doc(); Y.applyUpdate(doc, input.bytes);
const node = doc.get(input.kind);
const read = () => input.kind === 'text' ? node.toDelta().toJSON() :
  input.kind === 'map' ? node.toJSON().attrs :
  node.toJSON().children.map(x => x !== null && typeof x === 'object' && !Array.isArray(x)
    ? (x.attrs || x.children) : x);
const before = read(); let shared = [];
if (input.kind === 'array') {
 const child=node.get(0); shared=[child instanceof Y.Node, child.parent===node];
 child.push([input.marker]);
} else if (input.kind === 'map') {
 const array=node.getAttr('one'), map=node.getAttr('two');
 shared=[array instanceof Y.Node,map instanceof Y.Node,array.parent===node,map.parent===node];
 array.push([input.marker]); map.setAttr(input.key,input.marker);
}
emit({before,after:read(),shared});
''', input={'kind': kind, 'bytes': update, 'marker':marker, 'key':key}).value
        if kind == 'text':
            wanted = {'children': [dict(op, type='insert') for op in expected]}
            assert_semantic_equal(rich_positions(result['before']), rich_positions(wanted))
            assert_semantic_equal(rich_positions(result['after']), rich_positions(wanted))
        else:
            assert_semantic_equal(result['before'], expected)
            from copy import deepcopy
            edited = deepcopy(expected)
            if kind == 'array':
                edited[0].append(marker)
                assert_semantic_equal(result['shared'], [True, True])
            else:
                edited['one']['children'].append(marker)
                edited['two']['attrs'][key] = marker
                assert_semantic_equal(result['shared'], [True] * 4)
            assert_semantic_equal(result['after'], edited)
    # A generated historical input prevents recognizing only the frozen blobs.
    root, key, marker = ('legacy-' + secrets.token_hex(12) for _ in range(3))
    client = 1 + secrets.randbelow(2**30)
    out = run_js(r'''
const doc=new Y.Doc();Y.applyUpdate(doc,input.bytes);
const root=doc.get(input.root), array=root.get(0), map=array.get(2);
const before=root.toDeltaDeep().toJSON();
const shared=[array instanceof Y.Node,map instanceof Y.Node,array.parent===root,map.parent===array];
array.push([input.marker+'!']);map.setAttr(input.key+'!', input.marker+'!');
emit({before,shared,after:root.toDeltaDeep().toJSON()});
''',input={'root':root,'key':key,'marker':marker,
               'bytes':generated_legacy_tree(root,client,marker,key)}).value
    nested_map={'name':None,'attrs':{key:marker},'positions':[]}
    nested_array={'name':None,'attrs':{},'positions':[
        ('embed',marker,{}),('embed',[marker,True],{}),('node',nested_map,{})]}
    wanted={'name':None,'attrs':{},'positions':[('node',nested_array,{})]}
    assert_semantic_equal(decode_delta(out['before']),wanted)
    assert_semantic_equal(out['shared'],[True]*4)
    nested_map['attrs'][key+'!']=marker+'!'
    nested_array['positions'].append(('embed',marker+'!',{}))
    assert_semantic_equal(decode_delta(out['after']),wanted)


def test_f09_t05():
    markers = {name: 'payload-' + secrets.token_hex(20) for name in
               ('text','childText','embedValue','attrKey','attrValue','formatKey',
                'formatValue','objectFormatKey','objectFormatValue','nodeName','childKey','childValue')}
    token = markers['text']
    text = 'prefix ' + token + ' suffix'
    for version in (1, 2):
        result = run_js(UPDATE_JS + f'const f = updateFamily({version});\n' + r'''
const doc = new Y.Doc(), root = doc.get('source', 'Panel');
root.setAttr(input.markers.attrKey, input.markers.attrValue);
root.insert(0, input.text, {[input.markers.formatKey]: input.markers.formatValue,
  [input.markers.objectFormatKey]: {secret: input.markers.objectFormatValue}});
const leaf = new Y.Node(input.markers.nodeName); root.insert(input.text.length, [leaf]);
leaf.setAttr(input.markers.childKey, input.markers.childValue);
leaf.insert(0, input.markers.childText);
root.insert(input.text.length + 1, [{secret: input.markers.embedValue}]);
const obfuscate = f.channel === 'update' ? Y.obfuscateUpdate : Y.obfuscateUpdateV2;
const bytes = f.encode(doc), hidden = obfuscate(bytes);
const target = new Y.Doc(); target.get('source', 'Panel'); f.apply(target, hidden);
const baseline = doc.get('source', 'Panel').toDeltaDeep().toJSON();
const first = target.get('source', 'Panel').toDeltaDeep().toJSON();
const readable = target.get('source', 'Panel').toString();
// Reapplying preserves state. A subsequent original deletion still addresses
// the same history after payload replacement.
f.apply(target, hidden);
const duplicate = target.get('source', 'Panel').toDeltaDeep().toJSON();
const sv = Y.encodeStateVector(doc); root.delete(0, 1);
f.apply(target, f.encode(doc, sv));
emit({binary: hidden, readable, baseline, first, duplicate, after: target.get('source', 'Panel').toDeltaDeep().toJSON()});
''', input={'text': text, 'markers':markers}).value
        baseline = decode_delta(result['baseline'])
        assert_semantic_equal(baseline, {
            'name': 'Panel', 'attrs': {markers['attrKey']: markers['attrValue']},
            'positions': text_positions(text, {markers['formatKey']: markers['formatValue'],
                markers['objectFormatKey']: {'secret': markers['objectFormatValue']}}) + [
                ('node', {'name': markers['nodeName'],
                          'attrs': {markers['childKey']: markers['childValue']},
                          'positions': text_positions(markers['childText'])}, {}),
                ('embed', {'secret': markers['embedValue']}, {})]})
        # A changed prefix is insufficient: the generated readable payload
        # must disappear from both applied content and the portable update.
        assert token not in result['readable']
        for marker in markers.values():
            assert marker not in result['readable'], marker
            for encoding in ('utf-8', 'utf-16-le', 'utf-16-be'):
                assert marker.encode(encoding) not in result['binary'], (marker, encoding)
        hidden = decode_delta(result['first'])
        assert_semantic_equal(decode_delta(result['duplicate']), hidden)


        portable = run_js(UPDATE_JS + r'''
const doc = new Y.Doc(); doc.get('source', 'Panel');
updateFamily(input.version).apply(doc, input.bytes);
emit(doc.get('source', 'Panel').toDeltaDeep().toJSON());
''', input={'version': version, 'bytes': result['binary']}).value
        assert_semantic_equal(decode_delta(portable), hidden)
        assert_obfuscated_tree(baseline, hidden, list(markers.values()))
        after = decode_delta(result['after'])
        expected_after = dict(hidden, positions=hidden['positions'][1:])
        assert_semantic_equal(after, expected_after)
