# feature: F16
from F16_helpers import check_visibility


def test_causal_boundaries_current_and_historical():
    check_visibility(r'''
let base=authored({stable:7},bob);
let a=A.clone(base,{author:alice});
a=A.change(a,d=>{d.early=10}); const early=A.getHeads(a);
let concurrent=A.clone(base,{author:alice});
concurrent=A.change(concurrent,d=>{d.concurrent=20});
a=A.change(a,d=>{d.later=30});
a=A.merge(a,concurrent);
a=A.clone(a,{author:bob}); a=A.change(a,d=>{d.other=40});
const latest=A.getHeads(a);
assert.deepEqual(plain(a),{stable:7,early:10,concurrent:20,later:30,other:40});
a=A.maskAuthor(a,alice,early);
assert.deepEqual(plain(a),{stable:7,early:10,other:40});
assert.deepEqual(plain(A.view(a,early)),{stable:7,early:10});
assert.deepEqual(plain(A.view(a,latest)),{stable:7,early:10,other:40});
a=A.maskAuthor(a,alice,[]);
assert.deepEqual(plain(a),{stable:7,other:40});
assert.deepEqual(plain(A.view(a,early)),{stable:7});
''')


def test_reveal_preserves_history_and_policy_queries():
    check_visibility(r'''
let d=authored({n:13}); const first=A.getHeads(d);
d=A.change(d,x=>{x.n=29;x.extra=41});
const heads=A.getHeads(d).sort(), ids=history(d);
assert.equal(A.isAuthorMasked(d,alice),false);
d=A.maskAuthor(d,alice,first);
assert.equal(A.isAuthorMasked(d,alice),true);
assert.equal(A.isAuthorMasked(d,bob),false);
assert.deepEqual(plain(d),{n:13});
assert.deepEqual(A.getHeads(d).sort(),heads);assert.deepEqual(history(d),ids);
d=A.maskAuthor(d,alice,[]);assert.deepEqual(plain(d),{});
assert.equal(A.isAuthorMasked(d,alice),true);
assert.deepEqual(A.getHeads(d).sort(),heads);assert.deepEqual(history(d),ids);
d=A.revealAuthor(d,alice);
assert.deepEqual(plain(d),{n:29,extra:41});assert.equal(A.isAuthorMasked(d,alice),false);
assert.deepEqual(A.getHeads(d).sort(),heads);assert.deepEqual(history(d),ids);
''')


def test_multiple_actors_and_partly_pending_boundaries():
    check_visibility(r'''
let {obs,boundary,heads,yHeads}=pendingCase();
assert.equal(A.getActorsForAuthor(obs,alice).length,2);
obs=A.maskAuthor(obs,alice,heads);
assert.deepEqual(plain(obs),{x:11});
assert.deepEqual(plain(A.view(obs,yHeads)),{x:11});
[obs]=A.applyChanges(obs,[boundary]);
assert.deepEqual(plain(obs),{x:11,y:22,ack:44});
assert.deepEqual(plain(A.view(obs,yHeads)),{x:11,y:22});
assert.equal(A.isAuthorMasked(obs,alice),true);
obs=A.revealAuthor(obs,alice);
assert.deepEqual(plain(obs),{x:11,y:22,xLater:33,yLater:55,ack:44});
''')


def test_masked_local_edits_keep_visible_sequence_targets():
    check_visibility(r'''
let d=authored({items:[10,20,30],text:'abcd'});
const boundary=A.getHeads(d), oldIds=history(d);
d=A.change(d,x=>{x.items.unshift(5); A.splice(x,['text'],0,0,'Z')});
d=A.maskAuthor(d,alice,boundary);
assert.deepEqual(plain(d),{items:[10,20,30],text:'abcd'});
d=A.change(d,x=>{x.items.splice(1,1); A.splice(x,['text'],2,1,'!')});
assert.deepEqual(plain(d),{items:[10,20,30],text:'abcd'});
assert.equal(history(d).length,oldIds.length+2);
const expected={items:[5,10,30],text:'Zab!d'};
let loaded=A.load(A.save(d));assert.deepEqual(plain(loaded),expected);
let source=endpoint(d),peer=endpoint(A.init());exchange(source,peer);d=source.d;
assert.deepEqual(plain(peer.d),expected);assert.deepEqual(history(peer.d),history(d));
assert.deepEqual(plain(d),{items:[10,20,30],text:'abcd'});
d=A.revealAuthor(d,alice);assert.deepEqual(plain(d),expected);
''')


def test_policy_is_local_to_saved_and_exchanged_history():
    check_visibility(r'''
let d=authored({n:8});const boundary=A.getHeads(d);
d=A.change(d,x=>{x.n=19;x.hidden=[2,4]});const ids=history(d);
d=A.maskAuthor(d,alice,boundary);assert.deepEqual(plain(d),{n:8});
let loaded=A.load(A.save(d));
assert.deepEqual(plain(loaded),{n:19,hidden:[2,4]});
assert.equal(A.isAuthorMasked(loaded,alice),false);assert.deepEqual(history(loaded),ids);
let changes=A.getAllChanges(d), receiver=A.init();[receiver]=A.applyChanges(receiver,changes);
assert.deepEqual(plain(receiver),{n:19,hidden:[2,4]});
assert.equal(A.isAuthorMasked(receiver,alice),false);assert.deepEqual(history(receiver),ids);
let source=endpoint(d),peer=endpoint(A.init());exchange(source,peer);
assert.deepEqual(plain(peer.d),{n:19,hidden:[2,4]});
assert.equal(A.isAuthorMasked(peer.d,alice),false);assert.deepEqual(history(peer.d),ids);
assert.deepEqual(plain(source.d),{n:8});assert.equal(A.isAuthorMasked(source.d,alice),true);
''')


def test_visibility_patches_and_invalid_mutation_contexts():
    check_visibility(r'''
let events=[];
const callback=(patches,info)=>events.push({patches,before:plain(info.before),after:plain(info.after)});
function transitions(before,after) {
 assert.ok(events.length>0);let value=before;
 for(const e of events){assert.deepEqual(e.before,value);value=replay(value,e.patches);assert.deepEqual(value,e.after);}
 assert.deepEqual(value,after);events=[];
}
let d=authored({list:[1,2]},bob); const initial=A.getHeads(d);
d=A.clone(d,{author:alice}); d=A.change(d,x=>{x.list.unshift(3)});
const last=A.getHeads(d);
assert.deepEqual(replay({list:[1,2]},A.diff(d,initial,last)),{list:[3,1,2]});
d=A.maskAuthor(d,alice,initial,{patchCallback:callback});
transitions({list:[3,1,2]},{list:[1,2]});
assert.deepEqual(replay({list:[1,2]},A.diff(d,initial,last)),{list:[1,2]});
d=A.maskAuthor(d,alice,initial,{patchCallback:callback});assert.equal(events.length,0);
d=A.revealAuthor(d,alice,{patchCallback:callback});transitions({list:[1,2]},{list:[3,1,2]});
d=A.revealAuthor(d,alice,{patchCallback:callback});assert.equal(events.length,0);
assert.deepEqual(replay({list:[1,2]},A.diff(d,initial,last)),{list:[3,1,2]});
let {obs,boundary,heads}=pendingCase();obs=A.maskAuthor(obs,alice,heads);
const beforeHeads=A.getHeads(obs);
assert.deepEqual(replay({},A.diff(obs,[],beforeHeads)),{x:11});
[obs]=A.applyChanges(obs,[boundary],{patchCallback:callback});
transitions({x:11},{x:11,y:22,ack:44});
assert.deepEqual(replay({},A.diff(obs,[],beforeHeads)),{x:11,y:22});
// Both visibility entries must reject all three invalid mutation contexts.
let stale=authored({n:1});let live=A.change(stale,x=>{x.n=2});
let historical=A.view(live,A.getHeads(stale));
for(const mutate of [x=>A.maskAuthor(x,alice,[]),x=>A.revealAuthor(x,alice)]) {
 assert.throws(()=>mutate(stale),RangeError);
 assert.throws(()=>mutate(historical),RangeError);
 assert.throws(()=>A.change(A.clone(live),x=>{mutate(x)}),RangeError);
}
assert.deepEqual(plain(live),{n:2});
''')
