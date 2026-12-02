# feature: F11
"""Stable cursors through public absolute and deep position entries."""
from _helpers import run_js
from F08_helpers import UPDATE_JS
from F11_helpers import POSITION_JS


def test_f11_t01():
    out = run_js(POSITION_JS + r'''
const doc=new Y.Doc(), n=doc.get('cursor'); n.insert(0,'abcdef');
const anchors=[Y.createRelativePositionFromTypeIndex(n,3),
 Y.createRelativePositionFromTypeIndex(n,3,-1),Y.createRelativePositionFromTypeIndex(n,3,0)];
const before=anchors.map(a=>absoluteAt(a,doc,n));
n.insert(3,'XYZ');
emit({before,after:anchors.map(a=>absoluteAt(a,doc,n)),text:n.toString()});
''').value
    assert out['text'] == 'abcXYZdef'
    assert out['before'] == [dict(sameNode=True,index=3,assoc=a) for a in (0,-1,0)]
    assert out['after'] == [dict(sameNode=True,index=i,assoc=a) for i,a in ((6,0),(3,-1),(6,0))]


def test_f11_t02():
    out = run_js(POSITION_JS + r'''
const doc=new Y.Doc(), n=doc.get(); n.insert(0,'abcdefgh');
const cursor=Y.createRelativePositionFromTypeIndex(n,4), end=Y.createRelativePositionFromTypeIndex(n,8);
const read=()=>[absoluteAt(cursor,doc,n),absoluteAt(end,doc,n)];
const stages=[read()]; n.insert(0,'XYZ'); stages.push(read());
n.delete(1,2); stages.push(read());
n.insert(n.length,'!?'); stages.push(read());
n.delete(4,3); stages.push(read());
const empty=doc.get('empty'), e=Y.createRelativePositionFromTypeIndex(empty,0);
const emptyBefore=absoluteAt(e,doc,empty); empty.insert(0,'new');
emit({stages,text:n.toString(),emptyBefore,emptyAfter:absoluteAt(e,doc,empty)});
''').value
    assert out['text'] == 'Xabcgh!?'
    assert out['stages'] == [[dict(sameNode=True,index=i,assoc=0) for i in pair]
                             for pair in ((4,8),(7,11),(5,9),(5,11),(4,8))]
    assert out['emptyBefore'] == dict(sameNode=True,index=0,assoc=0)
    assert out['emptyAfter'] == dict(sameNode=True,index=3,assoc=0)


def test_f11_t03():
    # Only bytes cross invocations; neither anchor objects nor source nodes survive.
    for version in (1,2):
        payload = run_js(POSITION_JS + UPDATE_JS + r'''
const doc=new Y.Doc(), root=doc.get('tree'); root.insert(0,[new Y.Node()]);
const child=root.get(0); child.insert(0,'orchard');
emit({anchor:Y.encodeRelativePosition(Y.createRelativePositionFromTypeIndex(child,3)),
 history:updateFamily(input).encode(doc)});
''',input=version).value
        out = run_js(POSITION_JS + UPDATE_JS + r'''
const doc=new Y.Doc(), anchor=Y.decodeRelativePosition(input.anchor);
const missing=Y.createAbsolutePositionFromRelativePosition(anchor,doc);
updateFamily(input.version).apply(doc,input.history);
const child=doc.get('tree').get(0), before=absoluteAt(anchor,doc,child);
child.insert(0,'fresh ');
emit({missing:missing===null,before,after:absoluteAt(anchor,doc,child),text:child.toString()});
''',input={**payload,'version':version}).value
        assert out == {'missing':True,'before':dict(sameNode=True,index=3,assoc=0),
                       'after':dict(sameNode=True,index=9,assoc=0),'text':'fresh orchard'}


def test_f11_t04():
    out = run_js(POSITION_JS + r'''
const doc=new Y.Doc(), root=doc.get('view'); root.insert(0,['scalar',new Y.Node()]);
const child=root.get(1); child.insert(0,'garden');
const attr=root.setAttr('caption',new Y.Node()); attr.insert(0,'title');
root.setAttr('status','draft');
const paths=[[1,3],['caption',2],['status'],[0]];
const positions=paths.map((p,i)=>dpos.create(p,i===1?-1:1));
const anchors=Y.createRelativePositionsFromDeltaPositions(root,positions);
const before=Y.createDeltaPositionsFromRelativePositions(root,anchors).map(deepAt);
const docAnchors=Y.createRelativePositionsFromDeltaPositions(doc,
 positions.map(p=>dpos.create(['view',...p.path],p.assoc)));
const docBefore=Y.createDeltaPositionsFromRelativePositions(doc,docAnchors).map(deepAt);
const single=Y.createRelativePositionFromDeltaPosition(root,dpos.create([1,3]));
root.insert(0,['prefix']); child.insert(0,'big '); attr.insert(0,'a ');
root.setAttr('status',17);
const after=Y.createDeltaPositionsFromRelativePositions(root,anchors).map(deepAt);
const singleAfter=deepAt(Y.createDeltaPositionFromRelativePosition(doc,single));
root.deleteAttr('status');
emit({valid:anchors.map(a=>a!==null),docValid:docAnchors.map(a=>a!==null),before,docBefore,after,singleAfter,
 deleted:deepAt(Y.createDeltaPositionFromRelativePosition(root,anchors[2]))});
''').value
    before=[{'path':p,'assoc':a} for p,a in (([1,3],1),(['caption',2],-1),(['status'],1),([0],1))]
    assert out['valid'] == out['docValid'] == [True]*4
    assert out['before'] == before
    assert out['docBefore'] == [dict(path=['view']+p['path'],assoc=p['assoc']) for p in before]
    assert out['after'] == [dict(path=p,assoc=a) for p,a in (([2,7],1),(['caption',4],-1),(['status'],1),([1],1))]
    assert out['singleAfter'] == dict(path=['view',2,7],assoc=1)
    assert out['deleted'] is None


def test_f11_t05():
    out = run_js(POSITION_JS + r'''
const doc=new Y.Doc(), root=doc.get('view'); root.insert(0,['plain',new Y.Node()]);
root.get(1).insert(0,'abcdef'); root.setAttr('scalar',42);
const paths=[['view',1,2],[],['view',0,0],['view',1,6],['view','absent',0],
 ['view',99,0],['view'],[0],['view','scalar',0],['view',1,0]];
const anchors=Y.createRelativePositionsFromDeltaPositions(doc,paths.map(p=>dpos.create(p)));
emit({valid:anchors.map(a=>a!==null),back:Y.createDeltaPositionsFromRelativePositions(doc,anchors).map(deepAt)});
''').value
    assert out['valid'] == [True,False,False,True,False,False,False,False,False,True]
    assert out['back'] == [dict(path=['view',1,2],assoc=1),None,None,
                           dict(path=['view',1,6],assoc=1),None,None,None,None,None,
                           dict(path=['view',1,0],assoc=1)]


def test_f11_t06():
    out = run_js(POSITION_JS + r'''
const doc=new Y.Doc(), n=doc.get('text'); n.insert(0,'So amber forest');
const anchor=Y.createRelativePositionFromTypeIndex(n,5);
const undo=new Y.UndoManager(n); n.delete(3,6);
const removed=absoluteAt(anchor,doc,n), removedText=n.toString(); undo.undo();
const read=()=>({text:n.toString(),default:absoluteAt(anchor,doc,n),
 disabled:absoluteAt(anchor,doc,n,false),
 deepDefault:deepAt(Y.createDeltaPositionFromRelativePosition(n,anchor)),
 deepDisabled:deepAt(Y.createDeltaPositionFromRelativePosition(n,anchor,{followUndoneDeletions:false}))});
const restored=read();n.insert(0,'++');
emit({removed,removedText,restored,moved:read()});
''').value
    assert out['removed'] == dict(sameNode=True,index=3,assoc=0)
    assert out['removedText'] == 'So forest'
    # FP-11.06 does not fix which side of the restored run represents the old gap.
    edge = out['restored']['disabled']['index']
    assert type(edge) is int and edge in (3,9)
    for label,shift in [('restored',0),('moved',2)]:
        assert out[label] == {'text':'++So amber forest' if shift else 'So amber forest',
            'default':dict(sameNode=True,index=5+shift,assoc=0),
            'disabled':dict(sameNode=True,index=edge+shift,assoc=0),
            'deepDefault':dict(path=[5+shift],assoc=1),
            'deepDisabled':dict(path=[edge+shift],assoc=1)}
