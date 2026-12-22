# feature: F18
from F00_probes import write_rust_probe, run_probe
"""Anonymization observations through public document and change APIs."""
from F01_helpers import check_javascript
from _helpers import run_javascript, run_native
from functools import lru_cache
from pathlib import Path
import tempfile


ANON_JS = r'''
// Explicit Unicode 16 White_Space property, independent of JS trim/\s.
const white=new Set([9,10,11,12,13,32,133,160,5760,
 8192,8193,8194,8195,8196,8197,8198,8199,8200,8201,8202,8232,8233,8239,8287,12288]);
const content='AzéΩ中🦀'+[...white].map(c=>String.fromCodePoint(c)).join('')+
 Array.from({length:32},(_,i)=>String.fromCodePoint(i)).join('')+'\x7fZ';
function integerPayload(value) {
 assert.ok(typeof value==='bigint' || (typeof value==='number' && Number.isInteger(value)));
 return BigInt(value);
}
function chars(before,after,retain) {
 assert.equal(Buffer.byteLength(after,'utf8'),Buffer.byteLength(before,'utf8'));
 assert.equal(after.length,before.length); // UTF-16 code units
 const a=Array.from(before),b=Array.from(after); assert.equal(b.length,a.length);
 a.forEach((c,i)=>{
  const cp=c.codePointAt(0);
  if(retain && (white.has(cp)||cp<32||cp===127)) assert.equal(b[i],c);
  else assert.notEqual(b[i],c);
 });
}
function fixture() {
 let d=A.init({actor:'aabbcc'});
 d=A.change(d,{message:content,time:1700123456},x=>{
  x.vault={repeat:new A.ImmutableString(content), '':new A.ImmutableString(''), 'éΩ中🦀':new Uint8Array()};
  x.rows=[new A.Int(-73),new A.Uint(91),new A.Float64(13.625),
   new A.Counter(19),new Date(1700123456000),null,true,false,new Uint8Array([0,255,31,74])];
  x.prose='Private 🦀 text';
  A.mark(x,['prose'],{start:0,end:7,expand:'none'},'repeat','classified');
  A.mark(x,['prose'],{start:8,end:10,expand:'none'},'other','sensitive');
  x.secret=new A.ImmutableString('transient hidden payload');
  x.secret=new A.ImmutableString('overwritten hidden payload');
  delete x.secret;
 });
 const first=A.getHeads(d);
 let branch=A.clone(d,{actor:'ddeeff'});
 d=A.change(d,{message:'Second message',time:1700123457},x=>{
  x.vault.repeat=new A.ImmutableString('Replacement Ω'); x.rows[3].increment(7);
  x.rows.splice(1,1); x.rows.push(new A.ImmutableString('Last'));
 });
 branch=A.change(branch,{message:'Branch message',time:1700123458},x=>{
  x.vault.other=new A.ImmutableString('Branch secret');
 });
 d=A.merge(d,branch);
 return {d,first};
}
const changes=d=>A.getAllChanges(d).map(c=>A.decodeChange(c));
// Snapshot only published semantic fields, independent of saved encoding and
// history enumeration order. Include overwritten/deleted edits and metadata.
function sourceState(d) {
 const committed=changes(d).map(c=>({
  hash:c.hash,actor:c.actor,seq:c.seq,startOp:c.startOp,time:c.time,message:c.message,
  deps:c.deps.slice().sort(),
  ops:c.ops.map(o=>({action:o.action,datatype:o.datatype,insert:o.insert,
                    key:o.key,name:o.name,value:o.value instanceof Uint8Array || Array.isArray(o.value) ? o.value.slice() : o.value}))
 })).sort((a,b)=>a.hash.localeCompare(b.hash));
 return {visible:A.toJS(d),committed};
}
// Match changes by stable diagnostic coordinates, not enumeration order.
function pairs(source,anon) {
 const s=changes(source),a=changes(anon); assert.equal(a.length,s.length);
 return s.map(c=>{
  const matches=a.filter(v=>v.seq===c.seq&&v.startOp===c.startOp&&v.ops.length===c.ops.length);
  assert.equal(matches.length,1); return [c,matches[0]];
 });
}
function names(ps) {
 const map=new Map(),reverse=new Map();
 function add(k,v) {
  if(map.has(k)) assert.equal(map.get(k),v);
  if(reverse.has(v)) assert.equal(reverse.get(v),k);
  map.set(k,v);reverse.set(v,k);
 }
 for(const [s,a] of ps) s.ops.forEach((o,i)=>{
  if(typeof o.key==='string') add(o.key,a.ops[i].key);
  if(o.action==='markBegin') add(o.name,a.ops[i].name);
 });
 return map;
}
function shape(s,a,n) {
 if(s===null) {assert.equal(a,null);return;}
 if(s instanceof Uint8Array) {assert.ok(a instanceof Uint8Array);assert.equal(a.length,s.length);return;}
 if(s instanceof Date) {assert.ok(a instanceof Date);return;}
 if(s instanceof A.Counter) {assert.ok(a instanceof A.Counter);return;}
 if(s instanceof A.ImmutableString) {assert.ok(a instanceof A.ImmutableString);return;}
 if(Array.isArray(s)) {assert.ok(Array.isArray(a));assert.equal(a.length,s.length);s.forEach((v,i)=>shape(v,a[i],n));return;}
 if(typeof s==='number' || typeof s==='bigint') {
  assert.ok(typeof a==='number' || typeof a==='bigint');return;
 }
 assert.equal(typeof a,typeof s);
 if(typeof s==='object') {
  assert.deepEqual(Object.keys(a).sort(),Object.keys(s).map(k=>n.get(k)).sort());
  for(const k of Object.keys(s)) shape(s[k],a[n.get(k)],n);
 }
}
function history(source,anon) {
 const ps=pairs(source,anon),n=names(ps),hashes=new Map(ps.map(([s,a])=>[s.hash,a.hash]));
 for(const [s,a] of ps) {
  assert.deepEqual(a.deps.slice().sort(),s.deps.map(h=>hashes.get(h)).sort());
  assert.equal(a.ops.length,s.ops.length);
  s.ops.forEach((o,i)=>{
   assert.equal(a.ops[i].action,o.action);
   assert.equal(a.ops[i].datatype,o.datatype);
   assert.equal(a.ops[i].insert,o.insert);
  });
  shape(A.view(source,[s.hash]),A.view(anon,[a.hash]),n);
 }
 shape(source,anon,n);
 return ps;
}
function payloads(source,anon) {
 const ps=pairs(source,anon),n=names(ps);
 for(const [k,v] of n) {if(k) assert.notEqual(v,k);else assert.equal(v,'');}
 for(const [s,a] of ps) {
  assert.notEqual(a.actor,s.actor);
  s.ops.forEach((o,i)=>{
   const v=a.ops[i];
   if(!Object.hasOwn(o,'value')) return;
   if(o.value===null) assert.equal(v.value,null);
   else if(typeof o.value==='boolean') assert.equal(typeof v.value,'boolean');
   else if(typeof o.value==='string') chars(o.value,v.value,true);
   else if(o.value instanceof Uint8Array || Array.isArray(o.value)) {
    assert.ok(v.value instanceof Uint8Array || Array.isArray(v.value));
    const original=Array.from(o.value),replaced=Array.from(v.value);
    for(const bytes of [original,replaced])
     for(const byte of bytes) assert.ok(Number.isInteger(byte) && byte>=0 && byte<=255);
    assert.equal(replaced.length,original.length);
    if(original.length) assert.notDeepEqual(replaced,original);
   } else if(o.action==='inc') {
    assert.notEqual(integerPayload(v.value),integerPayload(o.value));
   } else if(typeof o.value==='number' || typeof o.value==='bigint') {
    assert.ok(typeof v.value==='number' || typeof v.value==='bigint');
    if(typeof o.value===typeof v.value) assert.notEqual(v.value,o.value);
    else {
     const number=typeof o.value==='number'?o.value:v.value;
     const integer=typeof o.value==='bigint'?o.value:v.value;
     if(Number.isInteger(number)) assert.notEqual(BigInt(number),integer);
    }
   } else {assert.equal(typeof v.value,typeof o.value);assert.notEqual(v.value,o.value);}
  });
 }
 // Replaced and deleted states are observed by historical reads as well.
 for(const [s,a] of ps) {
  const old=A.view(source,[s.hash]),redacted=A.view(anon,[a.hash]);
  if(old.vault?.repeat) assert.notEqual(String(redacted[n.get('vault')][n.get('repeat')]),String(old.vault.repeat));
 }
}
'''


def check_anonymization_js(body):
    check_javascript(ANON_JS + body)


def anonymization_bytes():
    result = run_javascript(['node'], "import * as A from './javascript/dist/mjs/entrypoints/fullfat_node.js';\nimport assert from 'node:assert/strict';\n" + ANON_JS + "console.log(JSON.stringify(Array.from(A.save(fixture().d))));")
    assert result.returncode == 0, result.text('stderr')
    return bytes(result.json())


@lru_cache(maxsize=1)
def anonymization_native_executable():
    deps = Path.cwd() / 'rust/target/debug/deps'
    libraries = list(deps.glob('libquorvella-*.rlib'))
    assert len(libraries) == 1, libraries
    directory = Path(tempfile.mkdtemp(prefix='F18-native-'))
    source = directory / 'probe.rs'
    write_rust_probe(source, NATIVE_ANON)
    executable = directory / 'probe'
    result = run_native(['rustc', '--edition=2021', str(source), '--extern',
        f'quorvella={libraries[0]}', '-L', f'dependency={deps}', '-o', str(executable)], timeout=120)
    assert result.returncode == 0, result.text('stderr')
    return executable


NATIVE_ANON = r'''
use quorvella::{Quorvella,AutoCommit,ReadDoc,ScalarValue as S,ROOT,Change};
use quorvella::transaction::Transactable;
fn main() {
 let mut d=AutoCommit::new();
 for (i,s) in [S::Int(-73),S::Uint(91),S::F64(13.625),S::Counter(19.into()),
  S::Timestamp(1700123456),S::Null,S::Boolean(true),S::Bytes(vec![0,255,31])].into_iter().enumerate() {
  d.put(ROOT,format!("scalar{i}"),s).unwrap();
 }
 d.commit();
 let mut expanded=d.get_changes(&[])[0].decode();
 expanded.extra_bytes=vec![0,255,13,74,91]; expanded.time=1700123456;
 let c=Change::from(expanded); let mut source=Quorvella::new(); source.apply_changes([c]).unwrap();
 let before_heads=source.get_heads();
 let mut before=source.get_changes(&[]).iter().map(|c|(c.hash(),c.decode())).collect::<Vec<_>>();
 before.sort_by_key(|(hash,_)|*hash);
 let before_values=(0..8).map(|i|source.get(ROOT,format!("scalar{i}")).unwrap().map(|(v,id)|(v.to_scalar().unwrap().clone(),id))).collect::<Vec<_>>();
 let anon=quorvella::anonymize::anonymize(&source).unwrap();
 let loaded=Quorvella::load(&anon.save()).unwrap();
 let s=source.get_changes(&[]); let a=loaded.get_changes(&[]);
 assert_eq!(s.len(),a.len());
 let mut after=source.get_changes(&[]).iter().map(|c|(c.hash(),c.decode())).collect::<Vec<_>>();
 after.sort_by_key(|(hash,_)|*hash);
 assert_eq!(after.len(),before.len());
 for ((bh,b),(ah,a)) in before.iter().zip(after.iter()) {
  assert_eq!(ah,bh); assert_eq!(a.actor_id,b.actor_id); assert_eq!(a.seq,b.seq);
  assert_eq!(a.start_op,b.start_op); assert_eq!(a.time,b.time);
  assert_eq!(a.message,b.message); assert_eq!(a.extra_bytes,b.extra_bytes);
  assert_eq!(a.author,b.author); assert_eq!(a.operations.len(),b.operations.len());
  for (old,new) in b.operations.iter().zip(a.operations.iter()) {
   match (&old.action,&new.action) {
    (quorvella::legacy::OpType::Put(x),quorvella::legacy::OpType::Put(y))=>assert_eq!(x,y),
    _=>panic!("source scalar assignment changed")
   }
  }
  let mut bd=b.deps.clone(); let mut ad=a.deps.clone(); bd.sort(); ad.sort();
  assert_eq!(ad,bd);
 }
 let mut after_heads=source.get_heads(); let mut before_heads=before_heads;
 before_heads.sort(); after_heads.sort(); assert_eq!(after_heads,before_heads);
 let after_values=(0..8).map(|i|source.get(ROOT,format!("scalar{i}")).unwrap().map(|(v,id)|(v.to_scalar().unwrap().clone(),id))).collect::<Vec<_>>();
 assert_eq!(after_values,before_values);
 for (s,a) in s.iter().zip(a.iter()) {
  assert_eq!(s.len(),a.len()); assert_eq!(s.deps().len(),a.deps().len());
  if std::env::args().nth(1).as_deref()!=Some("shape") {
   assert_ne!(s.timestamp(),a.timestamp());
   assert_ne!(s.extra_bytes(),a.extra_bytes());
  }
  let se=s.decode(); let ae=a.decode();
  for (o,v) in se.operations.iter().zip(ae.operations.iter()) {
   assert_eq!(std::mem::discriminant(&o.action),std::mem::discriminant(&v.action));
   if let (quorvella::legacy::OpType::Put(x),quorvella::legacy::OpType::Put(y))=(&o.action,&v.action) {
    assert_eq!(std::mem::discriminant(x),std::mem::discriminant(y));
    if !matches!(x,S::Null|S::Boolean(_)) { assert_ne!(x,y); }
    if matches!(x,S::Null) { assert_eq!(x,y); }
   }
  }
 }
}
'''
