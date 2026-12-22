# feature: F10
"""Content identity selection, attribution, codecs and restricted updates."""
from _helpers import run_js, UNDEFINED
from F05_helpers import assert_semantic_equal
from F10_helpers import (SELECTION_JS, coverage_ids, identity_model, association_model,
                         assert_map_rows, assert_inspection)

A = [[7, 1, 4], [7, 4, 3], [7, 10, 2], [9, 0, 2]]
B = [[7, 3, 2], [7, 8, 3], [11, 1, 2]]
MA = [[7, 1, 5, [['author', 'Ada']]], [7, 3, 4, [['review', True], ['review', 1]]],
      [9, 0, 2, [['author', 'Lin']]]]
MB = [[7, 4, 5, [['author', 'Bea']]], [9, 1, 2, [['review', False], ['review', 0]]]]


def test_f10_t01():
    for v in (1, 2):
        out = run_js(SELECTION_JS + r'''
const f=updateFamily(input), doc=new Y.Doc({gc:false}), updates=captureUpdates(doc,f);
for (const x of ['oak','elm','ash']) doc.get().insert(doc.get().length,[x]);
const inserted=updates.map(b=>readUpdateCoverage(b,f));
doc.get().delete(1,1);
const all=Y.createContentIdsFromDoc(doc,true), live=Y.createContentIdsFromDoc(doc,false);
const project=c=>({inserts:rangeRows(c.inserts),deletes:rangeRows(c.deletes)});
const members=c=>inserted.map(item=>item.inserts.map(r=> {
  if (typeof r.client!=='number' || typeof r.clock!=='number' || !Number.isInteger(r.len) || r.len<=0)
    throw new Error('Invalid public identity range');
  const offsets = r.len<=256 ? Array.from({length:r.len},(_,i)=>i) :
    [...new Set([0,Math.floor(r.len/2),r.len-1])];
  return {samples:offsets.map(i=>[c.inserts.has(r.client,r.clock+i),c.deletes.has(r.client,r.clock+i)]),
    inserts:inspectRanges(c.inserts,r.client,r.clock,r.len),
    deletes:inspectRanges(c.deletes,r.client,r.clock,r.len)};
}));
emit({inserted,all:project(all),live:project(live),am:members(all),lm:members(live),
  deletion:readUpdateCoverage(updates[3],f),full:readUpdateCoverage(f.encode(doc),f)});
''', input=v).value
        parts = [coverage_ids(x['inserts']) for x in out['inserted']]
        assert all(parts) and all(not x['deletes'] for x in out['inserted'])
        assert all(not (parts[i] & parts[j]) for i in range(3) for j in range(i))
        history = parts[0] | parts[1] | parts[2]
        for label in ('all', 'full'):
            assert coverage_ids(out[label]['inserts']) == history
            assert coverage_ids(out[label]['deletes']) == parts[1]
        assert coverage_ids(out['live']['inserts']) == history-parts[1]
        assert coverage_ids(out['live']['deletes']) == parts[1]
        assert coverage_ids(out['deletion']['inserts']) == set()
        assert coverage_ids(out['deletion']['deletes']) == parts[1]
        for i in range(3):
            ranges = out['inserted'][i]['inserts']
            for carrier, include in (('am',True),('lm',i != 1)):
                assert len(out[carrier][i]) == len(ranges)
                for r, obs in zip(ranges, out[carrier][i]):
                    assert_semantic_equal(obs['samples'], [[include, i == 1]] * len(obs['samples']))
                    assert obs['samples']
                    assert_inspection(obs['inserts'],r['client'],r['clock'],r['len'],parts[i] if include else set())
                    assert_inspection(obs['deletes'],r['client'],r['clock'],r['len'],parts[i] if i == 1 else set())



    out = run_js(SELECTION_JS + r'''
const a=buildSet(input.a), b=buildSet(input.b);
const ma=buildMap(input.ma), mb=buildMap(input.mb);
const plain=[Y.createContentIds(),Y.createContentIds(a),
  Y.createContentIds(undefined,b),Y.createContentIds(a,b)];
const metadata=[Y.createContentMap(),Y.createContentMap(ma),
  Y.createContentMap(undefined,mb),Y.createContentMap(ma,mb)];
const project=(pair,meta)=>({inserts:rangeRows(pair.inserts,meta),
  deletes:rangeRows(pair.deletes,meta)});
emit({plain:plain.map(pair=>project(pair,false)),
  metadata:metadata.map(pair=>project(pair,true))});
''', input={'a': A, 'b': B, 'ma': MA, 'mb': MB}).value
    assert len(out['plain']) == len(out['metadata']) == 4
    for pair, (inserts, deletes) in zip(out['plain'], [([], []), (A, []), ([], B), (A, B)]):
        assert coverage_ids(pair['inserts']) == identity_model(inserts)
        assert coverage_ids(pair['deletes']) == identity_model(deletes)
    for pair, (inserts, deletes) in zip(out['metadata'],
                                       [([], []), (MA, []), ([], MB), (MA, MB)]):
        assert_map_rows(pair['inserts'], association_model(inserts))
        assert_map_rows(pair['deletes'], association_model(deletes))

def test_f10_t02():
    out = run_js(SELECTION_JS + r'''
const a=buildSet(input.a), b=buildSet(input.b);
const sets=[a,b,Y.mergeIdSets([a,b]),Y.intersectSets(a,b),Y.diffIdSet(a,b)];
a.delete(7,3,2); a.add(7,20,0); a.delete(9,0,0);
sets.push(a);
emit(sets.map(s=>({rows:rangeRows(s),has:input.points.map(([c,k])=>s.has(c,k)),
  queries:input.queries.map(([c,k,n])=>[s.intersects(c,k,n),s.covers(c,k,n)])})));
''', input={'a': A, 'b': B, 'points': [[c,k] for c in (7,9,11,13) for k in range(22)],
            'queries': [[c,k,n] for c in (7,9,11,13) for k in (0,1,3,6,8,10,12) for n in (1,3,8)]}).value
    a,b=identity_model(A),identity_model(B)
    # The first entry refers to a after its explicit mutation.
    mutated=a-{(7,3),(7,4)}
    points=[(c,k) for c in (7,9,11,13) for k in range(22)]
    queries=[(c,k,n) for c in (7,9,11,13) for k in (0,1,3,6,8,10,12) for n in (1,3,8)]
    for obs, expected in zip(out, [mutated,b,a|b,a&b,a-b,mutated]):
        assert coverage_ids(obs['rows']) == expected
        assert obs['has'] == [p in expected for p in points]
        assert obs['queries'] == [[bool(identity_model([[c,k,n]]) & expected),
                                   identity_model([[c,k,n]]) <= expected] for c,k,n in queries]


def test_f10_t03():
    out=run_js(SELECTION_JS+r'''
const a=buildMap(input.a),b=buildMap(input.b);
const maps=[a,b,Y.mergeIdMaps([a,b]),Y.intersectMaps(a,b),Y.diffIdMap(a,b)];
emit(maps.map(m=>({rows:rangeRows(m,true),plain:rangeRows(Y.createIdSetFromIdMap(m))})));
''',input={'a':MA,'b':MB}).value
    a,b=association_model(MA),association_model(MB)
    union={k:a.get(k,[])+b.get(k,[]) for k in a.keys()|b.keys()}
    inter={k:a[k]+b[k] for k in a.keys()&b.keys()}
    diff={k:v for k,v in a.items() if k not in b}
    for obs,expected in zip(out,[a,b,union,inter,diff]):
        assert_map_rows(obs['rows'],expected)
        assert coverage_ids(obs['plain']) == set(expected)


def test_f10_t04():
    ops = MA + [[7, 9, 3, [['author', 'Ada'], ['review', 1]]]]
    out=run_js(SELECTION_JS+r'''
const m=buildMap(input);
const predicate=attrs=>attrs.some(a=>a.name==='author' && a.val==='Ada') &&
  attrs.some(a=>a.name==='review' && a.val===true);
emit({source:rangeRows(m,true),filtered:rangeRows(Y.filterIdMap(m,predicate),true)});
''',input=ops).value
    model=association_model(ops)
    assert_map_rows(out['source'],model)
    expected={k:v for k,v in model.items() if ['author','Ada'] in v and
              any(name == 'review' and value is True for name, value in v)}
    assert expected
    assert_map_rows(out['filtered'],expected)


def test_f10_t05():
    values=['cobalt', 27, -3.25, True, False, None, UNDEFINED, bytes([0,19,255]),
            ['nested', None, UNDEFINED, {'flag':False,'payload':bytes([2,0])}],
            {'items':[4,True,{'leaf':UNDEFINED}], 'blob':bytes([7,8])}]
    ops=[[7,1,4,[[f'v{i}',value] for i,value in enumerate(values)]],
         [7,3,4,[['extra',{'ok':[None,5]}]]], [9,2,2,[['v0','other']]]]
    producer=run_js(SELECTION_JS+r'''
const s=buildSet(input.a), t=buildSet(input.b), m=buildMap(input.ops);
const d=buildMap([[11,1,2,[['deleted',false]]]]);
emit({set:Y.encodeIdSet(s),map:Y.encodeIdMap(m),
  ids:Y.encodeContentIds(Y.createContentIds(s,t)),
  content:Y.encodeContentMap(Y.createContentMap(m,d))});
''',input={'a':A,'b':B,'ops':ops}).value
    assert all(isinstance(x,bytes) for x in producer.values())
    out=run_js(SELECTION_JS+r'''
const ids=Y.decodeContentIds(input.ids), content=Y.decodeContentMap(input.content);
emit({set:rangeRows(Y.decodeIdSet(input.set)),map:rangeRows(Y.decodeIdMap(input.map),true),
 ids:{inserts:rangeRows(ids.inserts),deletes:rangeRows(ids.deletes)},
 content:{inserts:rangeRows(content.inserts,true),deletes:rangeRows(content.deletes,true)}});
''',input=producer).value
    assert coverage_ids(out['set']) == identity_model(A)
    assert coverage_ids(out['ids']['inserts']) == identity_model(A)
    assert coverage_ids(out['ids']['deletes']) == identity_model(B)
    for rows in (out['map'],out['content']['inserts']):
        assert_map_rows(rows,association_model(ops))
    assert_map_rows(out['content']['deletes'],association_model([[11,1,2,[['deleted',False]]]]))


def test_f10_t06():
    for v in (1,2):
        out=run_js(SELECTION_JS+r'''
const f=updateFamily(input), restrict=input===1?Y.intersectUpdateWithContentIds:Y.intersectUpdateWithContentIdsV2;
const seed=new Y.Doc({gc:false});
seed.get().setAttr('removeA','oldA'); seed.get().setAttr('removeB','oldB');
const initial=f.encode(seed), src=new Y.Doc({gc:false}); f.apply(src,initial);
const updates=captureUpdates(src,f), chosen=[];
for(let i=0;i<8;i++) {
  src.get().setAttr(`key${i}`,`value${i}`);
  if([1,2,6].includes(i)) chosen.push(selectPublicHistory(updates.at(-1),f));
}
src.get().deleteAttr('removeA'); const del=selectPublicHistory(updates.at(-1),f,'deletes');
src.get().deleteAttr('removeB');
const selection=Y.createContentIds(Y.mergeIdSets(chosen),del);
const chunk=restrict(f.encode(src),selection), dst=new Y.Doc(); f.apply(dst,initial); f.apply(dst,chunk);
const full=new Y.Doc(); f.apply(full,f.encode(src));
// A selected text insertion still depends on the earlier insertion it follows.
const chain=new Y.Doc(), chainUpdates=captureUpdates(chain,f);
chain.get('chain').insert(0,'anchor'); const prerequisite=chainUpdates.at(-1);
chain.get('chain').insert(6,'tail'); const dependent=chainUpdates.at(-1);
const dependentOnly=restrict(dependent,f.coverage(dependent));
const waiting=new Y.Doc(); f.apply(waiting,dependentOnly);
const before=waiting.get('chain').toString(); f.apply(waiting,prerequisite);
emit({portable:{initial,chunk,dependentOnly,prerequisite},attrs:dst.get().getAttrs(),full:full.get().getAttrs(),
 coverage:readUpdateCoverage(chunk,f),selection:{inserts:rangeRows(selection.inserts),deletes:rangeRows(del)},
 before,after:waiting.get('chain').toString()});
''',input=v).value
        assert out['attrs'] == {'removeB':'oldB', **{f'key{i}':f'value{i}' for i in (1,2,6)}}
        assert out['full'] == {f'key{i}':f'value{i}' for i in range(8)}
        for direction in ('inserts','deletes'):
            assert coverage_ids(out['coverage'][direction]) == coverage_ids(out['selection'][direction])
        assert out['before'] == ''
        assert out['after'] == 'anchortail'
        portable=run_js(SELECTION_JS+r'''
const f=updateFamily(input.version), d=new Y.Doc(), waiting=new Y.Doc();
f.apply(d,input.bytes.initial); f.apply(d,input.bytes.chunk);
f.apply(waiting,input.bytes.dependentOnly); const before=waiting.get('chain').toString();
f.apply(waiting,input.bytes.prerequisite);
emit({attrs:d.get().getAttrs(),before,after:waiting.get('chain').toString()});
''',input={'version':v,'bytes':out['portable']}).value
        assert portable == {'attrs':{'removeB':'oldB', **{f'key{i}':f'value{i}' for i in (1,2,6)}},
                            'before':'','after':'anchortail'}



def test_f10_t07():
    queries=[[c,k,n] for c in (7,9,13) for k,n in ((0,14),(2,4),(6,5),(12,3))]
    out=run_js(SELECTION_JS+r'''
const s=buildSet(input.ops), empty=Y.createIdSet();
emit({rows:rangeRows(s),inspections:input.queries.map(q=>inspectRanges(s,...q)),
 empty:inspectRanges(empty,7,0,14)});
''',input={'ops':A,'queries':queries}).value
    model=identity_model(A)
    assert coverage_ids(out['rows']) == model
    for q,obs in zip(queries,out['inspections']):
        assert_inspection(obs,*q,model)
    assert_inspection(out['empty'],7,0,14,set())


def test_f10_t08():
    queries=[[c,k,n] for c in (7,9,13) for k,n in ((0,12),(2,4),(5,5),(10,3))]
    out=run_js(SELECTION_JS+r'''
const m=buildMap(input.ops),empty=Y.createIdMap();
emit({rows:rangeRows(m,true),inspections:input.queries.map(q=>inspectRanges(m,...q,true)),
 empty:inspectRanges(empty,7,0,12,true)});
''',input={'ops':MA,'queries':queries}).value
    model=association_model(MA)
    assert_map_rows(out['rows'],model)
    for q,obs in zip(queries,out['inspections']):
        assert_inspection(obs,*q,model,metadata=True)
    assert_inspection(out['empty'],7,0,12,{},metadata=True)
