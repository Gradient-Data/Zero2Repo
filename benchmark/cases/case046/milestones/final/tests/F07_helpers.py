# feature: F07
from F00_probes import write_rust_probe, run_probe, write_c_probe
"""Public native text probes and independent Unicode boundary vectors."""
from functools import lru_cache
from pathlib import Path
import tempfile
from _helpers import run_native


def unicode_units(text, mode):
    """Unicode 17 scalar encodings; no product values supply the oracle."""
    if mode == 'utf8':
        return len(text.encode('utf-8'))
    if mode == 'utf16':
        return len(text.encode('utf-16-le')) // 2
    return len(text)


# Explicit default extended boundaries from UAX 29 revision 47:
# GB3 (CR LF), GB6-8 (Hangul), GB9/9a/9b (extend/spacing/prepend),
# GB11 (extended pictographic ZWJ), GB12/13 (regional indicator pairs).
# Every run is inserted whole, with ASCII separators at later edit boundaries.
GRAPHEME_VECTORS = [
    ['e\u0301', 'Z'], ['\r\n', 'Z'], ['\u1100\u1161\u11a8', 'Z'],
    ['👩\u200d👩\u200d👧\u200d👦', 'Z'], ['🇳🇿', '🇯🇵', '🇦', 'Z'],
    ['\u0600A', 'Z'], ['क\u093e', 'Z'],
]


@lru_cache(maxsize=1)
def _text_executable():
    dependencies = Path.cwd() / 'rust/target/debug/deps'
    libraries = list(dependencies.glob('libquorvella-*.rlib'))
    assert len(libraries) == 1, libraries
    directory = Path(tempfile.mkdtemp(prefix='F07-rust-'))
    source = directory / 'probe.rs'
    write_rust_probe(source, TEXT_SOURCE)
    executable = directory / 'probe'
    result = run_native(['rustc', '--edition=2021', str(source), '--extern',
                         f'quorvella={libraries[0]}', '-L', f'dependency={dependencies}',
                         '-o', str(executable)], timeout=120)
    assert result.returncode == 0, result.text('stderr')
    return executable


def check_text_native(scenario, *args):
    result = run_probe([str(_text_executable()), scenario, *map(str, args)])
    assert result.returncode == 0, result.text('stderr')


@lru_cache(maxsize=2)
def _c_text_executable(mode):
    directory = Path(tempfile.mkdtemp(prefix='F07-c-'))
    if mode == 'utf8':
        # CMake's default configuration enables this published Cargo feature.
        # Keep all generated artifacts in a writable temporary target directory.
        result = run_native(['cargo', 'build', '--offline', '--manifest-path',
                             'rust/Cargo.toml', '-p', 'quorvella-c',
                             '-F', 'quorvella/utf8-indexing', '--target-dir',
                             str(directory / 'target')], env={'CARGO_HOME': '/opt/case-cargo'}, timeout=300)
        assert result.returncode == 0, result.text('stderr')
        library = directory / 'target/debug/libquorvella_core.a'
    else:
        # UTF32_INDEXING's configuration uses the native default, no feature.
        library = Path.cwd() / 'rust/target/debug/libquorvella_core.a'
    source = directory / 'probe.c'
    write_c_probe(source, C_TEXT_SOURCE)
    executable = directory / 'probe'
    result = run_native(['cc', '-std=c11', str(source), str(library),
                         '-ldl', '-lpthread', '-lm', '-o', str(executable)], timeout=120)
    assert result.returncode == 0, result.text('stderr')
    return executable


def check_text_c(mode, scenario):
    result = run_probe([str(_c_text_executable(mode)), mode, scenario])
    assert result.returncode == 0, result.text('stderr')


TEXT_SOURCE = r'''
use quorvella::{AutoCommit, ReadDoc, ObjType, TextEncoding, ROOT};
use quorvella::transaction::Transactable;
fn main() {
 let args:Vec<String>=std::env::args().collect();
 match args[1].as_str() {
 "local" => {
  let mut d=AutoCommit::new();
  let m=d.put_object(ROOT,"text",ObjType::Text).unwrap();
  let l=d.put_object(ROOT,"list",ObjType::List).unwrap();
  let t=d.insert_object(&l,0,ObjType::Text).unwrap();
  for text in [&m,&t] {
   d.splice_text(text,0,0,"Aé🙂中Z").unwrap(); assert_eq!(d.text(text).unwrap(),"Aé🙂中Z");
   d.splice_text(text,2,1,"Ω!").unwrap(); assert_eq!(d.text(text).unwrap(),"AéΩ!中Z");
   d.splice_text(text,4,-2,"").unwrap(); assert_eq!(d.text(text).unwrap(),"Aé中Z");
   d.splice_text(text,1,1,"").unwrap(); assert_eq!(d.text(text).unwrap(),"A中Z");
   d.splice_text(text,3,0,"終").unwrap(); assert_eq!(d.text(text).unwrap(),"A中Z終");
  }
 },
 "units" => {
  let mut d=match args[2].as_str() {
   "default"=>AutoCommit::new(),
   "utf8"=>AutoCommit::new_with_encoding(TextEncoding::Utf8CodeUnit),
   "utf16"=>AutoCommit::new_with_encoding(TextEncoding::Utf16CodeUnit),
   _=>AutoCommit::new_with_encoding(TextEncoding::UnicodeCodePoint)
  };
  let t=d.put_object(ROOT,"text",ObjType::Text).unwrap();
  d.splice_text(&t,0,0,&args[3]).unwrap();
  assert_eq!(d.length(&t),args[4].parse::<usize>().unwrap());
  d.splice_text(&t,args[5].parse().unwrap(),args[6].parse().unwrap(),"Q").unwrap();
  assert_eq!(d.text(&t).unwrap(),args[7]);
  assert_eq!(d.length(&t),args[8].parse::<usize>().unwrap());
 },
 "update" => {
  let mut d=AutoCommit::new(); let t=d.put_object(ROOT,"text",ObjType::Text).unwrap();
  d.splice_text(&t,0,0,"old 🙂 words").unwrap();
  for desired in ["new 🙂 sentence é", "", "再次 hello"] {
   d.update_text(&t,desired).unwrap(); assert_eq!(d.text(&t).unwrap(),desired);
   assert_eq!(d.get(ROOT,"text").unwrap().unwrap().1,t);
  }
 },
 "graphemes" => {
  let mut d=AutoCommit::new_with_encoding(TextEncoding::GraphemeCluster);
  let t=d.put_object(ROOT,"text",ObjType::Text).unwrap();
  d.splice_text(&t,0,0,&args[2]).unwrap();
  assert_eq!(d.length(&t),args[3].parse::<usize>().unwrap());
  d.splice_text(&t,1,0,"!").unwrap(); assert_eq!(d.text(&t).unwrap(),args[4]);
  assert_eq!(d.length(&t),args[3].parse::<usize>().unwrap()+1);
  d.splice_text(&t,0,1,"").unwrap(); assert_eq!(d.text(&t).unwrap(),args[5]);
  assert_eq!(d.length(&t),args[3].parse::<usize>().unwrap());
 },
 _=>panic!("unknown scenario")
 }
}
'''

# Public C declarations only; opaque handles are never inspected.
C_TEXT_SOURCE = r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
typedef struct VLMdoc VLMdoc;
typedef struct VLMobjId VLMobjId;
typedef struct VLMresult VLMresult;
typedef struct VLMitem VLMitem;
typedef struct { const unsigned char *src; size_t count; } VLMbyteSpan;
extern VLMresult *VLMcreate(const void *);
extern int VLMresultStatus(const VLMresult *);
extern VLMitem *VLMresultItem(VLMresult *);
extern void VLMresultFree(VLMresult *);
extern bool VLMitemToDoc(VLMitem *, VLMdoc **);
extern bool VLMitemToStr(const VLMitem *, VLMbyteSpan *);
extern const VLMobjId *VLMitemObjId(const VLMitem *);
extern VLMresult *VLMmapPutObject(VLMdoc *,const VLMobjId *,VLMbyteSpan,int);
extern VLMresult *VLMlistPutObject(VLMdoc *,const VLMobjId *,size_t,bool,int);
extern VLMresult *VLMspliceText(VLMdoc *,const VLMobjId *,size_t,ptrdiff_t,VLMbyteSpan);
extern VLMresult *VLMtext(const VLMdoc *,const VLMobjId *,const void *);
extern size_t VLMobjSize(const VLMdoc *,const VLMobjId *,const void *);
static VLMbyteSpan s(const char *v) { return (VLMbyteSpan){(const unsigned char *)v,strlen(v)}; }
static VLMitem *ok(VLMresult *r) { assert(r && VLMresultStatus(r)==0); return VLMresultItem(r); }
static void edit(VLMdoc *d,const VLMobjId *t,size_t p,ptrdiff_t n,const char *v) {
 VLMresult *r=VLMspliceText(d,t,p,n,s(v)); ok(r); VLMresultFree(r);
}
static void text(VLMdoc *d,const VLMobjId *t,const char *expected) {
 VLMresult *r=VLMtext(d,t,NULL); VLMbyteSpan v;
 assert(VLMitemToStr(ok(r),&v)); assert(v.count==strlen(expected));
 assert(!memcmp(v.src,expected,v.count)); VLMresultFree(r);
}
int main(int argc,char **argv) {
 bool bytes=!strcmp(argv[1],"utf8");
 VLMresult *dr=VLMcreate(NULL); VLMdoc *d=NULL; assert(VLMitemToDoc(ok(dr),&d));
 VLMresult *mr=VLMmapPutObject(d,NULL,s("text"),3); const VLMobjId *m=VLMitemObjId(ok(mr));
 VLMresult *lr=VLMmapPutObject(d,NULL,s("list"),1); const VLMobjId *l=VLMitemObjId(ok(lr));
 VLMresult *tr=VLMlistPutObject(d,l,0,true,3); const VLMobjId *t=VLMitemObjId(ok(tr));
 const VLMobjId *objects[]={m,t};
 for(size_t i=0;i<2;i++) {
  const VLMobjId *o=objects[i];
  edit(d,o,0,0,"Aé🙂中Z"); text(d,o,"Aé🙂中Z");
  assert(VLMobjSize(d,o,NULL)==(bytes?11:5));
  edit(d,o,bytes?3:2,bytes?4:1,"Ω!"); text(d,o,"AéΩ!中Z");
  assert(VLMobjSize(d,o,NULL)==(bytes?10:6));
  edit(d,o,bytes?6:4,bytes?-3:-2,""); text(d,o,"Aé中Z");
  edit(d,o,1,bytes?2:1,""); text(d,o,"A中Z");
 }
 VLMresultFree(tr); VLMresultFree(lr); VLMresultFree(mr); VLMresultFree(dr);
 return 0;
}
'''
