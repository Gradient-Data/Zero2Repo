# feature: F16
"""Selective history through public undo operations and actual document state."""
from _helpers import run_js
from F04_helpers import rich_positions, text_positions
from F10_helpers import SELECTION_JS
from F16_helpers import UNDO_JS


def test_f16_t01():
    r=run_js(r'''
const rows=[];
for(const kind of ['document','node','group','extend']) {
 const d=new Y.Doc(), a=d.get('a'), b=d.get('b'), c=d.get('c');
 const child=new Y.Node(); a.insert(0,[child]);
 const u=new Y.UndoManager(kind==='document'?d:kind==='group'?[a,b]:a,{captureTimeout:100000});
 if(kind==='extend') { b.insert(0,'old'); u.addToScope(b); }
 d.transact(()=>{child.insert(0,'deep'); b.insert(b.length,'B'); c.insert(0,'C');});
 const state=()=>[child.toString(),b.toString(),c.toString()];
 const before=state(); u.undo(); const undone=state(); u.redo();
 rows.push({kind,before,undone,redone:state()});
}
emit(rows);
''').value
    for x in r:
        old='old' if x['kind']=='extend' else ''
        before=['deep',old+'B','C']
        assert x['before']==before and x['redone']==before
        assert x['undone']==['', old if x['kind']!='node' else 'B', '' if x['kind']=='document' else 'C']


def test_f16_t02():
    r=run_js(r'''
const d=new Y.Doc(), n=d.get(), u=new Y.UndoManager(n,{captureTimeout:0});
d.transact(()=>n.insert(n.length,['excluded']),'other');
const excluded=u.canUndo(); n.insert(n.length,['default']);
const eligible=u.canUndo(); u.undo(); const defaults=n.toArray();
const e=new Y.Doc(), a=e.get(); class Origin {};
const v=new Y.UndoManager(a,{captureTimeout:0,trackedOrigins:new Set(['chosen',Origin]),
 captureTransaction:tr=>tr.origin!=='blocked'});
const rows=[];
function edit(label,origin) { e.transact(()=>a.insert(a.length,[label]),origin); rows.push(v.canUndo()); }
edit('null',null); edit('other','other'); edit('chosen','chosen'); v.undo();
edit('category',new Origin()); v.undo();
v.addTrackedOrigin('added'); edit('added','added'); v.undo();
v.removeTrackedOrigin('added'); edit('removed','added');
v.addTrackedOrigin('blocked'); edit('blocked','blocked');
emit({excluded,eligible,defaults,rows,remaining:a.toArray()});
''').value
    assert r=={'excluded':False,'eligible':True,'defaults':['excluded'],
               'rows':[False,False,True,True,True,False,False],
               'remaining':['null','other','removed','blocked']}


def test_f16_t03():
    r=run_js(UNDO_JS+r'''
const rows=[];
for(const explicit of [false,true]) {
 const interval=explicit?800:500, gap=explicit?500:330;
 const d=new Y.Doc(), n=d.get(), u=new Y.UndoManager(n,explicit?{captureTimeout:interval}:{});
 const stamps=[], finishes=[];
 for(const s of ['A','B','C']) {
   if(stamps.length) await undoPause(gap);
   stamps.push(performance.now()); n.insert(n.length,s); finishes.push(performance.now());
 }
 const full=n.toString(); u.undo(); const grouped=n.toString(); u.redo();
 u.stopCapturing(); n.insert(n.length,'D'); u.undo(); const stopped=n.toString(); u.redo();
 await undoPause(interval+350); n.insert(n.length,'E'); u.undo();
 const expired=n.toString(), contrast=[];
 // FP-16.03: identical elapsed gaps must distinguish the default from 800ms.
 // Clock readings bracket the entire synchronous edits, not an assumed
 // internal capture point. Retry boundedly if scheduling obscures the gap.
 for(let attempt=0;attempt<3;attempt++) {
   u.stopCapturing(); const before=n.toString();
   const firstStart=performance.now(); n.insert(n.length,'F'); const firstEnd=performance.now();
   await undoPause(610);
   const secondStart=performance.now(); n.insert(n.length,'G'); const secondEnd=performance.now();
   u.undo(); const undone=n.toString(); u.redo();
   const minimum=secondStart-firstEnd, maximum=secondEnd-firstStart;
   contrast.push({before,undone,redone:n.toString(),minimum,maximum});
   if(minimum>500 && maximum<800) break;
 }
 rows.push({interval,stamps,finishes,full,grouped,stopped,expired,contrast});
}
emit(rows);
''',timeout=45).value
    for x in r:
        stamps=x['stamps']; finishes=x['finishes']; interval=x['interval']
        # Capture happens during the synchronous edit call. Bracket that time
        # externally: a slower conforming edit or scheduler stall can make a
        # planned sub-interval gap cross the boundary. Accept every grouping
        # consistent with these measured windows. Normal short calls make the
        # grouping unambiguous; the total span still distinguishes a rolling
        # interval from one measured since the first edit.
        starts = {0}
        for i in range(1, len(stamps)):
            minimum_gap = stamps[i] - finishes[i-1]
            maximum_gap = finishes[i] - stamps[i-1]
            if minimum_gap >= interval:
                starts = {i}
            elif maximum_gap >= interval:
                starts.add(i)
        assert stamps[-1]-finishes[0]>interval, x
        assert x['grouped'] in {'ABC'[:i] for i in starts}, x
        assert (x['full'],x['stopped'],x['expired'])==('ABC','ABC','ABCD')
        measured = [c for c in x['contrast'] if c['minimum']>500 and c['maximum']<800]
        assert measured, ('No unambiguous between-interval measurement', x['contrast'])
        c=measured[-1]
        assert c['redone'] == c['before']+'FG', c
        assert c['undone'] == c['before']+('F' if interval==500 else ''), c


def test_f16_t04():
    r=run_js(r'''
const d=new Y.Doc(), n=d.get('text'), a=d.get('children');
n.insert(0,'seed'); a.insert(0,['old','keep']);
const u=new Y.UndoManager(d,{captureTimeout:0});
const state=()=>({text:n.toDelta().toJSON(),children:a.toArray()});
const states=[state()];
n.insert(4,'!'); states.push(state());
n.delete(1,2); states.push(state());
n.format(0,1,{bold:true}); states.push(state());
a.delete(0,1); states.push(state()); a.insert(1,['new']); states.push(state());
const undo=[],redo=[];
for(let i=0;i<5;i++){u.undo();undo.push(state());}
for(let i=0;i<5;i++){u.redo();redo.push(state());}
emit({states,undo,redo});
''').value
    expected=[('seed',['old','keep']),('seed!',['old','keep']),('sd!',['old','keep']),
              ('sd!',['old','keep']),('sd!',['keep']),('sd!',['keep','new'])]
    def check(obs,index):
        text,children=expected[index]
        positions=text_positions(text)
        if index>=3: positions[0]=text_positions(text[0],{'bold':True})[0]
        assert rich_positions(obs['text'])==positions
        assert obs['children']==children
    for i,x in enumerate(r['states']): check(x,i)
    for i,x in enumerate(r['undo']): check(x,4-i)
    for i,x in enumerate(r['redo']): check(x,i+1)


def test_f16_t05():
    r=run_js(SELECTION_JS+r'''
const rows=[];
for(const override of [false,true]) {
 const d=new Y.Doc(), peer=new Y.Doc(), a=d.get(), b=peer.get();
 d.on('update',bytes=>Y.applyUpdate(peer,bytes,d));
 peer.on('update',bytes=>Y.applyUpdate(d,bytes,peer));
 const u=new Y.UndoManager(a,override?{ignoreRemoteAttributeChanges:true}:{});
 a.setAttr('color','first'); b.setAttr('color','peer-before');
 a.setAttr('color','local'); b.setAttr('color','peer-after'); b.insert(0,'remote');
 const state=()=>[a.getAttr('color'),b.getAttr('color'),a.toDelta().toJSON(),b.toDelta().toJSON()];
 const before=state(); u.undo(); const undone=state(); u.redo();
 rows.push({before,undone,redone:state()});
}
emit(rows);
''').value
    for x in r:
        for state in ('before','undone','redone'):
            assert rich_positions(x[state][2])==text_positions('remote')
            assert rich_positions(x[state][3])==text_positions('remote')
            x[state]=x[state][:2]
        assert x['before']==['peer-after','peer-after']
    assert r[0]['undone']==r[0]['before']==r[0]['redone']
    assert r[1]['undone']==['peer-before','peer-before']
    assert r[1]['redone']==['peer-after','peer-after']


def test_f16_t06():
    r=run_js(r'''
const rows=[];
for(const mode of ['undo','redo','both','new']) {
 const d=new Y.Doc(),n=d.get(),u=new Y.UndoManager(n,{captureTimeout:0});
 const state=()=>[u.canUndo(),u.canRedo(),n.toString()];
 const empty=state(); u.undo();u.redo(); const inert=state();
 n.insert(0,'A'); const edited=state(); n.insert(1,'B'); u.undo(); const split=state();
 if(mode==='undo')u.clear(true,false);
 if(mode==='redo')u.clear(false,true);
 if(mode==='both')u.clear();
 if(mode==='new')n.insert(1,'C');
 const cleared=state(); u.redo(); const redone=state(); u.undo();
 rows.push({mode,empty,inert,edited,split,cleared,redone,undone:state()});
}
emit(rows);
''').value
    ends={'undo':([False,True,'A'],[True,False,'AB'],[False,True,'A']),
          'redo':([True,False,'A'],[True,False,'A'],[False,True,'']),
          'both':([False,False,'A'],[False,False,'A'],[False,False,'A']),
          'new':([True,False,'AC'],[True,False,'AC'],[True,True,'A'])}
    for x in r:
        assert x['empty']==x['inert']==[False,False,'']
        assert x['edited']==[True,False,'A'] and x['split']==[True,True,'A']
        assert (x['cleared'],x['redone'],x['undone'])==ends[x['mode']]


def test_f16_t07():
    r=run_js(UNDO_JS+r'''
const d=new Y.Doc(),n=d.get(),u=new Y.UndoManager(n,{captureTimeout:100000});
const events=recordUndoEvents(u);
n.insert(0,'A');n.insert(1,'B');u.stopCapturing();n.insert(2,'C');
u.undo();u.redo();u.clear(true,false);u.clear(false,true);
n.insert(n.length,'D');u.undo();u.clear(false,true);
emit({events,text:n.toString()});
''').value
    events=r['events']
    assert [(x['kind'],x.get('type')) for x in events[:7]]==[
        ('stack-item-added','undo'),('stack-item-updated','undo'),('stack-item-added','undo'),
        ('stack-item-added','redo'),('stack-item-popped','undo'),
        ('stack-item-added','undo'),('stack-item-popped','redo')]
    assert events[0]['cursor']==events[1]['cursor']=='cursor-0'
    assert events[4]['cursor']==events[2]['cursor']=='cursor-2'
    assert events[6]['cursor']==events[3]['cursor']=='cursor-3'
    assert [x for x in events if x['kind']=='stack-cleared']==[
        {'kind':'stack-cleared','undo':True,'redo':False},
        {'kind':'stack-cleared','undo':False,'redo':True}]
    assert r['text']=='ABC'


def test_f16_t08():
    r=run_js(r'''
const d=new Y.Doc(),n=d.get();
const u=new Y.UndoManager(n,{deleteFilter:item=>
 item.content instanceof Y.ContentType && item.content.type.getAttr('protected')!==true});
const keep=new Y.Node('keep'),remove=new Y.Node('remove');
keep.setAttr('protected',true); keep.insert(0,'retained'); remove.insert(0,'discarded');
n.insert(0,[keep,remove]);
const read=()=>n.toArray().map(x=>[x.name,x.toDelta().toJSON(),x.getAttrs()]);
const before=read();u.undo();emit({before,after:read()});
''').value
    assert [x[0] for x in r['before']]==['keep','remove']
    assert [x[2] for x in r['before']]==[{'protected':True},{}]
    for x,text in zip(r['before'],['retained','discarded']):
        assert rich_positions(x[1])==text_positions(text)
    assert r['after']==[r['before'][0]]



def test_f16_t09():
    r=run_js(SELECTION_JS+r'''
const d=new Y.Doc({gc:false}),n=d.get(),f=updateFamily(1),updates=captureUpdates(d,f);
n.insert(0,['restore','stay']); n.delete(0,1);
const deleted=f.coverage(updates.at(-1)).deletes;
n.insert(n.length,['remove']); const inserted=f.coverage(updates.at(-1)).inserts;
n.insert(n.length,['unselected']);
const before=n.toArray();
Y.undoContentIds(d,Y.createContentIds(inserted,deleted));
const mixed=n.toArray();
// A deletion-only selection can restore an identity inserted earlier in history.
n.insert(n.length,['revive']);n.delete(n.length-1,1);
const onlyDeletion=f.coverage(updates.at(-1)).deletes;
Y.undoContentIds(d,Y.createContentIds(Y.createIdSet(),onlyDeletion));
emit({before,mixed,restored:n.toArray()});
''').value
    assert r=={'before':['stay','remove','unselected'],
               'mixed':['restore','stay','unselected'],
               'restored':['restore','stay','unselected','revive']}
