# feature: F04
from F01_helpers import check_javascript
from F03_helpers import CONCURRENT_HISTORY
from F04_helpers import CONFLICT_PAIR, check_inconsistent_history


def test_convergence_union_and_idempotence():
    check_javascript(CONCURRENT_HISTORY + '''
const {joined,root,l,r}=concurrentHistory();
assert.deepEqual(A.toJS(joined),{root:11,left:22,right:33});
const left=A.clone(A.view(joined,[l])), right=A.clone(A.view(joined,[r]));
for (let d of [A.merge(A.clone(left),right),A.merge(A.clone(right),left)]) {
  for (let repeat=0;repeat<3;repeat++) {
    assert.deepEqual(A.toJS(d),{root:11,left:22,right:33});
    assert.deepEqual(new Set(A.getAllChanges(d).map(c=>A.decodeChange(c).hash)),new Set([root,l,r]));
    for (const key of ["root","left","right"]) assert.equal(A.getConflicts(d,key),undefined);
    d=A.merge(d,repeat%2 ? left : right);
  }
}
// Repeated receipt must not duplicate a sequence operation either.
const base=A.from({items:[10]});
let a=A.clone(base), b=A.clone(base);
a=A.change(a,x=>{x.items.push(20)}); b=A.change(b,x=>{x.extra=30});
let d=A.merge(A.clone(a),b);
for (let i=0;i<3;i++) {
  d=A.merge(d,i%2 ? a : b);
  assert.deepEqual(A.toJS(d),{items:[10,20],extra:30});
}
''')


def test_conflict_alternatives_and_timestamp_independent_winners():
    check_javascript(CONFLICT_PAIR + '''
const winners=[];
for (const [lt,rt] of [[100,200],[200,100]]) {
  const {left,right,forward,backward}=conflictPair(lt,rt);
  const observed=[];
  for (const d of [forward,backward]) {
    const map=A.getConflicts(d,"key"), list=A.getConflicts(d.list,0);
    assert.deepEqual(new Set(Object.values(map)),new Set([17,29]));
    assert.deepEqual(new Set(Object.values(list)),new Set([31,43]));
    assert.equal(Object.keys(map).length,2); assert.equal(Object.keys(list).length,2);
    assert.equal(new Set([...Object.keys(map),...Object.keys(list)]).size,4);
    assert.ok(Object.values(map).includes(d.key)); assert.ok(Object.values(list).includes(d.list[0]));
    observed.push([d.key,d.list[0]]);
  }
  assert.deepEqual(observed[0],observed[1]);
  assert.deepEqual(A.getConflicts(forward,"key"),A.getConflicts(backward,"key"));
  assert.deepEqual(A.getConflicts(forward.list,0),A.getConflicts(backward.list,0));
  winners.push(observed[0]);
}
assert.deepEqual(winners[0],winners[1]);
// Alternatives are not limited to a pair. No actor ordering is prescribed.
const base=A.from({key:0,list:[0]},{actor:'10'});
const contributions=[[17,31],[29,43],[53,67],[79,83]];
const branches=contributions.map(([key,item],i)=>A.change(
 A.clone(base,{actor:(32+i).toString(16)}),x=>{x.key=key;x.list[0]=item}));
let stable;
for(const order of [[0,1,2,3],[3,1,0,2]]) {
 let joined=A.clone(base);
 for(const i of order) joined=A.merge(joined,branches[i]);
 const maps=A.getConflicts(joined,'key'),items=A.getConflicts(joined.list,0);
 assert.deepEqual(new Set(Object.values(maps)),new Set(contributions.map(v=>v[0])));
 assert.deepEqual(new Set(Object.values(items)),new Set(contributions.map(v=>v[1])));
 assert.equal(Object.keys(maps).length,4);assert.equal(Object.keys(items).length,4);
 assert.equal(new Set([...Object.keys(maps),...Object.keys(items)]).size,8);
 assert.ok(Object.values(maps).includes(joined.key));
 assert.ok(Object.values(items).includes(joined.list[0]));
 const observed=[joined.key,joined.list[0]];
 if(stable) assert.deepEqual(observed,stable); else stable=observed;
}
''')


def test_observed_assignments_resolve_even_to_visible_winner():
    check_javascript(CONFLICT_PAIR + '''
for (const useWinner of [false,true]) {
  const {forward,right}=conflictPair();
  assert.equal(Object.keys(A.getConflicts(forward,"key")).length,2);
  assert.equal(Object.keys(A.getConflicts(forward.list,0)).length,2);
  const key=useWinner ? forward.key : 59, item=useWinner ? forward.list[0] : 61;
  const resolved=A.change(forward,x=>{x.key=key; x.list[0]=item});
  for (const d of [resolved,A.merge(A.clone(right),resolved)]) {
    assert.equal(d.key,key); assert.equal(d.list[0],item);
    assert.equal(A.getConflicts(d,"key"),undefined);
    assert.equal(A.getConflicts(d.list,0),undefined);
  }
}
''')


def test_distinct_collection_conflicts_and_selected_edits():
    check_javascript('''
const base=A.from({slot:{},rows:[{}],lists:[]});
let a=A.clone(base), b=A.clone(base);
a=A.change(a,x=>{x.slot={left:17}; x.rows[0]={left:31}; x.lists=[11,12]});
b=A.change(b,x=>{x.slot={right:29}; x.rows[0]={right:43}; x.lists=[21,22]});
let d=A.merge(A.clone(a),b);
const before=A.getConflicts(d,"slot"), rowBefore=A.getConflicts(d.rows,0), lists=A.getConflicts(d,"lists");
assert.equal(Object.keys(before).length,2); assert.equal(Object.keys(rowBefore).length,2);
assert.equal(Object.keys(lists).length,2);
assert.deepEqual(new Set(Object.values(before).map(v=>JSON.stringify(v))),new Set(['{"left":17}','{"right":29}']));
assert.deepEqual(new Set(Object.values(rowBefore).map(v=>JSON.stringify(v))),new Set(['{"left":31}','{"right":43}']));
assert.deepEqual(new Set(Object.values(lists).map(v=>JSON.stringify(v))),new Set(['[11,12]','[21,22]']));
const mapId=Object.keys(before).find(id=>before[id].left===17);
const rowId=Object.keys(rowBefore).find(id=>rowBefore[id].left===31);
const listId=Object.keys(lists).find(id=>lists[id][0]===11);
d=A.change(d,x=>{
  A.getConflicts(x,"slot")[mapId].edited=71;
  A.getConflicts(x.rows,0)[rowId].edited=73;
  A.getConflicts(x,"lists")[listId].push(13);
});
for (const [conflicts,old,selected,value] of [
  [A.getConflicts(d,"slot"),before,mapId,71],
  [A.getConflicts(d.rows,0),rowBefore,rowId,73]]) {
  assert.deepEqual(new Set(Object.keys(conflicts)),new Set(Object.keys(old)));
  for (const id of Object.keys(old)) {
    assert.deepEqual({...conflicts[id]},id===selected ? {...old[id],edited:value} : {...old[id]});
  }
}
const after=A.getConflicts(d,"lists");
assert.deepEqual(new Set(Object.keys(after)),new Set(Object.keys(lists)));
for (const id of Object.keys(lists)) assert.deepEqual([...after[id]],id===listId ? [11,12,13] : [21,22]);
''')


def test_concurrent_list_runs_and_deleted_anchors():
    check_javascript('''
const base=A.from({items:[10,20,30]});
let a=A.clone(base), b=A.clone(base);
a=A.change(a,x=>{x.items.splice(1,0,11,12,13)});
b=A.change(b,x=>{x.items.splice(1,0,21,22)});
const first=A.merge(A.clone(a),b), second=A.merge(A.clone(b),a);
const runs=[...first.items].slice(1,-2);
assert.equal(first.items[0],10); assert.deepEqual([...first.items].slice(-2),[20,30]);
assert.ok(JSON.stringify(runs)===JSON.stringify([11,12,13,21,22]) ||
          JSON.stringify(runs)===JSON.stringify([21,22,11,12,13]));
assert.deepEqual([...second.items],[...first.items]);
// Both delete the same anchor; one also inserts immediately after it.
a=A.change(A.clone(base),x=>{x.items.splice(1,1)});
b=A.change(A.clone(base),x=>{x.items.splice(2,0,41,42); x.items.splice(1,1)});
for (const d of [A.merge(A.clone(a),b),A.merge(A.clone(b),a)])
  assert.deepEqual([...d.items],[10,41,42,30]);
// The insertion itself has not observed the other replica's deletion.
a=A.change(A.clone(base),x=>{x.items.splice(1,1)});
b=A.change(A.clone(base),x=>{x.items.splice(2,0,51,52)});
for (const d of [A.merge(A.clone(a),b),A.merge(A.clone(b),a)])
  assert.deepEqual([...d.items],[10,51,52,30]);
''')


def test_assignment_delete_races_and_deleted_containment():
    check_javascript('''
const base=A.from({key:7,items:[10,20,30],parent:{child:{n:1}},containers:[{n:2}]});
let assigned=A.clone(base), deleted=A.clone(base);
assigned=A.change(assigned,x=>{x.key=17; x.items[1]=29; x.parent.child.n=41; x.containers[0].n=43});
deleted=A.change(deleted,x=>{delete x.key; x.items.splice(1,1); delete x.parent; x.containers.splice(0,1)});
for (const d of [A.merge(A.clone(assigned),deleted),A.merge(A.clone(deleted),assigned)]) {
  assert.deepEqual(A.toJS(d),{key:17,items:[10,29,30],containers:[]});
}
''')


def test_inconsistent_actor_sequence_is_refused():
    check_inconsistent_history()
