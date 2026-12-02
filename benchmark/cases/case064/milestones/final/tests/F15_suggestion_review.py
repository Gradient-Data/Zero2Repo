# feature: F15
"""Review real fork edits through public DiffRenderer operations."""
from _helpers import run_js
from F14_helpers import VIEW_JS
from copy import deepcopy
from F13_helpers import attributed_text, attributed_state
from F05_helpers import assert_semantic_equal
from F15_helpers import REVIEW_JS, review_text, assert_review_state, mixed_expected


def test_f15_t01():
    r=run_js(VIEW_JS+REVIEW_JS+r'''
const p=reviewPair(n=>n.insert(0,'seed'));
p.root.insert(2,'XY'); const isolated=reviewState(p);
p.base.get('r').insert(0,'B');
emit({isolated,propagated:reviewState(p)});
''').value
    pending=review_text(''); pending['positions']=attributed_text('se')+attributed_text('XY',attribution={'insert':[]})+attributed_text('ed')
    assert_review_state(r['isolated'],review_text('seed'),review_text('seXYed'),pending)
    pending['positions']=attributed_text('B')+pending['positions']
    assert_review_state(r['propagated'],review_text('Bseed'),review_text('BseXYed'),pending)


def test_f15_t02():
    r=run_js(VIEW_JS+REVIEW_JS+r'''
const p=mixedReview(); const before=reviewState(p);
p.renderer.acceptAllChanges(); emit({before,after:reviewState(p)});
''').value
    base,committed,pending=mixed_expected()
    assert_review_state(r['before'],base,committed,pending,replaced=('color',))
    assert_review_state(r['after'],committed,committed,committed)


def test_f15_t03():
    r=run_js(VIEW_JS+REVIEW_JS+r'''
const p=mixedReview(); const before=reviewState(p);
p.renderer.rejectAllChanges(); emit({before,after:reviewState(p),rootSame:p.doc.get('r')===p.root});
''').value
    base,committed,pending=mixed_expected()
    assert_review_state(r['before'],base,committed,pending,replaced=('color',))
    assert_review_state(r['after'],base,base,base)
    assert r['rootSame'] is True


def test_f15_t04():
    r=run_js(VIEW_JS+REVIEW_JS+r'''
const rows=[];
for (const action of ['accept','reject']) {
 const p=reviewPair(n=>n.insert(0,'abcd'));
 p.root.insert(1,'XY',{bold:true}); p.root.insert(5,'ZZ');
 const first=Y.createRelativePositionFromTypeIndex(p.root,1).item;
 const last=Y.createRelativePositionFromTypeIndex(p.root,2).item;
 const before=reviewState(p);
 if(action==='accept') p.renderer.acceptChanges(first,last); else p.renderer.rejectChanges(first,last);
 rows.push({before,after:reviewState(p)});
}
const p=reviewPair(n=>n.insert(0,[new Y.Node('Separator')]));
p.root.applyDelta(delta.create().insert([delta.create('Panel',{role:'note'},[
 delta.create('Leaf',{rank:3},'deep')])]).done());
const id=Y.createRelativePositionFromTypeIndex(p.root,0).item;
p.root.insert(2,'pending');
const before=reviewState(p); p.renderer.acceptChanges(id,id);
// Range review must handle pre-existing content too, while an independent
// insertion stays pending. The two checkpoints expose over-broad review.
const existing=[];
for (const action of ['accept','reject']) {
 const q=reviewPair(n=>{n.insert(0,'abcdefghij'); n.format(1,2,{ink:'blue'});});
 const formatStart=Y.createRelativePositionFromTypeIndex(q.root,1).item;
 const formatEnd=Y.createRelativePositionFromTypeIndex(q.root,2).item;
 const deleted=Y.createRelativePositionFromTypeIndex(q.root,6).item;
 q.root.format(1,2,{bold:true,ink:'green'});
 q.root.delete(6,1);
 // Append after the 9 live characters, in the ordinary view the delta is applied in.
 q.root.applyDelta(delta.create().retain(9).insert('ZZ').done(),null,{renderer:null});
 const before=reviewState(q);
 if(action==='accept') q.renderer.acceptChanges(formatStart,formatEnd);
 else q.renderer.rejectChanges(formatStart,formatEnd);
 const formatting=reviewState(q);
 if(action==='accept') q.renderer.acceptChanges(deleted,deleted);
 else q.renderer.rejectChanges(deleted,deleted);
 existing.push({before,formatting,after:reviewState(q)});
}
emit({rows,tree:{before,after:reviewState(p)},existing});
''').value
    pending=review_text(''); pending['positions']=attributed_text('a')+attributed_text('XY',{'bold':True},attribution={'insert':[]})+attributed_text('bc')+attributed_text('ZZ',attribution={'insert':[]})+attributed_text('d')
    for row,accept in zip(r['rows'],[True,False]):
        fork=review_text('aXYbcZZd'); fork['positions'][1:3]=attributed_text('XY',{'bold':True})
        # FP-13.03 distinguishes additions from changes to existing styles.
        # An initial style on a newly inserted identity may also be annotated.
        initial = attributed_state(row['before']['view'])
        for pos in initial['positions'][1:3]:
            meta = pos[3]
            if meta.get('format', {}).get('bold') == []:
                del meta['format']['bold']
                if not meta['format']:
                    del meta['format']
        assert_semantic_equal(initial, pending)
        for key, expected in [('base', review_text('abcd')), ('fork', fork)]:
            assert_semantic_equal(attributed_state(row['before'][key]), expected)
        settled=review_text(''); settled['positions']=(attributed_text('a')+attributed_text('XY',{'bold':True})+attributed_text('bc') if accept else attributed_text('abc'))+attributed_text('ZZ',attribution={'insert':[]})+attributed_text('d')
        base=review_text('aXYbcd' if accept else 'abcd')
        if accept: base['positions'][1:3]=attributed_text('XY',{'bold':True})
        assert_review_state(row['after'],base,fork if accept else review_text('abcZZd'),settled)
    assert len(r['rows']) == len(r['existing']) == 2
    for row, accept in zip(r['existing'], [True, False]):
        base = review_text('abcdefghij')
        base['positions'][1:3] = attributed_text('bc', {'ink':'blue'})
        fork = review_text('abcdefhijZZ')
        fork['positions'][1:3] = attributed_text('bc', {'bold':True,'ink':'green'})
        pending = review_text('')
        pending['positions'] = (attributed_text('a') +
            attributed_text('bc', {'bold':True,'ink':'green'},
                            {'format':{'bold':[],'ink':[]}}) + attributed_text('def') +
            attributed_text('g', attribution={'delete':[]}) + attributed_text('hij') +
            attributed_text('ZZ', attribution={'insert':[]}))
        assert_review_state(row['before'],base,fork,pending)
        if accept:
            base['positions'][1:3] = attributed_text('bc', {'bold':True,'ink':'green'})
            pending['positions'][1:3] = attributed_text('bc', {'bold':True,'ink':'green'})
        else:
            fork['positions'][1:3] = attributed_text('bc', {'ink':'blue'})
            pending['positions'][1:3] = attributed_text('bc', {'ink':'blue'})
        assert_review_state(row['formatting'],base,fork,pending)
        if accept:
            del base['positions'][6]
            del pending['positions'][6]
        else:
            fork['positions'][6:6] = attributed_text('g')
            pending['positions'][6:7] = attributed_text('g')
        assert_review_state(row['after'],base,fork,pending)
    separator=('node',review_text('',name='Separator'),{},{})
    leaf=review_text('deep',attrs={'rank':(3,{})},name='Leaf')
    panel=review_text('',attrs={'role':('note',{})},name='Panel'); panel['positions']=[('node',leaf,{},{})]
    base=review_text(''); base['positions']=[('node',panel,{},{}),separator]
    fork=review_text(''); fork['positions']=base['positions']+attributed_text('pending')
    view=review_text(''); view['positions']=base['positions']+attributed_text('pending',attribution={'insert':[]})
    # FP-15.01 and FP-15.03: the complete subtree is pending before review.
    before_base=review_text(''); before_base['positions']=[separator]
    before_view=deepcopy(view)
    pending_leaf=review_text('',attrs={'rank':(3,{'insert':[]})},name='Leaf')
    pending_leaf['positions']=attributed_text('deep',attribution={'insert':[]})
    pending_panel=review_text('',attrs={'role':('note',{'insert':[]})},name='Panel')
    pending_panel['positions']=[('node',pending_leaf,{}, {'insert':[]})]
    before_view['positions'][0]=('node',pending_panel,{}, {'insert':[]})
    assert_review_state(r['tree']['before'],before_base,fork,before_view)
    assert_review_state(r['tree']['after'],base,fork,view)


def test_f15_t05():
    r=run_js(VIEW_JS+REVIEW_JS+r'''
const unrestricted=reviewPair(n=>n.insert(0,'seed'));
unrestricted.renderer.suggestionMode=false;
unrestricted.doc.transact(()=>unrestricted.root.insert(0,'U'),'unrestricted');
const p=reviewPair(n=>n.insert(0,'seed'));
p.renderer.suggestionMode=false; p.renderer.suggestionOrigins=['allowed','also-allowed'];
p.doc.transact(()=>p.root.insert(0,'A'),'allowed'); const allowed=reviewState(p);
p.doc.transact(()=>p.root.insert(p.root.length,'X'),'excluded');
const excluded=reviewState(p);
p.doc.transact(()=>p.root.insert(0,'B'),'also-allowed');
const objects=reviewPair(n=>n.insert(0,'seed'));
const selectedOrigin={binding:'editor'}, otherOrigin={binding:'editor'};
objects.renderer.suggestionMode=false; objects.renderer.suggestionOrigins=[selectedOrigin];
objects.doc.transact(()=>objects.root.insert(0,'O'),selectedOrigin);
objects.doc.transact(()=>objects.root.insert(objects.root.length,'V'),otherOrigin);
emit({objects:reviewState(objects),unrestricted:reviewState(unrestricted),allowed,excluded,second:reviewState(p)});
''').value
    assert_review_state(r['unrestricted'],*[review_text('Useed')]*3)
    assert_review_state(r['allowed'],*[review_text('Aseed')]*3)
    pending=review_text(''); pending['positions']=attributed_text('Aseed')+attributed_text('X',attribution={'insert':[]})
    assert_review_state(r['excluded'],review_text('Aseed'),review_text('AseedX'),pending)
    pending['positions']=attributed_text('B')+pending['positions']
    assert_review_state(r['second'],review_text('BAseed'),review_text('BAseedX'),pending)

    object_pending=review_text('')
    object_pending['positions']=attributed_text('Oseed')+attributed_text('V',attribution={'insert':[]})
    assert_review_state(r['objects'],review_text('Oseed'),review_text('OseedV'),object_pending)
