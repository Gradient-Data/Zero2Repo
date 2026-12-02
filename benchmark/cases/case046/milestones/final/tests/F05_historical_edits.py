# feature: F05
"""Acceptance checks for editing a selected historical revision."""
from F01_helpers import check_javascript
from F03_helpers import CONCURRENT_HISTORY
from F05_helpers import check_historical_native


def test_historical_scope_and_read_your_writes():
    check_javascript('''
let doc=A.from({n:12,items:[10,20]});
const past=A.getHeads(doc);
doc=A.change(doc,x=>{x.n=90; x.items[0]=80; x.latest=71});
const oldHistory=new Set(A.getAllChanges(doc).map(c=>A.decodeChange(c).hash));
const result=A.changeAt(doc,past,x=>{
  assertNumeric(x.n,12); assertNumeric(x.items[0],10);
  assert.equal(x.latest,undefined);
  x.n=31; x.items[0]=41;
  assertNumeric(x.n,31); assertNumeric(x.items[0],41);
  x.derived=x.n+x.items[0];
});
const d=result.newDoc;
assertNumeric(d.derived,72); assertNumeric(d.latest,71);
assert.deepEqual(new Set(Object.values(A.getConflicts(d,'n'))),new Set([31,90]));
assert.deepEqual(new Set(Object.values(A.getConflicts(d.items,0))),new Set([41,80]));
assertNumeric(d.items[1],20);
const history=new Set(A.getAllChanges(d).map(c=>A.decodeChange(c).hash));
assert.equal(history.size,oldHistory.size+1);
for(const h of oldHistory) assert.ok(history.has(h));
assert.deepEqual(A.toJS(A.view(d,past)),{n:12,items:[10,20]});
''')
    check_historical_native("scope")


def test_branch_revision_separate_from_combined_revision():
    check_javascript(CONCURRENT_HISTORY + '''
const {joined,root,l,r}=concurrentHistory();
let {newDoc,newHeads}=A.changeAt(joined,[l],x=>{x.branch=44});
assert.ok(Array.isArray(newHeads)); assert.equal(newHeads.length,1);
assert.ok(![root,l,r].includes(newHeads[0]));
assert.deepEqual(new Set(A.getHeads(newDoc)),new Set([r,...newHeads]));
assert.deepEqual(A.toJS(A.view(newDoc,newHeads)),{root:11,left:22,branch:44});
assert.deepEqual(A.toJS(newDoc),{root:11,left:22,right:33,branch:44});
// Editing the combined scope now supersedes both previously concurrent heads.
const combined=A.getHeads(newDoc);
const next=A.changeAt(newDoc,combined,x=>{x.final=55});
assert.deepEqual(new Set(A.getHeads(next.newDoc)),new Set(next.newHeads));
assert.equal(next.newHeads.length,1);
assert.deepEqual(A.toJS(A.view(next.newDoc,next.newHeads)),
  {root:11,left:22,right:33,branch:44,final:55});
''')
    check_historical_native("branch")


def test_operation_free_historical_edit_preserves_revision():
    check_javascript(CONCURRENT_HISTORY + '''
const {joined,root,l}=concurrentHistory();
let doc=joined;
const heads=new Set(A.getHeads(doc));
const history=new Set(A.getAllChanges(doc).map(c=>A.decodeChange(c).hash));
for(const scope of [[root],[l],A.getHeads(doc)]) {
  const result=A.changeAt(doc,scope,x=>{assertNumeric(x.root,11)});
  assert.equal(result.newHeads,null);
  doc=result.newDoc;
  assert.deepEqual(new Set(A.getHeads(doc)),heads);
  assert.deepEqual(new Set(A.getAllChanges(doc).map(c=>A.decodeChange(c).hash)),history);
  assert.deepEqual(A.toJS(doc),{root:11,left:22,right:33});
}
const empty=A.changeAt(A.init(),[],()=>{});
assert.equal(empty.newHeads,null); assert.deepEqual(A.getHeads(empty.newDoc),[]);
assert.deepEqual(A.toJS(empty.newDoc),{});
''')
    check_historical_native("noop")
