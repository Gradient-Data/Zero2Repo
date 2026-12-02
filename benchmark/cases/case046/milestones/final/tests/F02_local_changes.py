# feature: F02
from F01_helpers import check_javascript
from F02_helpers import check_local_native


def test_grouped_edits_read_their_writes():
    check_local_native("group")
    check_javascript('''
let d = A.from({remove: 1, map: {old: 2}, list: [3,4,5]});
const count = A.getAllChanges(d).length;
d = A.change(d, x => {
  x.n = 7; x.n = x.n + 6; delete x.remove;
  x.list.splice(1,0,x.n); x.list[0] = x.list[1] + 1; x.list.splice(2,1);
  assert.deepEqual([...x.list],[14,13,5]);
  x.map = {fresh: x.n};
  assert.equal(x.map.old,undefined); assert.equal(x.map.fresh,13);
});
assert.deepEqual(A.toJS(d),{n:13,map:{fresh:13},list:[14,13,5]});
assert.equal(A.getAllChanges(d).length,count+1);
''')


def test_delete_absent_map_entry():
    check_local_native("absent")
    check_javascript('''
let d = A.from({keep:17, map:{leaf:8}});
d = A.change(d,x => { delete x.missing; delete x.map.missing; });
assert.deepEqual(A.toJS(d),{keep:17,map:{leaf:8}});
''')


def test_list_positions_and_identity():
    check_local_native("positions")
    check_javascript('''
let d = A.from({items:[10,{leaf:20},30]});
const id = A.getObjectId(d.items[1]);
d = A.change(d,x => { x.items.splice(0,1); x.items[1]=40; x.items[x.items.length]=50; });
assert.deepEqual(A.toJS(d).items,[{leaf:20},40,50]);
assert.equal(A.getObjectId(d.items[0]),id);
assert.throws(() => A.change(d,x => {x.items[x.items.length+1]=60}),RangeError);
assert.deepEqual(A.toJS(d).items,[{leaf:20},40,50]);
''')


def test_rollback_and_callback_error():
    check_local_native("rollback")
    check_javascript('''
let d = A.from({n:5, list:[1,2], map:{keep:8}});
const history = A.getAllChanges(d).map(c => A.decodeChange(c).hash);
const failure = new Error("caller failure");
assert.throws(() => A.change(d,x => {
  x.n=90; x.list.splice(0,1,9,8); delete x.map.keep; x.newMap={x:4}; throw failure;
}),e => e === failure);
assert.deepEqual(A.toJS(d),{n:5,list:[1,2],map:{keep:8}});
assert.deepEqual(A.getAllChanges(d).map(c => A.decodeChange(c).hash),history);
d = A.change(d,x => {x.n=6}); assert.equal(d.n,6);
''')


def test_noop_and_explicit_empty_events():
    check_local_native("noop")
    check_javascript('''
let d = A.from({n:5, flag:true, nil:null, raw:new A.ImmutableString("same")});
const history = A.getAllChanges(d).map(c => A.decodeChange(c).hash);
d = A.change(d,() => {});
d = A.change(d,x => { x.n=5; x.flag=true; x.nil=null; x.raw=new A.ImmutableString("same"); });
assert.deepEqual(A.getAllChanges(d).map(c => A.decodeChange(c).hash),history);
const before = A.toJS(d);
d = A.emptyChange(d);
const after = A.getAllChanges(d).map(c => A.decodeChange(c).hash);
assert.deepEqual(after.slice(0,-1),history); assert.equal(after.length,history.length+1);
assert.equal(history.includes(after.at(-1)),false); assert.deepEqual(A.toJS(d),before);
''')


def test_actor_and_author_associations():
    check_local_native("actors")
    check_javascript('''
const generated = [A.init(),A.init()];
for (const d of generated) { assert.equal(typeof A.getActorId(d),'string'); assert.ok(A.getActorId(d).length>0); }
assert.notEqual(A.getActorId(generated[0]),A.getActorId(generated[1]));
const plain = A.from({n:1},{actor:"aabb"});
assert.equal(A.getActorId(plain),"aabb"); assert.equal(A.getAuthor(plain),undefined);
assert.equal(A.getAuthorForActor(plain,"aabb"),undefined); assert.deepEqual(A.getAuthors(plain),[]);
const authored = A.from({n:2},{author:"112233"});
const authoredActor = A.getActorId(authored);
assert.equal(typeof authoredActor,"string"); assert.ok(authoredActor.length>0); assert.equal(A.getAuthor(authored),"112233");
assert.deepEqual(A.getAuthors(authored),["112233"]);
assert.equal(A.getAuthorForActor(authored,authoredActor),"112233");
assert.deepEqual(A.getActorsForAuthor(authored,"112233"),[authoredActor]);
''')


def test_native_author_switching():
    check_local_native("authors")


def test_messages_and_timestamps():
    check_local_native("metadata")
    check_javascript('''
for (const empty of [false,true]) {
  for (const opts of [{message:"dated",time:1234567},{message:"suppressed",time:undefined},{message:"current"}]) {
    const before = Math.floor(Date.now()/1000);
    const d = empty ? A.emptyChange(A.init(),opts) : A.change(A.init(),opts,x => {x.n=8});
    const after = Math.floor(Date.now()/1000);
    const c = A.decodeChange(A.getLastLocalChange(d));
    assert.equal(c.message,opts.message); assert.equal(Number.isInteger(c.time),true);
    if (opts.message === "current") { assert.ok(c.time>=before && c.time<=after); }
    else { assert.equal(c.time,opts.time === undefined ? 0 : opts.time); }
  }
}
''')


def test_invalid_editing_contexts_and_frozen_snapshots():
    check_javascript('''
let d = A.from({map:{n:1},list:[2,3]});
assert.throws(() => A.change(d.map,x => {x.n=4}),RangeError);
assert.throws(() => A.change(d,x => {A.change(x,y => {y.n=5})}),RangeError);
const next = A.change(d,x => {x.map.n=6}); assert.equal(next.map.n,6);
assert.throws(() => A.change(d,x => {x.map.n=7}),RangeError);
const frozen = A.from({map:{n:1},list:[2,3]},{freeze:true});
// Protection may throw or silently prevent the attempted direct write.
for (const attempt of [() => {frozen.map.n=90}, () => {delete frozen.map.n},
  () => {frozen.list[0]=90}, () => {frozen.list.push(90)}, () => {frozen.extra=90}]) {
  try { attempt(); } catch (_) { /* refusal is allowed; inspect state below */ }
}
assert.deepEqual(frozen.map,{n:1}); assert.deepEqual(frozen.list,[2,3]);
assert.equal(frozen.extra,undefined);
assert.deepEqual(A.toJS(frozen),{map:{n:1},list:[2,3]});
const updated = A.change(frozen,x => {x.map.n=7; x.list.push(4)});
assert.deepEqual(A.toJS(updated),{map:{n:7},list:[2,3,4]});
''')


def test_preceding_snapshots_remain_readable():
    check_javascript('''
const first = A.from({map:{n:1},list:[{n:2},3]});
const second = A.change(first,x => {x.map.n=4; x.list[0].n=5; x.list.push(6)});
const third = A.change(second,x => {x.map={replacement:true}; x.list.splice(0,1)});
assert.deepEqual(A.toJS(first),{map:{n:1},list:[{n:2},3]});
assert.deepEqual(A.toJS(second),{map:{n:4},list:[{n:5},3,6]});
assert.deepEqual(A.toJS(third),{map:{replacement:true},list:[3,6]});
assert.equal(first.map.n,1); assert.equal(second.list[0].n,5);
''')


def test_native_invalid_collection_mutations():
    check_local_native("invalid")
