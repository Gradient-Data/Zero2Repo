# feature: F13
"""Attributed selections, shared-history differences and captured views."""
from _helpers import run_js
from F08_helpers import UPDATE_JS
from F05_helpers import decode_delta
from F13_helpers import (VERSION_JS, attributed_state, attributed_text,
                         apply_attributed_edit, assert_semantic_equal, _version_view,
                         settle_replaced_attrs)


def test_f13_t01():
    result = run_js(r'''
const doc=new Y.Doc({gc:false}); const n=doc.get();
n.insert(0,'abcd'); const child=new Y.Node('Leaf');
n.insert(4,[child]); child.insert(0,'seed');
let renderer;
doc.on('afterTransaction',tr => {
  renderer=Y.createAttributionsRenderer(Y.createContentMap(
    Y.createIdMapFromIdSet(tr.insertSet,[Y.createContentAttribute('insert','writer')]),
    Y.createIdMapFromIdSet(tr.deleteSet,[Y.createContentAttribute('delete','reviewer')])));
});
doc.transact(()=>{ n.format(0,1,{bold:true,ink:'blue'}); n.delete(1,1); n.insert(1,'X'); n.delete(4,1); });
emit({view:n.toDeltaDeep({renderer}).toJSON(),live:n.toDeltaDeep().toJSON()});
''').value
    leaf={'name':'Leaf','attrs':{},'positions':attributed_text('seed',attribution={'delete':['reviewer']})}
    expected={'name':None,'attrs':{},'positions':
        attributed_text('a',{'bold':True,'ink':'blue'},{'format':{'bold':['writer'],'ink':['writer']}})+
        attributed_text('b',attribution={'delete':['reviewer']})+
        attributed_text('X',attribution={'insert':['writer']})+attributed_text('cd')+
        [('node',leaf,{}, {'delete':['reviewer']})]}
    assert_semantic_equal(attributed_state(result['view']),expected)
    assert_semantic_equal(attributed_state(result['live']),{'name':None,'attrs':{},'positions':
        attributed_text('a',{'bold':True,'ink':'blue'})+attributed_text('Xcd')})


def test_f13_t02():
    result=run_js(UPDATE_JS+r'''
const doc=new Y.Doc({gc:false}), f=updateFamily(1), stream=captureUpdates(doc,f);
const n=doc.get();
// Separate public edits identify the pieces selected by the view.
for (const char of 'abcdef') n.insert(n.length,char);
const selections=stream.map(bytes=>f.coverage(bytes).inserts);
n.delete(2,2);
const normal=Y.mergeIdSets([selections[0],selections[2],selections[5]]);
const map=Y.createContentMap(Y.createIdMapFromIdSet(selections[4],
  [Y.createContentAttribute('insert','outside')]),Y.createIdMap());
emit({view:n.toDeltaDeep({renderer:Y.createAttributionsRenderer(map,{renderedContent:normal})}).toJSON(),
 live:n.toDeltaDeep().toJSON(),
 restored:n.toDeltaDeep({renderer:Y.createAttributionsRenderer(Y.createContentMap(),
   {renderedContent:Y.mergeIdSets(selections)})}).toJSON()});
''').value
    assert_semantic_equal(attributed_state(result['view']),{'name':None,'attrs':{},'positions':
        attributed_text('ac')+attributed_text('e',attribution={'insert':['outside']})+attributed_text('f')})
    assert decode_delta(result['live'])['positions'] == [('text',ord(c),{}) for c in 'abef']
    assert_semantic_equal(attributed_state(result['restored']),{'name':None,'attrs':{},'positions':attributed_text('abcdef')})


def test_f13_t03():
    result=run_js(VERSION_JS+r'''
const {base,later,n}=make_versions();
emit(n.toDeltaDeep({renderer:Y.createDiffRenderer(base,later)}).toJSON());
''').value
    assert_semantic_equal(settle_replaced_attrs(attributed_state(result),('color',)),_version_view())


def test_f13_t04():
    result=run_js(r'''
const base=new Y.Doc({gc:false}); base.get().insert(0,'abcd');
const later=Y.cloneDoc(base); const n=later.get(); const attrs=Y.createContentMap();
later.on('afterTransaction',tr=>{
  Y.insertIntoIdMap(attrs.inserts,Y.createIdMapFromIdSet(tr.insertSet,
    ['alpha','beta'].map(v=>Y.createContentAttribute('insert',v))));
  Y.insertIntoIdMap(attrs.deletes,Y.createIdMapFromIdSet(tr.deleteSet,
    ['alpha','beta'].map(v=>Y.createContentAttribute('delete',v))));
});
later.transact(()=>{ n.format(0,1,{italic:true}); n.delete(1,1); n.insert(1,'Z'); });
emit([undefined,attrs].map(attributions=>n.toDelta({renderer:attributions === undefined ?
  Y.createDiffRenderer(base,later):Y.createDiffRenderer(base,later,{attributions})}).toJSON()));
''').value
    for raw,values in zip(result,[[],['alpha','beta']]):
        assert_semantic_equal(attributed_state(raw),{'name':None,'attrs':{},'positions':
            attributed_text('a',{'italic':True},{'format':{'italic':values}})+
            attributed_text('b',attribution={'delete':values})+
            attributed_text('Z',attribution={'insert':values})+attributed_text('cd')})
    assert len(result)==2


def test_f13_t05():
    result=run_js(VERSION_JS+r'''
const {base,later}=make_versions();
const read=d=>Object.fromEntries(['tree','untouched'].map(k=>[k,d.get(k).toDeltaDeep().toJSON()]));
emit({before:read(base),after:read(later),plain:Y.diffDocsToDelta(base,later,{renderer:null}).toJSON(),
  attributed:Y.diffDocsToDelta(base,later,{renderer:Y.createDiffRenderer(base,later)}).toJSON()});
''').value
    before={'name':None,'attrs':{k:(attributed_state(v),{}) for k,v in result['before'].items()},'positions':[]}
    after={'name':None,'attrs':{k:(attributed_state(v),{}) for k,v in result['after'].items()},'positions':[]}
    # Independently checked endpoints make a product-generated round trip insufficient.
    leaf={'name':'Leaf','attrs':{},'positions':attributed_text('Seed')}
    expected_after={'name':None,'attrs':{'color':('blue',{}),'stable':(7,{})},'positions':
        attributed_text('a',{'bold':True})+attributed_text('Xcd')+[('node',leaf,{}, {})]}
    assert_semantic_equal(after['attrs']['tree'][0],expected_after)
    for key in ['plain','attributed']:
        assert set(result[key].get('attrs',{})) == {'tree'}
    assert_semantic_equal(apply_attributed_edit(before,result['plain']),after)
    rendered=apply_attributed_edit(before,result['attributed'])
    assert_semantic_equal(settle_replaced_attrs(rendered['attrs']['tree'][0],('color',)),_version_view())
    assert_semantic_equal(rendered['attrs']['untouched'],before['attrs']['untouched'])


def test_f13_t06():
    result=run_js(r'''
const doc=new Y.Doc({gc:false}); const n=doc.get(); n.insert(0,'abcd');
const first=Y.snapshot(doc); n.delete(1,1); n.insert(1,'X');
const second=Y.snapshot(doc); n.delete(0,1); n.insert(n.length,'FUTURE');
const fresh=new Y.Doc(); fresh.get().insert(0,'OTHER'); Y.applyUpdate(doc,Y.encodeStateAsUpdate(fresh));
emit({first:n.toDelta({renderer:Y.createSnapshotRenderer(first)}).toJSON(),
 second:n.toDelta({renderer:Y.createSnapshotRenderer(second)}).toJSON(),
 interval:n.toDelta({renderer:Y.createSnapshotRenderer(first,second)}).toJSON()});
''').value
    for key,text in [('first','abcd'),('second','aXcd')]:
        assert_semantic_equal(attributed_state(result[key]),{'name':None,'attrs':{},'positions':attributed_text(text)})
    assert_semantic_equal(attributed_state(result['interval']),{'name':None,'attrs':{},'positions':
        attributed_text('a')+attributed_text('b',attribution={'delete':[]})+
        attributed_text('X',attribution={'insert':[]})+attributed_text('cd')})
