# feature: F19
from F00_probes import write_rust_probe, run_probe
"""Public native JSON interchange probe, using the shared process transport."""
from functools import lru_cache
from pathlib import Path
import tempfile
from _helpers import run_native


def assert_json_values(actual, expected):
    """Compare JSON semantics, distinguishing booleans from numeric values."""
    if isinstance(expected, dict):
        assert isinstance(actual, dict), actual
        assert actual.keys() == expected.keys(), (actual, expected)
        for key in expected:
            assert_json_values(actual[key], expected[key])
    elif isinstance(expected, list):
        assert isinstance(actual, list), actual
        assert len(actual) == len(expected), (actual, expected)
        for value, wanted in zip(actual, expected):
            assert_json_values(value, wanted)
    elif isinstance(expected, (int, float)) and not isinstance(expected, bool):
        assert type(actual) in (int, float), actual
        assert actual == expected, (actual, expected)
    else:
        assert type(actual) is type(expected), (actual, expected)
        assert actual == expected, (actual, expected)


@lru_cache(maxsize=1)
def interchange_executable():
    dependencies = Path.cwd() / 'rust/target/debug/deps'
    directory = Path(tempfile.mkdtemp(prefix='F19-native-'))
    source = directory / 'probe.rs'
    write_rust_probe(source, INTERCHANGE_SOURCE)
    executable = directory / 'probe'
    libraries = list(dependencies.glob('libquorvella-*.rlib'))
    assert len(libraries) == 1, libraries
    json_libraries = sorted(dependencies.glob('libserde_json-*.rlib'))
    assert json_libraries, 'Missing built serde_json library'
    diagnostics = []
    # Build variants may depend on distinct serde crate identities. Select a
    # link-compatible variant by compilation, never by a product observation.
    for json_library in json_libraries:
        result = run_native([
            'rustc', '--edition=2021', str(source),
            '--extern', f'quorvella={libraries[0]}',
            '--extern', f'serde_json={json_library}',
            '-L', f'dependency={dependencies}', '-o', str(executable),
        ], timeout=120)
        if result.returncode == 0:
            return executable
        diagnostics.append(result.text('stderr'))
    raise AssertionError('No compatible serde_json build: ' + '\n'.join(diagnostics))



INTERCHANGE_SOURCE = r'''
use quorvella::{AutoCommit,AutoSerde,ActorId,ReadDoc,ObjId,ObjType,Prop,ScalarValue as S,ROOT};
use quorvella::transaction::Transactable;
use serde_json::{Value as J,json};
use std::fs;
// Independently inspect imported data through public getters, not export.
fn inspect(d:&AutoCommit,obj:&ObjId,p:Prop,expected:&J) {
 let (v,id)=d.get(obj,p).unwrap().unwrap();
 match expected {
  J::Object(m)=>{
   assert_eq!(d.object_type(&id).unwrap(),ObjType::Map);
   assert_eq!(d.length(&id),m.len());
   for (k,e) in m {inspect(d,&id,k.as_str().into(),e);}
  },
  J::Array(a)=>{
   assert_eq!(d.object_type(&id).unwrap(),ObjType::List);
   assert_eq!(d.length(&id),a.len());
   for (i,e) in a.iter().enumerate() {inspect(d,&id,i.into(),e);}
  },
  J::String(s)=>{
   if v.to_objtype()==Some(ObjType::Text) {assert_eq!(d.text(&id).unwrap(),*s);}
   else {assert_eq!(v.to_str(),Some(s.as_str()));}
  },
  J::Bool(b)=>assert_eq!(v.to_bool(),Some(*b)),
  J::Null=>assert_eq!(v.to_scalar(),Some(&S::Null)),
  J::Number(n)=>{
   let integer=n.as_i64().map(i128::from).or_else(||n.as_u64().map(i128::from));
   if let Some(expected)=integer {
    match v.to_scalar().unwrap() {
     S::Int(actual)=>assert_eq!(i128::from(*actual),expected),
     S::Uint(actual)=>assert_eq!(i128::from(*actual),expected),
     S::F64(actual)=>{
      assert!(actual.is_finite()); assert_eq!(actual.fract(),0.0);
      assert_eq!(*actual as i128,expected);
     },
     _=>panic!("expected numeric scalar")
    }
   } else {assert_eq!(v.to_f64(),n.as_f64());}
  }
 }
}
fn main(){
 let args=std::env::args().collect::<Vec<_>>();
 if args[1]=="edit" {
  let mut d=AutoCommit::load(&fs::read(&args[2]).unwrap()).unwrap();
  let expected:J=serde_json::from_slice(&fs::read(&args[3]).unwrap()).unwrap();
  let m=expected.as_object().unwrap(); assert_eq!(d.length(ROOT),m.len());
  for (k,e) in m {inspect(&d,&ROOT,k.as_str().into(),e);}
  let nested=d.get(ROOT,"nested").unwrap().unwrap().1;
  d.put(&nested,"label","edited Ω").unwrap();
  let rows=d.get(&nested,"rows").unwrap().unwrap().1;
  d.delete(&rows,0).unwrap(); d.insert(&rows,1,77_i64).unwrap();
  d.delete(ROOT,"obsolete").unwrap(); d.put(ROOT,"added",false).unwrap();
  fs::write(&args[4],d.save()).unwrap();
 } else {
  let mut d=AutoCommit::new().with_actor(ActorId::from(vec![0xaa]));
  d.put(ROOT,"obsolete","historical secret").unwrap();
  d.put(ROOT,"replaced","old value").unwrap();
  d.put(ROOT,"choice","initial").unwrap(); d.commit();
  d.delete(ROOT,"obsolete").unwrap(); d.put(ROOT,"replaced","current").unwrap();
  let text=d.put_object(ROOT,"text",ObjType::Text).unwrap();
  d.splice_text(&text,0,0,"editable 🦀 Ω").unwrap();
  d.put(ROOT,"string",S::Str("scalar 🦀".into())).unwrap();
  d.put(ROOT,"counter",S::Counter(12.into())).unwrap(); d.increment(ROOT,"counter",-5).unwrap();
  d.put(ROOT,"timestamp",S::Timestamp(-1700123456789)).unwrap();
  d.put(ROOT,"bytes",S::Bytes(vec![0,255,31,128,7])).unwrap();
  let list=d.put_object(ROOT,"list",ObjType::List).unwrap();
  d.insert(&list,0,S::Bytes(vec![9,0,254])).unwrap();
  d.insert(&list,1,S::Timestamp(1700123456789)).unwrap();
  d.insert(&list,2,S::Counter((-4).into())).unwrap();
  d.commit();
  let mut other=d.fork().with_actor(ActorId::from(vec![0xbb]));
  d.put(ROOT,"choice","left alternative").unwrap(); d.commit();
  other.put(ROOT,"choice","right alternative").unwrap(); other.commit();
  d.merge(&mut other).unwrap();
  let winner=d.get(ROOT,"choice").unwrap().unwrap().0.to_str().unwrap().to_owned();
  assert!(["left alternative","right alternative"].contains(&winner.as_str()));
  assert_eq!(d.get_all(ROOT,"choice").unwrap().len(),2);
  let projection=serde_json::to_value(AutoSerde::from(&d)).unwrap();
  fs::write(&args[2],d.save()).unwrap();
  println!("{}",json!({"winner":winner,"projection":projection}));
 }
}
'''
