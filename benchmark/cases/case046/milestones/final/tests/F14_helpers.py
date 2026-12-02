# feature: F14
from F00_probes import write_rust_probe, run_probe
from F01_helpers import check_javascript
from _helpers import run_native
from pathlib import Path
import tempfile


def check_diff_js(body):
    check_javascript(r'''
// Independent interpreter of the public plain-data patch vocabulary.
function replay(start, patches) {
 const root=structuredClone(start);
 for(const p of patches) {
  const path=p.path, key=path.at(-1);
  let parent=root;
  for(const k of path.slice(0,-1)) parent=parent[k];
  switch(p.action) {
   case 'put': parent[key]=plain(p.value); break;
   case 'insert':
    if(Array.isArray(parent)) parent.splice(key,0,...plain(p.values));
    else {let owner=root;for(const k of path.slice(0,-2))owner=owner[k];
     owner[path.at(-2)]=parent.slice(0,key)+'\uFFFC'.repeat(p.values.length)+parent.slice(key);}
    break;
   case 'splice': {
    let owner=root;for(const k of path.slice(0,-2))owner=owner[k];
    owner[path.at(-2)]=parent.slice(0,key)+p.value+parent.slice(key);break;
   }
   case 'del':
    if(typeof key==='string') delete parent[key];
    else if(Array.isArray(parent)) parent.splice(key,p.length??1);
    else {let owner=root;for(const k of path.slice(0,-2))owner=owner[k];
     owner[path.at(-2)]=parent.slice(0,key)+parent.slice(key+(p.length??1));}
    break;
   case 'inc': parent[key]+=p.value;break;
   case 'mark': case 'unmark': case 'conflict': break;
   default: assert.fail('Unknown patch action '+p.action);
  }
 }
 return root;
}
function plain(d) {return JSON.parse(JSON.stringify(d));}
''' + body)


def check_incremental_native():
    deps = Path.cwd() / "rust/target/debug/deps"
    libs = list(deps.glob("libquorvella-*.rlib"))
    assert len(libs) == 1, libs
    src = Path(tempfile.mkdtemp()) / "probe.rs"
    write_rust_probe(src, r'''
use quorvella::{AutoCommit, Patch, PatchAction, ROOT};
use std::collections::BTreeMap;
fn replay(mut m:BTreeMap<String,i64>, ps:Vec<Patch>)->BTreeMap<String,i64>{
 for p in ps {assert_eq!(p.obj,ROOT);match p.action {
 PatchAction::PutMap{key,value,..}=>{m.insert(key,value.0.to_i64().unwrap());},
 PatchAction::DeleteMap{key}=>{m.remove(&key);},
 PatchAction::Increment{prop,value}=>{*m.get_mut(prop.as_str().unwrap()).unwrap()+=value;},
 _=>panic!("unexpected scalar-map patch")}} m
}
use quorvella::transaction::Transactable;
fn main() {
 let mut d=AutoCommit::new();
 d.put(ROOT,"x",1_i64).unwrap();
 let first=d.get_heads();
 d.update_diff_cursor();
 assert!(d.diff_incremental().is_empty());
 let m=BTreeMap::from([("x".to_owned(),1)]);
 d.put(ROOT,"x",2_i64).unwrap();
 let second=d.get_heads();
 assert_eq!(replay(m.clone(),d.diff(&first,&second)),BTreeMap::from([("x".to_owned(),2)]));
 let m=replay(m,d.diff_incremental()); assert_eq!(m["x"],2);
 assert!(d.diff_incremental().is_empty());
 d.put(ROOT,"y",3_i64).unwrap();
 d.update_diff_cursor(); // explicitly consume the pending insertion
 assert!(d.diff_incremental().is_empty());
 d.put(ROOT,"y",4_i64).unwrap();
 let current=d.get_heads();
 let _explicit=d.diff(&first,&current);
 let m=BTreeMap::from([("x".to_owned(),2),("y".to_owned(),3)]);
 assert_eq!(replay(m,d.diff_incremental()),BTreeMap::from([("x".to_owned(),2),("y".to_owned(),4)]));
 assert!(d.diff_incremental().is_empty());
 d.reset_diff_cursor();
 assert_eq!(replay(BTreeMap::new(),d.diff_incremental()),BTreeMap::from([("x".to_owned(),2),("y".to_owned(),4)]));

}
''')
    exe = src.with_suffix("")
    r = run_native(["rustc","--edition=2021",str(src),"--extern",f"quorvella={libs[0]}","-L",f"dependency={deps}","-o",str(exe)], timeout=120)
    assert r.returncode == 0, r.text("stderr")
    r = run_probe([str(exe)])
    assert r.returncode == 0, r.text("stderr")
