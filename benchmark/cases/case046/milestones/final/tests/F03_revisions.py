# feature: F03
from F01_helpers import check_javascript
from F03_helpers import check_revision_native, CONCURRENT_HISTORY


def test_stable_identities_and_causal_heads():
    check_javascript(CONCURRENT_HISTORY + '''
assert.deepEqual(A.getHeads(A.init()),[]);
const {joined,root,l,r,expected} = concurrentHistory();
assert.equal(new Set([root,l,r]).size,3);
assert.deepEqual(new Set(A.getHeads(joined)),new Set([l,r]));
assert.deepEqual(A.getHeads(A.view(joined,[root])),[root]);
for (const h of [root,l,r]) { assert.equal(A.inspectChange(joined,h).hash,h); }
const next = A.change(joined,{time:404},x => {x.next=44});
const heads = A.getHeads(next); assert.equal(heads.length,1);
assert.equal(expected.has(heads[0]),false);
assert.deepEqual(new Set(A.inspectChange(next,heads[0]).deps),new Set([l,r]));
assert.deepEqual(new Set(A.getHeads(joined)),new Set([l,r]));
for (const h of [root,l,r]) {
  assert.equal(A.inspectChange(next,h).hash,h);
  assert.equal(A.inspectChange(next,h).message,expected.get(h).message);
}
''')


def test_selected_and_empty_historical_reads():
    check_revision_native("reads")
    check_javascript(CONCURRENT_HISTORY + '''
let d = A.from({map:{gone:41,list:[17,{n:29}]},text:"before"});
const heads = A.getHeads(d);
const historical = A.view(d,heads), empty = A.view(d,[]);
const expected = {map:{gone:41,list:[17,{n:29}]},text:"before"};
function checkPast(v) {
  assert.deepEqual(A.toJS(v),expected);
  assert.equal(v.map.gone,41); assert.equal(v.map.list[0],17);
  assert.equal(v.map.list[1].n,29); assert.equal(v.map.list.length,2);
  assert.equal(v.text,"before");
}
checkPast(historical); assert.deepEqual(A.toJS(empty),{});
assert.deepEqual(Object.keys(empty),[]);
d = A.change(d,x => {x.map.list[0]=88; delete x.map.gone; x.map={replacement:[9]}; x.text="after"});
assert.deepEqual(A.toJS(d),{map:{replacement:[9]},text:"after"});
checkPast(historical);
checkPast(A.view(d,heads));
d = A.change(d,x => {delete x.map; x.extra=99});
assert.deepEqual(A.toJS(d),{text:"after",extra:99});
checkPast(historical);
checkPast(A.view(d,heads));
assert.deepEqual(A.toJS(empty),{}); assert.deepEqual(A.toJS(A.view(d,[])),{});
const {joined,l,r}=concurrentHistory();
const selected=[l,r], reverse=[r,l];
const concurrentExpected={root:11,left:22,right:33};
const selectedView=A.view(joined,selected);
assert.deepEqual(A.toJS(selectedView),concurrentExpected);
assert.deepEqual(A.toJS(A.view(joined,reverse)),concurrentExpected);
const later=A.change(joined,x=>{x.left=71;delete x.right;x.extra=89});
assert.deepEqual(A.toJS(later),{root:11,left:71,extra:89});
assert.deepEqual(A.toJS(selectedView),concurrentExpected);
assert.deepEqual(A.toJS(A.view(later,selected)),concurrentExpected);
''')


def test_independent_writable_current_and_historical_branches():
    check_revision_native("branches")
    check_javascript('''
let d = A.from({map:{n:10},list:[1,2]},{actor:"aa"});
const oldHeads=A.getHeads(d), oldHashes=A.getAllChanges(d).map(c=>A.decodeChange(c).hash);
d = A.change(d,x => {x.map.n=20; x.list.push(3)});
const currentHeads=A.getHeads(d), currentHashes=A.getAllChanges(d).map(c=>A.decodeChange(c).hash);
const past=A.view(d,oldHeads);
let live=A.clone(d), historical=A.clone(past), supplied=A.clone(past,{actor:"cc"});
assert.notEqual(A.getActorId(live),A.getActorId(d));
assert.notEqual(A.getActorId(historical),A.getActorId(d));
assert.notEqual(A.getActorId(live),A.getActorId(historical));
assert.equal(A.getActorId(supplied),"cc");
const branches=[];
for (const [branch,expected,heads,hashes] of [
  [live,{map:{n:20},list:[1,2,3]},currentHeads,currentHashes],
  [historical,{map:{n:10},list:[1,2]},oldHeads,oldHashes],
  [supplied,{map:{n:10},list:[1,2]},oldHeads,oldHashes]]) {
  assert.deepEqual(A.toJS(branch),expected);
  assert.deepEqual(new Set(A.getHeads(branch)),new Set(heads));
  assert.deepEqual(new Set(A.getAllChanges(branch).map(c=>A.decodeChange(c).hash)),new Set(hashes));
  const updated=A.change(branch,x => {x.map.n+=7; x.list.push(8)});
  assert.deepEqual(A.toJS(updated),{map:{n:expected.map.n+7},list:[...expected.list,8]});
  assert.deepEqual(A.toJS(d),{map:{n:20},list:[1,2,3]});
  branches.push(updated);
}
d=A.change(d,x => {x.map.n=90; x.original=31});
assert.deepEqual(branches.map(b=>A.toJS(b)),[
 {map:{n:27},list:[1,2,3,8]}, {map:{n:17},list:[1,2,8]}, {map:{n:17},list:[1,2,8]}]);
let empty=A.clone(A.view(d,[])); assert.deepEqual(A.toJS(empty),{});
assert.deepEqual(A.getHeads(empty),[]); assert.equal(A.getAllChanges(empty).length,0);
empty=A.change(empty,x=>{x.fresh=42}); assert.deepEqual(A.toJS(empty),{fresh:42});
assert.deepEqual(A.toJS(d),{map:{n:90},list:[1,2,3],original:31});
''')


def test_readonly_views_and_unknown_native_revisions():
    check_revision_native("unknown")
    check_javascript('''
let d=A.from({n:7,list:[1,2]}); const heads=A.getHeads(d);
for (const selection of [heads,[]]) {
  const v=A.view(d,selection), before=A.toJS(v);
  assert.throws(()=>A.change(v,x=>{x.n=99}),RangeError);
  assert.deepEqual(A.toJS(v),before);
  const branch=A.change(A.clone(v),x=>{x.n=8}); assert.equal(branch.n,8);
}
assert.deepEqual(A.toJS(d),{n:7,list:[1,2]}); assert.deepEqual(A.getHeads(d),heads);
''')


def test_history_order_inspection_and_successive_states():
    check_javascript(CONCURRENT_HISTORY + '''
const {joined,root,l,r,expected}=concurrentHistory();
const order=A.topoHistoryTraversal(joined);
assert.equal(order.length,expected.size); assert.deepEqual(new Set(order),new Set(expected.keys()));
const seen=new Set();
for (const h of order) {
  const c=A.inspectChange(joined,h), e=expected.get(h);
  assert.equal(c.hash,h); assert.equal(c.actor,e.actor);
  assert.equal(c.message,e.message); assert.equal(c.time,e.time);
  assert.deepEqual(new Set(c.deps),new Set(e.deps));
  for (const dep of c.deps) {assert.ok(seen.has(dep));}
  assert.ok(c.ops.some(op=>op.action === "set" && op.key === e.key && (typeof op.value==='bigint' || (typeof op.value==='number' && Number.isInteger(op.value))) && BigInt(op.value) === BigInt(e.value)));
  seen.add(h);
}
const history=A.getHistory(joined); assert.equal(history.length,expected.size);
const accumulated={}, visited=new Set();
for (const entry of history) {
  const c=entry.change, e=expected.get(c.hash); assert.ok(e);
  assert.equal(visited.has(c.hash),false);
  assert.equal(c.actor,e.actor); assert.equal(c.message,e.message); assert.equal(c.time,e.time);
  assert.deepEqual(new Set(c.deps),new Set(e.deps));
  for (const dep of c.deps) {assert.ok(visited.has(dep));}
  accumulated[e.key]=e.value; visited.add(c.hash);
  assert.deepEqual(A.toJS(entry.snapshot),accumulated);
}
assert.deepEqual(visited,new Set(expected.keys()));
assert.deepEqual(A.toJS(joined),{root:11,left:22,right:33});
const foreign=A.from({unrelated:9}); const unknown=A.getHeads(foreign)[0];
assert.equal(A.inspectChange(joined,unknown),null);
assert.deepEqual(A.getHistory(A.init()),[]);
// Exact 64-bit payloads must remain inspectable independently of visible reads.
const exact={minimum:-9223372036854775808n,maximum:18446744073709551615n};
const wide=A.change(A.init(),{time:17},x=>Object.assign(x,exact));
const head=A.getHeads(wide)[0];
for(const c of [A.decodeChange(A.getAllChanges(wide)[0]),A.inspectChange(wide,head),A.getHistory(wide)[0].change]) {
 assert.equal(typeof c.seq,'number');assert.equal(typeof c.startOp,'number');assert.equal(c.time,17);
 for(const [key,value] of Object.entries(exact)) {
  const edits=c.ops.filter(o=>o.action==='set'&&o.key===key);
  assert.equal(edits.length,1);
  const actual=edits[0].value;
  assert.ok(typeof actual==='bigint'||(typeof actual==='number'&&Number.isInteger(actual)));
  assert.equal(BigInt(actual),value);
 }
}
''')
