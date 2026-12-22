# feature: F18
"""Public runtime schemas: kind, name and associated-value constraints."""
from _helpers import run_js
from F05_helpers import assert_semantic_equal
from F10_helpers import SELECTION_JS, association_model, assert_map_rows


def test_f18_t01():
    out = run_js(r'''
import * as s from 'lib0/schema';
const doc = new Y.Doc(), node = doc.get('root', 'section');
node.insert(0, 'live'); node.setAttr('flag', false);
const renderers = [Y.createAttributionsRenderer(Y.createContentMap()),
  Y.createDiffRenderer(doc, Y.cloneDoc(doc)), Y.createSnapshotRenderer(Y.snapshot(doc))];
const ids=Y.createIdSet(); ids.add(31,2,3);
const numbers=Y.createIdMap(), strings=Y.createIdMap();
numbers.add(31,0,2,[Y.createContentAttribute('score',17)]);
strings.add(47,1,3,[Y.createContentAttribute('author','Mira')]);
const schemas = [Y.$doc, Y.$nodeAny, Y.$node({name:'section'}), Y.$renderer,
  Y.$idSet, Y.$idMapAny, Y.$idMap(s.$string), Y.$contentIds, Y.$contentMap];
const own = [doc,node,node,renderers[0],ids,numbers,strings,
  Y.createContentIds(ids),Y.createContentMap(strings)];
const ordinary = [null,undefined,false,true,0,73,'','section',[],[1],{},
  {name:'section'},new Map(),new Set()];
emit({accepted:schemas.map((schema,i)=>schema.check(own[i])),
  kinds:schemas.map(schema=>own.map(value=>schema.check(value))),
  renderers:renderers.map(r=>Y.$renderer.check(r)),
  rejected:schemas.map(schema=>ordinary.map(v=>schema.check(v)))});
''').value
    assert_semantic_equal(out['accepted'], [True] * 9)
    assert_semantic_equal(out['renderers'], [True, True, True])
    accepted_columns = [{0}, {1,2}, {1,2}, {3}, {4}, {5,6}, {6}, {7}, {8}]
    assert_semantic_equal(out['kinds'], [[i in accepted for i in range(9)] for accepted in accepted_columns])
    assert_semantic_equal(out['rejected'], [[False] * 14 for _ in range(9)])


def test_f18_t02():
    out = run_js(r'''
const doc=new Y.Doc(), node=doc.get(), ids=Y.createIdSet(), map=Y.createIdMap();
const cross=[Y.$doc.check(node),Y.$nodeAny.check(doc),
  Y.$idSet.check(map),Y.$idMapAny.check(ids)];
const pairs=[Y.createContentIds(),Y.createContentMap(),
  {inserts:ids,deletes:ids,unrelated:'allowed'},
  {inserts:map,deletes:map,unrelated:'allowed'},
  {inserts:ids,deletes:map},{inserts:map,deletes:ids},
  {inserts:ids},{deletes:ids},{inserts:map},{deletes:map},
  {inserts:null,deletes:ids},{inserts:ids,deletes:null},
  {inserts:null,deletes:map},{inserts:map,deletes:null}];
emit({cross, pairs:pairs.map(p=>[Y.$contentIds.check(p),Y.$contentMap.check(p)])});
''').value
    assert_semantic_equal(out['cross'], [False] * 4)
    assert_semantic_equal(out['pairs'], [[True, False], [False, True],
                            [True, False], [False, True]] + [[False, False]] * 10)


def test_f18_t03():
    out = run_js(r'''
import * as s from 'lib0/schema';
const doc=new Y.Doc();
const nodes=[doc.get('first','section'),doc.get('second','aside'),
  doc.get('third','footer'),doc.get('fragment')];
const restrictions=[{}, {name:'section'}, {name:['section','aside']},
  {name:[]}, {name:s.$string}, {name:s.$any},
  {name:s.$custom(name=>name===null || name==='aside')}];
emit(restrictions.map(conf=>nodes.map(node=>Y.$node(conf).check(node))));
''').value
    assert_semantic_equal(out, [[True, True, True, True],
                   [True, False, False, False],
                   [True, True, False, False],
                   [False, False, False, False],
                   [True, True, True, False],
                   [True, True, True, True],
                   [False, True, False, True]])


def test_f18_t04():
    # Each map has multiple named associations; the mismatch is not the first.
    strings = [[31, 8, 2, [['author', 'Mira'], ['review', 'open']]],
               [31, 1, 3, [['author', 'Sol']]],
               [47, 0, 2, [['review', 'ready']]]]
    mixed = [[31, 8, 2, [['author', 'Mira'], ['review', 17]]],
             [31, 1, 3, [['author', 'Sol']]],
             [47, 0, 2, [['review', 'ready']]]]
    numbers = [[31, 8, 2, [['score', 17], ['weight', 3]]],
               [47, 0, 2, [['score', 9]]]]
    out = run_js(SELECTION_JS + r'''
import * as s from 'lib0/schema';
const direct=buildMap(input.strings), mixed=buildMap(input.mixed), numeric=buildMap(input.numbers);
const fromSet=Y.createIdMapFromIdSet(buildSet([[53,2,3]]),[Y.createContentAttribute('author','Nia')]);
const inserted=Y.createIdMap();
Y.insertIntoIdMap(inserted,buildSet([[31,0,2]]));
Y.insertIntoIdMap(inserted,buildMap([[31,6,2,[['score',29]]]]));
const maps=[direct,mixed,numeric,Y.createIdMap(),
  Y.mergeIdMaps([buildMap(input.strings.slice(0,1)),buildMap(input.strings.slice(1))]),
  Y.diffIdMap(direct,buildSet([[31,1,3]])),
  Y.filterIdMap(direct,()=>true),Y.decodeIdMap(Y.encodeIdMap(mixed)),fromSet,inserted];
const conditions=[s.$string,s.$number,s.$custom(v=>typeof v==='number' && v>10),s.$never];
const observations=maps.map(m=>{
  const before=rangeRows(m,true);
  const checks=conditions.map(c=>Y.$idMap(c).check(m));
  return {before,checks,after:rangeRows(m,true)};
});
const schema=Y.$idMap(s.$string), changing=Y.createIdMap();
const inspect=()=>{const before=rangeRows(changing,true);const valid=schema.check(changing);
 return {before,valid,after:rangeRows(changing,true)};};
const mutable=[inspect()];
Y.insertIntoIdMap(changing,direct); mutable.push(inspect());
changing.add(79,4,2,[Y.createContentAttribute('review',17)]); mutable.push(inspect());
emit({observations,mutable});
''', input={'strings': strings, 'mixed': mixed, 'numbers': numbers}).value
    expected_ops = [strings, mixed, numbers, [], strings, strings[:1] + strings[2:],
                    strings, mixed, [[53, 2, 3, [['author', 'Nia']]]],
                    [[31, 0, 2, []], [31, 6, 2, [['score', 29]]]]]
    verdicts = [[True, False, False, False], [False, False, False, False],
                [False, True, False, False], [True, True, True, True],
                [True, False, False, False], [True, False, False, False],
                [True, False, False, False], [False, False, False, False],
                [True, False, False, False], [False, True, True, False]]
    mutable = out['mutable']
    out = out['observations']
    assert len(mutable) == 3
    for stage, ops, valid in zip(mutable, [[], strings, strings + [[79,4,2,[['review',17]]]]],
                                  [True, True, False]):
        model = association_model(ops)
        assert stage['valid'] is valid
        assert_map_rows(stage['before'], model)
        assert_map_rows(stage['after'], model)
    assert len(out) == len(expected_ops)
    for result, ops, verdict in zip(out, expected_ops, verdicts):
        expected = association_model(ops)
        assert_map_rows(result['before'], expected)
        assert_semantic_equal(result['checks'], verdict)
        assert_map_rows(result['after'], expected)
