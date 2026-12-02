# feature: F06
from F01_helpers import check_javascript
from F06_helpers import check_counter_native


def test_counter_initialization_and_local_adjustments():
    check_javascript('''
let d=A.from({zero:new A.Counter(),count:new A.Counter(-12),items:[new A.Counter(35)]});
assert.equal(d.zero.value,0); assert.equal(d.count.value,-12); assert.equal(d.items[0].value,35);
d=A.change(d,x=>{x.count.increment(19); x.items[0].decrement(8)});
assert.equal(d.count.value,7); assert.equal(d.items[0].value,27);
d=A.change(d,x=>{x.zero.increment(); x.items[0].increment()});
assert.equal(d.zero.value,1); assert.equal(d.items[0].value,28);
d=A.change(d,x=>{x.count.decrement(); x.items[0].decrement()});
assert.equal(d.count.value,6); assert.equal(d.items[0].value,27);
d=A.change(d,x=>{x.count.decrement(10); x.items[0].increment(-40)});
assert.equal(d.count.value,-4); assert.equal(d.items[0].value,-13);
''')
    check_counter_native("local")


def test_concurrent_adjustments_are_additive_and_idempotent():
    check_counter_native("concurrent")
    check_javascript('''
const base=A.from({n:new A.Counter(41),items:[new A.Counter(-23)]});
const deltas=[[13,-7],[-29,11],[5,-17]];
const branches=deltas.map(([map,list])=>A.change(A.clone(base),x=>{
  x.n.increment(map); x.items[0].increment(list);
}));
for (const order of [[0,1,2],[2,0,1]]) {
  let joined=A.clone(base);
  for (const index of order) joined=A.merge(joined,branches[index]);
  for(let repeat=0;repeat<3;repeat++) {
    assert.equal(joined.n.value,30); assert.equal(joined.items[0].value,-36);
    joined=A.merge(joined,branches[order[repeat]]);
    [joined]=A.applyChanges(joined,A.getChanges(base,branches[order[repeat]]));
  }
  assert.equal(joined.n.value,30); assert.equal(joined.items[0].value,-36);
}
''')


def test_adjustments_target_observed_assignments():
    check_javascript('''
const base=A.from({n:new A.Counter(10),items:[new A.Counter(-10)]});
let old=A.change(A.clone(base),x=>{x.n.increment(7); x.items[0].decrement(9)});
let replacement=A.change(A.clone(base),x=>{x.n=new A.Counter(100); x.items[0]=new A.Counter(200)});
for (const d of [A.merge(A.clone(old),replacement),A.merge(A.clone(replacement),old)]) {
  assert.equal(d.n.value,100); assert.equal(d.items[0].value,200);
}
// Distinct concurrent assignments retain distinct adjustment targets.
let a=A.change(A.clone(base),x=>{x.n=new A.Counter(30); x.items[0]=new A.Counter(50)});
let b=A.change(A.clone(base),x=>{x.n=new A.Counter(80); x.items[0]=new A.Counter(120)});
a=A.change(a,x=>{x.n.increment(6); x.items[0].decrement(4)});
b=A.change(b,x=>{x.n.decrement(9); x.items[0].increment(13)});
for(const d of [A.merge(A.clone(a),b),A.merge(A.clone(b),a)]) {
  assert.deepEqual(Object.values(A.getConflicts(d,'n')).map(c=>c.value).sort((a,b)=>a-b),[36,71]);
  assert.deepEqual(Object.values(A.getConflicts(d.items,0)).map(c=>c.value).sort((a,b)=>a-b),[46,133]);
}
''')


def test_native_missing_and_mixed_counter_alternatives():
    check_counter_native("missing")


def test_javascript_adjustments_require_editing_context():
    check_javascript('''
let d=A.from({n:new A.Counter(14),items:[new A.Counter(-8)]});
assert.throws(()=>d.n.increment(5),Error);
assert.throws(()=>d.n.decrement(3),Error);
assert.throws(()=>d.items[0].increment(),Error);
assert.throws(()=>d.items[0].decrement(),Error);
assert.equal(d.n.value,14); assert.equal(d.items[0].value,-8);
d=A.change(d,x=>{x.n.increment(5); x.n.decrement(3); x.items[0].increment(4)});
assert.equal(d.n.value,16); assert.equal(d.items[0].value,-4);
''')
