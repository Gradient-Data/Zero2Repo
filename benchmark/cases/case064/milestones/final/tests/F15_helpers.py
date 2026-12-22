# feature: F15
"""Suggestion scenarios and independent expected semantic states."""
from F13_helpers import attributed_state, attributed_text, settle_replaced_attrs
from F05_helpers import assert_semantic_equal

REVIEW_JS = r'''
function reviewState(pair) {
 return {base:pair.base.get('r').toDeltaDeep().toJSON(),
 fork:pair.root.toDeltaDeep({renderer:null}).toJSON(),
 view:pair.root.toDeltaDeep().toJSON()};
}
function mixedReview() {
 const p=reviewPair(n=>{n.insert(0,'abcdef'); n.format(0,1,{ink:'blue'}); n.setAttr('color','red');});
 p.root.applyDelta(delta.create().retain(1,{ink:'green'}).retain(1).delete(1).insert('XY').done(),null,{renderer:null});
 p.root.setAttr('color','blue');
 return p;
}
'''


def review_text(text, *, attrs=None, name=None):
    return {'name':name, 'attrs':attrs or {}, 'positions':attributed_text(text)}


def assert_review_state(raw, base, fork, view, replaced=()):
    for key, expected in [('base',base),('fork',fork),('view',view)]:
        state = attributed_state(raw[key])
        if key == 'view':
            state = settle_replaced_attrs(state, replaced)
        assert_semantic_equal(state, expected)


def mixed_expected():
    base=review_text('abcdef',attrs={'color':('red',{})})
    base['positions'][:1]=attributed_text('a',{'ink':'blue'})
    committed=review_text('abXYdef',attrs={'color':('blue',{})})
    committed['positions'][:1]=attributed_text('a',{'ink':'green'})
    pending=review_text('',attrs={'color':('blue',{'insert':[]})})
    pending['positions']=(attributed_text('a',{'ink':'green'},{'format':{'ink':[]}})+
        attributed_text('b')+attributed_text('c',attribution={'delete':[]})+
        attributed_text('XY',attribution={'insert':[]})+attributed_text('def'))
    return base,committed,pending
