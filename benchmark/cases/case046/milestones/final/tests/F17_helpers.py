# feature: F17
from F00_probes import write_rust_probe, run_probe, JAVASCRIPT_ASSERTIONS
"""History-fragment fixtures and public bundle probes."""
from functools import lru_cache
from pathlib import Path
import json
import tempfile
from _helpers import run_javascript, run_native, isolated_workspace

FRAGMENT_HISTORY = r'''
function history() {
 let doc=A.change(A.init({actor:'0123456789abcdef'}),{time:0},d=>{d.counter=0});
 const hashes=[A.getHeads(doc)[0]];
 for(let i=1;i<=1500;i++) {
  doc=A.change(doc,{time:0},d=>{d.counter=i});
  hashes.push(A.getHeads(doc)[0]);
 }
 return {doc,hashes};
}
function sorted(xs){return [...xs].sort();}
'''


def check_fragments(body, *, timeout=60):
    result = run_javascript(['node'], r'''
import * as A from './javascript/dist/mjs/entrypoints/fullfat_node.js';
''' + JAVASCRIPT_ASSERTIONS + r'''
''' + FRAGMENT_HISTORY + body, timeout=timeout)
    assert result.returncode == 0, result.text('stderr')


def check_fragment_fresh_exchange():
    producer = run_javascript(['node'], r'''
import * as A from './javascript/dist/mjs/entrypoints/fullfat_node.js';
''' + JAVASCRIPT_ASSERTIONS + r'''
''' + FRAGMENT_HISTORY + r'''
const {doc,hashes}=history();
const all=A.getFragmentMetadata(doc), zero=A.getFragmentMetadata(doc,0);
const commits=A.getCommits(doc), fragments=A.getFragments(doc);
// No particular partition or positive level is prescribed.
assert.deepEqual(sorted(commits.map(c=>c.head)),sorted(zero.map(f=>f.head)));
for(const c of commits) {
 const m=zero.find(f=>f.head===c.head);
 assert.equal(m.level,0); assert.deepEqual(sorted(c.parents),sorted(m.boundary));
 assert.deepEqual(m.members,[c.head]);
 assert.equal(A.decodeChange(c.bytes).hash,c.head);
}
for(const f of fragments) {
 assert.ok(f.level>0);
 const {bytes,...meta}=f;
 assert.deepEqual(meta,all.find(m=>m.head===f.head));
 const base=A.clone(A.view(doc,f.boundary));
 const imported=A.addFragments(A.clone(base),[f]);
 assert.deepEqual(sorted(A.getChanges(base,imported).map(c=>A.decodeChange(c).hash)),sorted(f.members));
 assert.deepEqual(A.getHeads(imported),[f.head]);
 assert.deepEqual(A.toJS(imported),{counter:hashes.indexOf(f.head)});
}
assert.deepEqual(sorted(fragments.map(f=>f.head)),sorted(all.filter(f=>f.level>0).map(f=>f.head)));
console.log(JSON.stringify({hashes,heads:A.getHeads(doc),
 commits:commits.map(c=>({...c,bytes:[...c.bytes]})),
 fragments:fragments.map(f=>({...f,bytes:[...f.bytes]}))}));
''', timeout=600)
    assert producer.returncode == 0, producer.text('stderr')
    payload = producer.json()
    # Only exported content and a source identity receipt reach the fresh process.
    consumer = r'''
import * as A from './javascript/dist/mjs/entrypoints/fullfat_node.js';
''' + JAVASCRIPT_ASSERTIONS + r'''
import {readFileSync} from 'node:fs';
const data=JSON.parse(readFileSync(process.argv[1]+'/exchange.json','utf8'));
const revive=x=>({...x,bytes:new Uint8Array(x.bytes)});
let d=A.addFragments(A.init(),data.fragments.map(revive));
d=A.addCommits(d,data.commits.map(revive));
assert.deepEqual(A.toJS(d),{counter:1500});
assert.deepEqual(A.getHeads(d).sort(),data.heads.sort());
assert.deepEqual(A.getAllChanges(d).map(c=>A.decodeChange(c).hash).sort(),data.hashes.slice().sort());
for(const i of [0,1,349,840,1499,1500])
 assert.deepEqual(A.toJS(A.view(d,[data.hashes[i]])),{counter:i});
'''
    with isolated_workspace({'exchange.json': json.dumps(payload).encode()}) as directory:
        result = run_javascript(['node'], consumer, args=[str(directory)])
    assert result.returncode == 0, result.text('stderr')


@lru_cache(maxsize=1)
def bundle_executable():
    deps = Path.cwd() / 'rust/target/debug/deps'
    libs = list(deps.glob('libquorvella-*.rlib'))
    assert len(libs) == 1, libs
    source = Path(tempfile.mkdtemp(prefix='F17-native-')) / 'probe.rs'
    write_rust_probe(source, BUNDLE_NATIVE)
    executable = source.with_suffix('')
    result = run_native(['rustc','--edition=2021',str(source),'--extern',
                         f'quorvella={libs[0]}','-L',f'dependency={deps}',
                         '-o',str(executable)], timeout=120)
    assert result.returncode == 0, result.text('stderr')
    return executable


def check_bundle_native(scenario):
    result = run_probe([str(bundle_executable()),scenario])
    assert result.returncode == 0, result.text('stderr')


BUNDLE_NATIVE = r'''
use quorvella::{AutoCommit, Bundle, QuorvellaError, ReadDoc, ROOT};
use quorvella::transaction::Transactable;
fn main() {
 let mut d=AutoCommit::new();
 d.put(ROOT,"base",7_i64).unwrap(); d.commit(); let base=d.get_heads();
 let mut target=d.fork();
 d.put(ROOT,"first",19_i64).unwrap(); d.commit(); let h1=d.get_heads()[0];
 d.put(ROOT,"second",31_i64).unwrap(); d.commit(); let h2=d.get_heads()[0];
 d.put(ROOT,"excluded",43_i64).unwrap(); d.commit();
 let bundle=d.bundle([h1,h2]).unwrap();
 let parsed=Bundle::try_from(bundle.bytes()).unwrap();
 let mut ids=parsed.to_changes().unwrap().iter().map(|c|c.hash()).collect::<Vec<_>>();
 ids.sort(); let mut selected=vec![h1,h2]; selected.sort(); assert_eq!(ids,selected);
 assert_eq!(parsed.deps(),base.as_slice());
 if std::env::args().nth(1).unwrap()=="malformed" {
  for bytes in [vec![],vec![1,2,3,4],bundle.bytes()[..bundle.bytes().len()/2].to_vec()] {
   assert!(Bundle::try_from(bytes.as_slice()).is_err());
  }
 } else {
  for change in parsed.to_changes().unwrap() {
   let original=d.get_change_by_hash(&change.hash()).unwrap();
   assert_eq!(change.actor_id(),original.actor_id());
   assert_eq!(change.seq(),original.seq());
   assert_eq!(change.deps(),original.deps());
   assert_eq!(change.timestamp(),original.timestamp());
   assert_eq!(change.message(),original.message());
  }
  target.load_incremental(bundle.bytes()).unwrap();
  assert_eq!(target.get(ROOT,"base").unwrap().unwrap().0.to_i64(),Some(7));
  assert_eq!(target.get(ROOT,"first").unwrap().unwrap().0.to_i64(),Some(19));
  assert_eq!(target.get(ROOT,"second").unwrap().unwrap().0.to_i64(),Some(31));
  assert_eq!(target.length(ROOT),3); assert_eq!(target.get_heads(),vec![h2]);
  let unknown="ff".repeat(32).parse().unwrap();
  assert!(matches!(d.bundle([unknown]),Err(QuorvellaError::ChangeGraph(_))));
 }
}
'''
