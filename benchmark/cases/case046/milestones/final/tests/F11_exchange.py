# feature: F11
from F01_helpers import check_javascript
from F03_helpers import CONCURRENT_HISTORY
from F11_helpers import EXCHANGE_CHAIN, check_exchange_batch


def test_export_selection_and_replay():
    check_javascript(CONCURRENT_HISTORY + '''
const empty=A.init({actor:"dd"});
assert.equal(A.getLastLocalChange(empty),undefined);
assert.deepEqual(A.getAllChanges(empty),[]);
const {joined,root,l,r}=concurrentHistory();
const ids=changes=>changes.map(c=>A.decodeChange(c).hash);
assert.deepEqual(new Set(ids(A.getAllChanges(joined))),new Set([root,l,r]));
// The remote import must not replace the actor's last local change.
assert.equal(A.decodeChange(A.getLastLocalChange(joined)).hash,l);
const [imported]=A.applyChanges(A.init({actor:"ee"}),A.getAllChanges(joined));
assert.equal(A.getLastLocalChange(imported),undefined);
assert.deepEqual(A.toJS(imported),{root:11,left:22,right:33});
const latest=A.change(joined,x=>{x.next=44});
const n=A.getHeads(latest)[0];
assert.equal(A.decodeChange(A.getLastLocalChange(latest)).hash,n);
assert.deepEqual(new Set(ids(A.getAllChanges(latest))),new Set([root,l,r,n]));
for (const [heads,wanted] of [[[],[root,l,r,n]],[[root],[l,r,n]],[[l],[r,n]],[[l,r],[n]],[[n],[]]]) {
  const old=A.view(latest,heads);
  const changes=A.getChanges(old,latest);
  assert.deepEqual(new Set(ids(changes)),new Set(wanted));
  assert.equal(changes.length,wanted.length);
  const [replayed]=A.applyChanges(A.clone(old),changes);
  assert.deepEqual(A.toJS(replayed),{root:11,left:22,right:33,next:44});
  assert.deepEqual(new Set(A.getHeads(replayed)),new Set([n]));
}
''')


def test_out_of_order_changes_wait_and_apply_once():
    check_javascript(EXCHANGE_CHAIN + '''
const {changes,hashes}=exchangeChain();
let receiver=A.init();
[receiver]=A.applyChanges(receiver,[changes[2],changes[2]]);
assert.deepEqual(A.toJS(receiver),{});
assert.deepEqual(A.getHeads(receiver),[]);
[receiver]=A.applyChanges(receiver,[changes[0]]);
assert.deepEqual(A.toJS(receiver),{items:[10],count:new A.Counter(0)});
assert.deepEqual(A.getHeads(receiver),[hashes[0]]);
// The final change is not resent when its immediate prerequisite arrives.
[receiver]=A.applyChanges(receiver,[changes[1]]);
assert.deepEqual(A.toJS(receiver),{items:[10,20,30],count:new A.Counter(7)});
assert.deepEqual(A.getHeads(receiver),[hashes[2]]);
for (const batch of [[changes[1],changes[0]],changes,[changes[2]]]) {
  [receiver]=A.applyChanges(receiver,batch);
  assert.deepEqual(A.toJS(receiver),{items:[10,20,30],count:new A.Counter(7)});
  assert.deepEqual(new Set(A.getAllChanges(receiver).map(c=>A.decodeChange(c).hash)),new Set(hashes));
}
''')


def test_missing_dependency_identities_resolve():
    check_javascript(EXCHANGE_CHAIN + '''
const {changes,hashes}=exchangeChain();
let receiver=A.init();
assert.deepEqual(A.getMissingDeps(receiver,[]),[]);
[receiver]=A.applyChanges(receiver,[changes[2]]);
assert.deepEqual(new Set(A.getMissingDeps(receiver,[])),new Set([hashes[1]]));
[receiver]=A.applyChanges(receiver,[changes[1]]);
assert.deepEqual(new Set(A.getMissingDeps(receiver,[])),new Set([hashes[0]]));
[receiver]=A.applyChanges(receiver,[changes[0]]);
assert.deepEqual(A.getMissingDeps(receiver,[]),[]);
assert.deepEqual(A.toJS(receiver),{items:[10,20,30],count:new A.Counter(7)});
// Independent blocked histories require both identities, without an ordering promise.
const other=A.change(A.init({actor:"bb"}),x=>{x.other=41});
const otherChange=A.getLastLocalChange(other);
const later=A.change(other,x=>{x.other=43});
const otherHash=A.getHeads(other)[0];
let blocked=A.init();
[blocked]=A.applyChanges(blocked,[changes[1],A.getLastLocalChange(later)]);
assert.deepEqual(new Set(A.getMissingDeps(blocked,[])),new Set([hashes[0],otherHash]));
[blocked]=A.applyChanges(blocked,[changes[0]]);
assert.deepEqual(new Set(A.getMissingDeps(blocked,[])),new Set([otherHash]));
[blocked]=A.applyChanges(blocked,[otherChange]);
assert.deepEqual(A.getMissingDeps(blocked,[]),[]);
assert.deepEqual(A.toJS(blocked),{items:[10,20],count:new A.Counter(3),other:43});
''')


def test_invalid_changes_and_inconsistent_groups_are_refused():
    check_javascript(EXCHANGE_CHAIN + '''
const {changes}=exchangeChain();
for (const invalid of [new Uint8Array([1,2,3,4]),changes[0].slice(0,12)]) {
  const original=A.from({kept:61});
  assert.throws(()=>A.applyChanges(original,[invalid]),RangeError);
  assert.deepEqual(A.toJS(original),{kept:61});
  const [valid]=A.applyChanges(A.clone(original),[changes[0]]);
  assert.deepEqual(A.toJS(valid),{kept:61,items:[10],count:new A.Counter(0)});
}
''')
    check_exchange_batch()
