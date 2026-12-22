# feature: F09
from F00_probes import write_rust_probe, run_probe
"""Semantic mark observations through public range/position APIs."""
from functools import lru_cache
from pathlib import Path
import tempfile
from _helpers import run_native
from F01_helpers import check_javascript


MARK_OBSERVATIONS = r'''
function checkFormatting(doc, path, expected) {
 const ranges=A.marks(doc,path);
 for (const m of ranges) {
  assert.equal(typeof m.name,'string');
  assert.ok(Number.isInteger(m.start) && Number.isInteger(m.end));
  assert.ok(m.start>=0 && m.start<m.end && m.end<=expected.length);
 }
 for (let i=0;i<expected.length;i++) {
  const effective={};
  for (const m of ranges) if(m.start<=i && i<m.end) {
   if(Object.hasOwn(effective,m.name)) assert.deepEqual(effective[m.name],m.value);
   effective[m.name]=m.value;
  }
  assert.deepEqual(effective,expected[i],`ranges at ${i}`);
  assert.deepEqual(A.marksAt(doc,path,i),expected[i],`position ${i}`);
 }
}
'''


def check_marks_javascript(body):
    check_javascript(MARK_OBSERVATIONS + body)


@lru_cache(maxsize=1)
def _historical_marks_executable():
    dependencies = Path.cwd() / 'rust/target/debug/deps'
    libraries = list(dependencies.glob('libquorvella-*.rlib'))
    assert len(libraries) == 1, libraries
    directory = Path(tempfile.mkdtemp(prefix='F09-native-'))
    source = directory / 'probe.rs'
    write_rust_probe(source, HISTORICAL_MARKS_SOURCE)
    executable = directory / 'probe'
    result = run_native(['rustc', '--edition=2021', str(source), '--extern',
                         f'quorvella={libraries[0]}', '-L', f'dependency={dependencies}',
                         '-o', str(executable)], timeout=120)
    assert result.returncode == 0, result.text('stderr')
    return executable


def check_historical_marks_native():
    result = run_probe([str(_historical_marks_executable())])
    assert result.returncode == 0, result.text('stderr')


HISTORICAL_MARKS_SOURCE = r'''
use quorvella::{AutoCommit,ReadDoc,ObjType,ScalarValue,ROOT};
use quorvella::marks::{Mark,ExpandMark};
use quorvella::transaction::Transactable;
fn main() {
 let mut d=AutoCommit::new();
 let t=d.put_object(ROOT,"text",ObjType::Text).unwrap();
 d.splice_text(&t,0,0,"abcdef").unwrap(); d.commit(); let bare=d.get_heads();
 d.mark(&t,Mark::new("color".into(),"red",1,5),ExpandMark::None).unwrap();
 d.commit(); let red=d.get_heads();
 d.mark(&t,Mark::new("color".into(),"blue",2,4),ExpandMark::None).unwrap();
 d.commit(); let mixed=d.get_heads();
 d.unmark(&t,"color",0,6,ExpandMark::None).unwrap(); d.commit();
 for (heads,expected) in [(&bare,vec![None,None,None,None,None,None]),
  (&red,vec![None,Some("red"),Some("red"),Some("red"),Some("red"),None]),
  (&mixed,vec![None,Some("red"),Some("blue"),Some("blue"),Some("red"),None])] {
  let ranges=d.marks_at(&t,heads).unwrap();
  for (i,want) in expected.iter().enumerate() {
   let values:Vec<_>=ranges.iter().filter(|m|m.start<=i && i<m.end)
    .map(|m|{assert_eq!(m.name(),"color");m.value().clone()}).collect();
   let exp:Vec<ScalarValue>=want.iter().map(|s|ScalarValue::from(*s)).collect();
   assert_eq!(values,exp);
   let at=d.get_marks(&t,i,Some(heads)).unwrap();
   let values:Vec<_>=at.iter().map(|(n,v)|{assert_eq!(n,"color");v.clone()}).collect();
   assert_eq!(values,exp);
  }
 }
 assert!(d.marks(&t).unwrap().is_empty());
}
'''
