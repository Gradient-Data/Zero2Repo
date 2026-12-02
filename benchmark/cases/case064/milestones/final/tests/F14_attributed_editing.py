# feature: F14
"""Editing, observing and resolving positions in selected attributed views."""
from copy import deepcopy
from _helpers import run_js
from F11_helpers import POSITION_JS
from F13_helpers import attributed_state, attributed_text, apply_attributed_edit
from F05_helpers import assert_semantic_equal
from F14_helpers import VIEW_JS, assert_correction, assert_view_stream


def test_f14_t01():
    r=run_js(VIEW_JS+POSITION_JS+r'''
const doc=new Y.Doc({gc:false}), n=doc.get(); n.insert(0,'abcdef');
const base=Y.cloneDoc(doc); n.delete(1,2);
const renderer=Y.createDiffRenderer(base,doc);
const anchor=Y.createRelativePositionFromDeltaPosition(n,dpos.create([4],0),{renderer});
const positions=[deepAt(Y.createDeltaPositionFromRelativePosition(n,anchor,{renderer})),
 deepAt(Y.createDeltaPositionFromRelativePosition(n,anchor,{renderer:null}))];
const before=n.toDeltaDeep({renderer}).toJSON(); let event;
n.observe(e=>{event=e.getDelta({renderer,deep:true}).toJSON()});
n.applyDelta(delta.create().retain(4).insert('!').done(),null,{renderer});
const root=doc.get('nested'), mid=new Y.Node('Mid'), leaf=new Y.Node('Leaf');
root.insert(0,[mid]); mid.insert(0,[leaf]); leaf.insert(0,'seed');
const b=Y.cloneDoc(doc); root.delete(0,1); const rr=Y.createDiffRenderer(b,doc);
const a=Y.createRelativePositionFromDeltaPosition(root,dpos.create([0,0,2],0),{renderer:rr});
const abs=Y.createRelativePositionFromTypeIndex(leaf,2,0,rr);
emit({positions,before,event,after:n.toDeltaDeep({renderer}).toJSON(),live:n.toString(),
 nested:deepAt(Y.createDeltaPositionFromRelativePosition(root,a,{renderer:rr})),
 absolute:Y.createAbsolutePositionFromRelativePosition(abs,doc,true,rr)?.index});
''').value
    before={'name':None,'attrs':{},'positions':attributed_text('a')+attributed_text('bc',attribution={'delete':[]})+attributed_text('def')}
    after=deepcopy(before); after['positions'][4:4]=attributed_text('!',attribution={'insert':[]})
    assert_semantic_equal(attributed_state(r['before']),before)
    assert_semantic_equal(attributed_state(r['after']),after)
    assert_semantic_equal(apply_attributed_edit(before,r['event']),after)
    assert [p['path'] for p in r['positions']]==[[4],[2]]
    assert r['live']=='ad!ef'
    assert r['nested']['path']==[0,0,2] and r['absolute']==2


def test_f14_t02():
    r=run_js(VIEW_JS+POSITION_JS+r'''
const rows=[];
for (const mode of ['default','alternate','ordinary']) {
 const doc=new Y.Doc({gc:false}), n=doc.get(); n.insert(0,'abcdef');
 const base=Y.cloneDoc(doc); n.delete(1,2);
 const renderer=Y.createDiffRenderer(base,doc), alternate=Y.createSnapshotRenderer(Y.snapshot(doc));
 n.useRenderer(renderer);
 const opts=mode==='default'?{}:{renderer:mode==='alternate'?alternate:null};
 const before=n.toDeltaDeep(opts).toJSON(); const shallow=n.toDelta(opts).toJSON();
 const anchor=Y.createRelativePositionFromDeltaPosition(n,dpos.create([2],0),{renderer:null});
 const position=deepAt(Y.createDeltaPositionFromRelativePosition(n,anchor,opts));
 const selectedAnchor=Y.createRelativePositionFromDeltaPosition(n,dpos.create([mode==='default'?4:2]),opts);
 const selectedLive=deepAt(Y.createDeltaPositionFromRelativePosition(n,selectedAnchor,{renderer:null}));
 let event; n.observe(e=>{event=e.getDelta({...opts,deep:true}).toJSON()});
 n.applyDelta(delta.create().retain(4).insert('!').done(),null,opts);
 rows.push({before,shallow,position,event,after:n.toDeltaDeep(opts).toJSON(),live:n.toDeltaDeep({renderer:null}).toJSON(),
 selectedLive});
}
emit(rows);
''').value
    for row,view in zip(r,[True,False,False]):
        initial={'name':None,'attrs':{},'positions':attributed_text('a')+attributed_text('bc',attribution={'delete':[]})+attributed_text('def')} if view else {'name':None,'attrs':{},'positions':attributed_text('adef')}
        assert_semantic_equal(attributed_state(row['before']),initial)
        assert_semantic_equal(attributed_state(row['shallow']),initial)
        assert row['position']['path']==[4 if view else 2]
        if view:
            after=deepcopy(initial); after['positions'][4:4]=attributed_text('!',attribution={'insert':[]})
        elif row is r[1]:
            # A snapshot view remains at its selected version after subsequent edits.
            after=initial
        else:
            after={'name':None,'attrs':{},'positions':attributed_text('adef!')}
        assert_semantic_equal(attributed_state(row['after']),after)
        assert_semantic_equal(apply_attributed_edit(initial,row['event']),after)
        assert row['selectedLive']['path']==[2]
        assert_semantic_equal(attributed_state(row['live']),{'name':None,'attrs':{},'positions':attributed_text('ad!ef' if view else 'adef!')})


def test_f14_t03():
    r=run_js(VIEW_JS+r'''
const doc=new Y.Doc({gc:false}), n=doc.get(); n.insert(0,'abcd');
const base=Y.cloneDoc(doc); n.delete(1,2);
const rec=recordView(n); let direct=0; n.observe(()=>direct++);
n.useRenderer(Y.createDiffRenderer(base,doc)); rec.checkpoint();
n.useRenderer(null); rec.checkpoint();
emit({initial:rec.initial,events:rec.events,checkpoints:rec.checkpoints,direct,live:n.toString()});
''').value
    live={'name':None,'attrs':{},'positions':attributed_text('ad')}
    shown={'name':None,'attrs':{},'positions':attributed_text('a')+attributed_text('bc',attribution={'delete':[]})+attributed_text('d')}
    assert_view_stream(r,live,[shown,live])
    assert r['direct']==0 and r['live']=='ad'


def test_f14_t04():
    r=run_js(VIEW_JS+r'''
const {root,renderer}=reviewPair(n=>n.applyDelta(delta.create().insert([
 delta.create('Leaf').insert('abcd',{bold:true,ink:'blue'})],{align:'left'}).done()));
const held=root.get(0); root.applyDelta(delta.create().delete(1).done());
const rows=[];
const edits=[delta.create().retain(1).insert('XY').done(),delta.create().retain(1).delete(2).done(),
 delta.create().retain(1).retain(2,{bold:false,ink:null}).done()];
for (const direct of [true,false]) for(const d of edits) {
 const target=direct?held:root, opts=direct?{renderer}:{};
 const edit=direct?d:delta.create().modify(d).done();
 const before=target.toDeltaDeep(opts).toJSON(), fix=target.applyDelta(edit,null,opts);
 rows.push({direct,before,edit:edit.toJSON(),fix:fix?.toJSON()??null,after:target.toDeltaDeep(opts).toJSON()});
}
const edit=delta.create().modify(delta.create(),{align:'right'}).done();
const before=root.toDeltaDeep().toJSON(), fix=root.applyDelta(edit);
rows.push({direct:false,before,edit:edit.toJSON(),fix:fix?.toJSON()??null,after:root.toDeltaDeep().toJSON()});
emit(rows);
''').value
    assert len(r)==7
    # Whole-subtree deletion can retain its former styles or display their
    # removal. The correction must restore the exact prior displayed state.
    leaf=attributed_state(r[0]['before'])
    assert leaf['name']=='Leaf' and leaf['attrs']=={}
    assert len(leaf['positions'])==4
    original_formats={'bold':True,'ink':'blue'}
    for position, character in zip(leaf['positions'], 'abcd'):
        kind,value,formats,attribution=position
        assert (kind,value)==('text',ord(character))
        assert set(formats)<=set(original_formats)
        for key,value in formats.items():
            assert_semantic_equal(value,original_formats[key])
        assert attribution.get('delete')==[]
        assert set(attribution)<= {'delete','format'}
        changes=attribution.get('format',{})
        assert set(changes)<= {'bold','ink'}
        assert all(values==[] for values in changes.values())
    root={'name':None,'attrs':{},'positions':[('node',leaf,{'align':'left'},{'delete':[]})]}
    for row in r:
        assert_correction(row,leaf if row['direct'] else root)


def test_f14_t05():
    r=run_js(VIEW_JS+r'''
const rows=[];
for(const attr of [true,false]) {
 const {root,renderer}=reviewPair(n=>{
  const leaf=new Y.Node('Leaf'); leaf.insert(0,'seed');
  if(attr) n.setAttr('title',leaf);
  else { const mid=new Y.Node('Mid'); mid.insert(0,[leaf]); n.insert(0,[mid]); }
 });
 if(attr) root.applyDelta(delta.create().deleteAttr('title').done());
 else root.get(0).applyDelta(delta.create().delete(1).done(),null,{renderer});
 const inner=delta.create().retain(1).delete(2).insert('X').done();
 const edit=attr?delta.create().modifyAttr('title',inner).done():delta.create().modify(delta.create().modify(inner)).done();
 const before=root.toDeltaDeep().toJSON(), fix=root.applyDelta(edit);
 rows.push({before,edit:edit.toJSON(),fix:fix?.toJSON()??null,after:root.toDeltaDeep().toJSON()});
}
emit(rows);
''').value
    leaf={'name':'Leaf','attrs':{},'positions':attributed_text('seed',attribution={'delete':[]})}
    expected=[{'name':None,'attrs':{'title':(leaf,{'delete':[]})},'positions':[]},
              {'name':None,'attrs':{},'positions':[('node',{'name':'Mid','attrs':{},'positions':[('node',leaf,{}, {'delete':[]})]}, {},{})]}]
    assert len(r)==2
    for row,before in zip(r,expected): assert_correction(row,before)


def test_f14_t06():
    r=run_js(VIEW_JS+r'''
const {root}=reviewPair(n=>n.applyDelta(delta.create().insert([
 delta.create('Leaf',{},'aa'),delta.create('Leaf',{},'seed'),delta.create('Leaf',{},'cc')]).done()));
root.applyDelta(delta.create().retain(1).delete(1).done());
const before=root.toDeltaDeep().toJSON();
const edit=delta.create().insert([delta.create('Leaf',{},'new')]).retain(1)
 .modify(delta.create().retain(1).insert('BAD')).modify(delta.create().retain(1).insert('OK')).done();
const fix=root.applyDelta(edit);
emit({before,edit:edit.toJSON(),fix:fix?.toJSON()??null,after:root.toDeltaDeep().toJSON()});
''').value
    def leaf(text,attr=None): return {'name':'Leaf','attrs':{},'positions':attributed_text(text,attribution=attr)}
    before={'name':None,'attrs':{},'positions':[('node',leaf('aa'),{},{}),('node',leaf('seed',{'delete':[]}),{},{'delete':[]}),('node',leaf('cc'),{},{})]}
    after=deepcopy(before)
    after['positions'].insert(0,('node',leaf('new',{'insert':[]}),{},{'insert':[]}))
    after['positions'][3][1]['positions'][1:1]=attributed_text('OK',attribution={'insert':[]})
    caller_after=deepcopy(before)
    caller_after['positions'].insert(0,('node',leaf('new'),{},{}))
    caller_after['positions'][3][1]['positions'][1:1]=attributed_text('OK')
    assert_correction(r,before,after,expected_corrected=caller_after)


def test_f14_t07():
    r=run_js(VIEW_JS+r'''
const {base,root,renderer}=reviewPair(n=>n.applyDelta(delta.create().insert([delta.create('Leaf',{},'seed')]).done()));
const held=root.get(0); const rec=recordView(root); let fired=0;
root.on('delta',()=>fired++);
base.get('r').get(0).insert(0,'A');
root.applyDelta(delta.create().delete(1).done());
const baseline=fired, before=root.toDeltaDeep().toJSON();
const edit=delta.create().retain(1).insert('NO').done();
const invisible=held.applyDelta(edit);
const fix=held.applyDelta(edit,null,{renderer});
emit({baseline,fired,invisible,before,after:root.toDeltaDeep().toJSON(),
 displayed:{before:held.toDeltaDeep({renderer}).toJSON(),edit:edit.toJSON(),fix:fix?.toJSON()??null,after:held.toDeltaDeep({renderer}).toJSON()}});
''').value
    assert r['baseline']>0 and r['fired']==r['baseline']
    assert r['invisible'] is None
    expected={'name':'Leaf','attrs':{},'positions':attributed_text('Aseed',attribution={'delete':[]})}
    root={'name':None,'attrs':{},'positions':[('node',expected,{}, {'delete':[]})]}
    assert_semantic_equal(attributed_state(r['before']),root)
    assert_semantic_equal(attributed_state(r['after']),root)
    assert_correction(r['displayed'],expected)


def test_f14_t08():
    r=run_js(VIEW_JS+r'''
const doc=new Y.Doc({gc:false}), root=doc.get(); root.insert(0,'abcd');
const base=Y.cloneDoc(doc); root.useRenderer(Y.createDiffRenderer(base,doc));
const rec=recordView(root);
root.insert(2,'X'); rec.checkpoint();
root.insert(root.length,[new Y.Node('Leaf')]); root.get(root.length-1).insert(0,'seed'); rec.checkpoint();
root.delete(1,1); rec.checkpoint(); root.format(0,1,{bold:true}); rec.checkpoint();
root.setAttr('settings',{active:false}); rec.checkpoint(); root.deleteAttr('settings'); rec.checkpoint();
emit({initial:rec.initial,events:rec.events,checkpoints:rec.checkpoints});
''').value
    initial={'name':None,'attrs':{},'positions':attributed_text('abcd')}
    state={'name':None,'attrs':{},'positions':attributed_text('ab')+attributed_text('X',attribution={'insert':[]})+attributed_text('cd')}
    states=[deepcopy(state)]
    state['positions'].append(('node',{'name':'Leaf','attrs':{},'positions':attributed_text('seed',attribution={'insert':[]})},{},{'insert':[]})); states.append(deepcopy(state))
    state['positions'][1:2]=attributed_text('b',attribution={'delete':[]}); states.append(deepcopy(state))
    state['positions'][0:1]=attributed_text('a',{'bold':True},{'format':{'bold':[]}}); states.append(deepcopy(state))
    state['attrs']['settings']=({'active':False},{'insert':[]}); states.append(deepcopy(state))
    del state['attrs']['settings']; states.append(deepcopy(state))
    assert_view_stream(r,initial,states)


def test_f14_t09():
    r=run_js(VIEW_JS+r'''
const rows=[];
for(const action of ['acceptTree','rejectFormat','acceptText','rejectText']) {
 const {base,root,renderer}=reviewPair(n=>n.applyDelta(delta.create().insert([
 delta.create('Mid',{},[delta.create('Leaf',{},'seed')])]).done()));
 const rec=recordView(root);
 if(action==='acceptTree') root.applyDelta(delta.create().retain(1).insert([
 delta.create('Mid',{},[delta.create('Leaf',{},'new')])]).done());
 else if(action==='rejectFormat') root.applyDelta(delta.create().retain(1,{align:'right'}).done());
 else root.applyDelta(delta.create().modify(delta.create().modify(delta.create().retain(2).insert('X'))).done());
 rec.checkpoint();
 if(action.startsWith('accept')) renderer.acceptAllChanges(); else renderer.rejectAllChanges();
 rec.checkpoint();
 rows.push({action,initial:rec.initial,events:rec.events,checkpoints:rec.checkpoints,base:base.get('r').toDeltaDeep().toJSON()});
}
emit(rows);
''').value
    leaf={'name':'Leaf','attrs':{},'positions':attributed_text('seed')}
    mid={'name':'Mid','attrs':{},'positions':[('node',leaf,{}, {})]}
    initial={'name':None,'attrs':{},'positions':[('node',mid,{}, {})]}
    assert len(r)==4
    for row in r:
        pending=deepcopy(initial); settled=deepcopy(initial)
        if row['action']=='acceptTree':
            newleaf={'name':'Leaf','attrs':{},'positions':attributed_text('new',attribution={'insert':[]})}
            newmid={'name':'Mid','attrs':{},'positions':[('node',newleaf,{}, {'insert':[]})]}
            pending['positions'].append(('node',newmid,{}, {'insert':[]}))
            settled['positions'].append(('node',{'name':'Mid','attrs':{},'positions':[('node',{'name':'Leaf','attrs':{},'positions':attributed_text('new')},{},{})]},{},{}))
        elif row['action']=='rejectFormat':
            pending['positions'][0]=('node',deepcopy(mid),{'align':'right'},{'format':{'align':[]}})
        else:
            pending['positions'][0][1]['positions'][0][1]['positions'][2:2]=attributed_text('X',attribution={'insert':[]})
            if row['action']=='acceptText':
                settled['positions'][0][1]['positions'][0][1]['positions']=attributed_text('seXed')
        assert_view_stream(row,initial,[pending,settled])
        assert_semantic_equal(attributed_state(row['base']),settled)
