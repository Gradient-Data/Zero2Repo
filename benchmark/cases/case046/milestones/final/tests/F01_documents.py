# feature: F01
from F01_helpers import check_javascript, check_native


def test_document_collections():
    check_native("collections")
    check_javascript('''
const empty = A.init();
assert.deepEqual(Object.keys(empty), []);
const tail = Array.from({length: 9}, (_,i) => ({position: i*17-5, values: [i,false,null]}));
const data = {nested: {rows: [false, {label: "hello"}, [], ...tail]}, text: "editable"};
const doc = A.from(data);
assert.deepEqual(A.toJS(doc), data);
assert.equal(doc.nested.rows[1].label, "hello");
assert.equal(doc.nested.rows.length, data.nested.rows.length);
for (let i=0; i<tail.length; i++) {
  assert.equal(doc.nested.rows[i+3].position, tail[i].position);
  assert.deepEqual([...doc.nested.rows[i+3].values], tail[i].values);
}
''')


def test_typed_scalars_and_absence():
    check_native("scalars")
    check_javascript('''
const doc = A.change(A.init(), d => {
  d.nil = null; d.yes = true; d.no = false;
  d.raw = new A.ImmutableString("fixed");
  d.bytes = new Uint8Array([0,255,17]);
  d.counter = new A.Counter(-7); d.date = new Date(-1234567890123);
});
assert.equal(doc.nil, null); assert.equal(doc.missing, undefined);
assert.equal(doc.yes, true); assert.equal(doc.no, false);
assert.equal(A.isImmutableString(doc.raw), true); assert.equal(doc.raw.toString(), "fixed");
assert.ok(doc.bytes instanceof Uint8Array);
assert.deepEqual(Array.from(doc.bytes), [0,255,17]);
assert.equal(doc.counter instanceof A.Counter, true); assert.equal(doc.counter.value, -7);
assert.equal(doc.date instanceof Date, true); assert.equal(doc.date.getTime(), -1234567890123);
''')


def test_enumeration_identity_and_ancestry():
    check_native("enumeration")
    check_javascript('''
const d = A.from({z: 3, a: {values: [12, 4, 9]}});
assert.deepEqual(Object.keys(d).sort(), ["a", "z"]);
assert.deepEqual(Object.entries(d.a), [["values", [12,4,9]]]);
assert.deepEqual([...d.a.values], [12,4,9]);
assert.equal(d.a.values.length, 3);
''')


def test_native_ranges():
    check_native("ranges")


def test_exact_integers_and_special_floats():
    check_javascript('''
const values = {min: -9223372036854775808n, max: 9223372036854775807n,
  unsigned: 18446744073709551615n, overSigned: 9223372036854775808n,
  finite: -37.125, positive: Infinity, negative: -Infinity, nan: NaN};
for (const doc of [A.from(values), A.change(A.init(), d => Object.assign(d,values))]) {
  for (const [key,value] of Object.entries(values)) {
    assertNumeric(doc[key], value);
  }
}
for (const v of [-9223372036854775809n, 18446744073709551616n]) {
  assert.throws(() => A.from({v}), RangeError);
  assert.throws(() => A.change(A.init(),d => {d.v=v}), RangeError);
}
''')


def test_unsupported_values_and_object_reuse():
    check_javascript('''
const live = A.change(A.from({ok: 16, map: {x: 1}, list: [2]}),d => { d.ok = 17 });
assert.equal(live.ok, 17);
for (const value of [undefined, () => 1, Symbol("bad"), new Set([1]), /bad/]) {
  const candidate = A.clone(live);
  assert.throws(() => A.change(candidate,d => { d.bad = value }), RangeError);
}
for (const value of [{deep: {bad: undefined}}, [1, undefined]]) {
  assert.throws(() => A.from({value}), RangeError);
  const candidate = A.clone(live);
  assert.throws(() => A.change(candidate,d => { d.bad = value }), RangeError);
}
for (const key of ["map", "list"]) {
  for (const nested of [false, true]) {
    const candidate = A.clone(live);
    assert.throws(() => A.change(candidate,d => {
      d.copy = nested ? {inside: [d[key]]} : d[key];
    }), RangeError);
  }
}
''')


def test_string_and_numeric_assignment_choices():
    check_javascript('''
const d = A.change(A.init(), d => {
  d.text = "edit me"; d.raw = new A.ImmutableString("keep me");
  d.negative = -23; d.zero = 0; d.large = 2**60;
  d.fraction = 6.25; d.inf = Infinity; d.ninf = -Infinity; d.nan = NaN;
  d.signed = new A.Int(12); d.unsigned = new A.Uint(12); d.float = new A.Float64(12);
});
assert.equal(d.text, "edit me");
assert.equal(A.isImmutableString(d.raw), true); assert.equal(d.raw.toString(), "keep me");
const backend = A.getBackend(d);
for (const [key,type,value] of [["negative","int",-23],["zero","int",0],
  ["large","int",2**60],["fraction","f64",6.25],["inf","f64",Infinity],
  ["ninf","f64",-Infinity],["nan","f64",NaN],["signed","int",12],["unsigned","uint",12],["float","f64",12],
  ["raw","str","keep me"]]) {
  const result = backend.getWithType("_root",key);
  assert.equal(result[0],type);
  if(type==='f64') { assert.equal(typeof result[1],'number'); assert.equal(result[1],value); }
  else assertNumeric(result[1],value);
}
assert.equal(backend.getWithType("_root","text")[0], "text");
const edited = A.change(d, d => A.splice(d,["text"],5,2,"you"));
assert.equal(edited.text,"edit you");
assert.equal(edited.raw.toString(),"keep me");
''')


    check_javascript('''
const doc=A.change(A.init(),d=>{
 d.nested={negative:-23,zero:0,large:2**60,signed:new A.Int(12),
  unsigned:new A.Uint(12),float:new A.Float64(12),
  rows:[new A.Int(-73),new A.Uint(91),new A.Float64(13.625)]};
});
for(const key of ['signed','unsigned','float']) assertNumeric(doc.nested[key],12);
for(const [i,value] of [-73,91,13.625].entries()) assertNumeric(doc.nested.rows[i],value);
const backend=A.getBackend(doc),map=A.getObjectId(doc.nested),rows=A.getObjectId(doc.nested.rows);
for(const [key,type,value] of [['negative','int',-23],['zero','int',0],['large','int',2**60],
 ['signed','int',12],['unsigned','uint',12],['float','f64',12]]) {
 const read=backend.getWithType(map,key);assert.equal(read[0],type);
 if(type==='f64') {assert.equal(typeof read[1],'number');assert.equal(read[1],value);}
 else assertNumeric(read[1],value);
}
for(const [i,type,value] of [[0,'int',-73],[1,'uint',91],[2,'f64',13.625]]) {
 const read=backend.getWithType(rows,i);assert.equal(read[0],type);
 if(type==='f64') {assert.equal(typeof read[1],'number');assert.equal(read[1],value);}
 else assertNumeric(read[1],value);
}
''')


def test_explicit_numeric_domains():
    check_javascript('''
for (const [Choice,type,values] of [
  [A.Int,"int",[-9007199254740991,0,9007199254740991]],
  [A.Uint,"uint",[0,9007199254740991]],
  [A.Float64,"f64",[-15.25,0,72,Infinity,-Infinity]]]) {
  for (const value of values) {
    const d = A.change(A.init(),d => { d.value = new Choice(value) });
    assertNumeric(d.value,value);
    const read = A.getBackend(d).getWithType("_root","value");
    assert.equal(read[0],type);
    if(type==='f64') { assert.equal(typeof read[1],'number'); assert.equal(read[1],value); }
    else assertNumeric(read[1],value);
  }
}
for (const [Choice,values] of [
  [A.Int,[-9007199254740992,9007199254740992,0.5,Infinity,-Infinity,NaN,"4"]],
  [A.Uint,[-1,9007199254740992,0.5,Infinity,-Infinity,NaN,"4"]]]) {
  for (const value of values) {
    assert.throws(() => A.change(A.init(),d => {d.value = new Choice(value)}),RangeError);
  }
}
''')


def test_detached_mutable_data():
    check_javascript('''
for (const freeze of [false,true]) {
  const data = {map:{flag:true, list:[{value:8},12]}, rows:[1,2]};
  const source = A.from(data,{freeze});
  const detached = A.toJS(source);
  assert.deepEqual(detached,data);
  detached.map.flag = false; detached.map.list[0].value = 99;
  detached.map.list.push(7); detached.rows.splice(0,1); detached.extra = {};
  assert.equal(detached.map.flag,false); assert.equal(detached.map.list[0].value,99);
  assert.deepEqual(detached.map.list,[{value:99},12,7]); assert.deepEqual(detached.rows,[2]);
  assert.deepEqual(A.toJS(source), data);
}
''')


def test_reserved_prototype_key():
    check_javascript('''
const live = A.change(A.from({safe: {x: 1}}),d => { d.constructor = 7 });
assert.equal(live.safe.x,1); assert.equal(live.constructor,7);
const prototype = Object.getPrototypeOf(live);
for (const value of [false, {polluted: true}]) {
  const candidate = A.clone(live);
  assert.throws(() => A.change(candidate,d => {d["__proto__"] = value}),RangeError);
}
for (const value of [{["__proto__"]: false}, {deep:[{["__proto__"]:{polluted:true}}]}]) {
  assert.throws(() => A.from(value),RangeError);
  const candidate = A.clone(live);
  assert.throws(() => A.change(candidate,d => {d.nested = value}),RangeError);
}
assert.equal(Object.getPrototypeOf(live),prototype);
assert.equal(Object.hasOwn(Object.prototype,"polluted"),false);
assert.deepEqual(A.toJS(live),{safe:{x:1},constructor:7});
''')
