# feature: F06
import os

from _helpers import PROBE_TIMEOUT_SECONDS, run_command, completed_go_program, assert_probe_completed


PREAMBLE = r'''package main
import (
 "bytes"
 "context"
 "errors"
 "fmt"
 "os"
 "os/exec"
 p "github.com/velmora/velmora"
 "github.com/velmora/velmora/objstorage"
 "github.com/velmora/velmora/objstorage/objstorageprovider"
 s "github.com/velmora/velmora/sstable"
 "github.com/velmora/velmora/vfs"
)
var _ = bytes.Equal
var _ = p.IsCorruptionError
var _ = fmt.Sprintf
func must(e error) { if e != nil { panic(e) } }
func check(ok bool, msg string) { if !ok { panic(msg) } }
type syncBeforeCloseFile struct { vfs.File }
func (f syncBeforeCloseFile) Close() error { return errors.Join(f.File.Sync(), f.File.Close()) }
func writer(path string, format s.TableFormat) *s.Writer {
 f,e:=vfs.Default.Create(path, vfs.WriteCategoryUnspecified); must(e)
 return s.NewWriter(objstorageprovider.NewFileWritable(syncBeforeCloseFile{f}),s.WriterOptions{TableFormat:format, Compression:s.NoCompression})
}
func reader(path string) *s.Reader {
 f,e:=vfs.Default.Open(path); must(e); r,e:=objstorage.NewSimpleReadable(f); must(e)
 t,e:=s.NewReader(context.Background(),r,s.ReaderOptions{}); must(e); return t
}
func finite(k string) string {return "finite"+string(make([]byte,int(k[0]-'a')))}
func childTable(path string) {
 dir:=path+"-private";must(os.Mkdir(dir,0700));childPath:=dir+"/table"
 child:=exec.Command(os.Args[0],childPath,"write");out,e:=child.CombinedOutput();if e!=nil{panic(fmt.Sprintf("writer child: %v\n%s",e,out))}
 complete:=false;for _,line:=range bytes.Split(out,[]byte{'\n'}){if string(line)=="PROBE_CHILD_COMPLETION"{complete=true}};check(complete,"writer child did not complete")
 data,e:=os.ReadFile(childPath);must(e);must(os.RemoveAll(dir));must(os.WriteFile(path,data,0600))
}
func b(x string) []byte { return []byte(x) }
'''


def run_probe(tmp_path, source, *, imports=()):
    path = tmp_path / "probe.go"
    preamble = PREAMBLE.replace("import (", "import (" + "".join('\n "' + name + '"' for name in imports), 1)
    program, token = completed_go_program(preamble + source)
    path.write_text(program, encoding="utf-8")
    env = os.environ.copy()
    env.update(GOTOOLCHAIN="local", GOMODCACHE="/opt/go-mod",
               GOPROXY="file:///opt/go-mod/cache/download", GOSUMDB="off")
    result = run_command(["go", "run", str(path), str(tmp_path / "table")], timeout=PROBE_TIMEOUT_SECONDS, env=env)
    assert_probe_completed(result, token)


def test_point_mutations_and_order(tmp_path):
    run_probe(tmp_path, r'''
func main() {
 path:=os.Args[1]
 if len(os.Args)>2 && os.Args[2]=="write" { w:=writer(path,0);must(w.Set(b("a"),b("alpha")));must(w.Delete(b("c")));must(w.Merge(b("e"),b("operand")));must(w.Close());return }
 childTable(path);var w *s.Writer
 r:=reader(path); it,e:=r.NewIter(s.NoTransforms,nil,nil,s.AssertNoBlobHandles); must(e)
 kv:=it.First(); check(kv!=nil && string(kv.K.UserKey)=="a" && kv.Kind()==s.InternalKeyKindSet,"first")
 v,_,e:=kv.Value(nil); must(e); check(string(v)=="alpha","set value")
 kv=it.Next(); check(kv!=nil && string(kv.K.UserKey)=="c" && kv.Kind()==s.InternalKeyKindDelete,"delete")
 kv=it.Next(); check(kv!=nil && string(kv.K.UserKey)=="e" && kv.Kind()==s.InternalKeyKindMerge,"merge")
 v,_,e=kv.Value(nil); must(e); check(string(v)=="operand","merge value")
 check(it.Next()==nil,"end"); must(it.Error())
 kv=it.SeekGE(b("b"),0); check(kv!=nil && string(kv.K.UserKey)=="c","seek ge")
 kv=it.SeekLT(b("e"),0); check(kv!=nil && string(kv.K.UserKey)=="c","seek lt")
 kv=it.Last(); check(kv!=nil && string(kv.K.UserKey)=="e","last")
 kv=it.Prev(); check(kv!=nil && string(kv.K.UserKey)=="c","prev")
 kv=it.Prev(); check(kv!=nil && string(kv.K.UserKey)=="a","prev first"); check(it.Prev()==nil,"start"); must(it.Error()); must(it.Close()); must(r.Close())
 r=reader(path);it,e=r.NewIter(s.NoTransforms,b("c"),b("e"),s.AssertNoBlobHandles);must(e)
 kv=it.SeekGE(b("c"),0);check(kv!=nil && string(kv.K.UserKey)=="c","bounded lower");check(it.Next()==nil,"upper ignored");must(it.Error())
 kv=it.SeekLT(b("e"),0);check(kv!=nil && string(kv.K.UserKey)=="c","bounded upper");check(it.Prev()==nil,"lower ignored");must(it.Error());must(it.Close());must(r.Close())
 for i,k:=range []string{"a","b"} { w=writer(fmt.Sprintf("%s-bad%d",path,i),0); must(w.Set(b("b"),b("v"))); e:=w.Set(b(k),b("v")); if e==nil { e=w.Close() } else { _=w.Close() }; check(e!=nil,"unordered point accepted") }
 cmp:=*p.DefaultComparer;cmp.Name="standalone-reverse-suffix";cmp.Split=func(k []byte)int{for i,c:=range k{if c==':'{return i+1}};return len(k)}
 order:=func(a,b []byte)int{if len(a)==0||len(b)==0{return bytes.Compare(a,b)};return -bytes.Compare(a,b)}
 cmp.ComparePointSuffixes=order;cmp.CompareRangeSuffixes=order;cmp.Compare=nil;cmp.Equal=nil;cmp.AbbreviatedKey=func([]byte)uint64{return 0}
 opts:=&p.Options{Comparer:&cmp};opts.EnsureDefaults();cmp=*opts.Comparer
 custom:=path+"-custom";f,e:=vfs.Default.Create(custom,vfs.WriteCategoryUnspecified);must(e)
 w=s.NewWriter(objstorageprovider.NewFileWritable(syncBeforeCloseFile{f}),s.WriterOptions{Comparer:&cmp})
 for _,key:=range []string{"a:3","a:1","b:2"}{must(w.Set(b(key),b("v"+key)))};must(w.Close())
 f,e=vfs.Default.Open(custom);must(e);readable,e:=objstorage.NewSimpleReadable(f);must(e)
 r,e=s.NewReader(context.Background(),readable,s.ReaderOptions{Comparer:&cmp});must(e);it,e=r.NewIter(s.NoTransforms,nil,nil,s.AssertNoBlobHandles);must(e)
 kv=it.First();check(kv!=nil&&string(kv.K.UserKey)=="a:3","custom first");v,_,e=kv.Value(nil);must(e);check(string(v)=="va:3","custom value")
 kv=it.Next();check(kv!=nil&&string(kv.K.UserKey)=="a:1","custom next");kv=it.Last();check(kv!=nil&&string(kv.K.UserKey)=="b:2","custom last")
 kv=it.Prev();check(kv!=nil&&string(kv.K.UserKey)=="a:1","custom prev");kv=it.SeekGE(b("a:2"),0);check(kv!=nil&&string(kv.K.UserKey)=="a:1","custom ge")
 kv=it.SeekLT(b("a:2"),0);check(kv!=nil&&string(kv.K.UserKey)=="a:3","custom lt");must(it.Error());must(it.Close());must(r.Close())
 f,e=vfs.Default.Create(custom+"-bad",vfs.WriteCategoryUnspecified);must(e);w=s.NewWriter(objstorageprovider.NewFileWritable(syncBeforeCloseFile{f}),s.WriterOptions{Comparer:&cmp})
 must(w.Set(b("a:1"),b("v")));e=w.Set(b("a:3"),b("v"));if e==nil{e=w.Close()}else{_=w.Close()};check(e!=nil,"custom unordered accepted")

}
''')


def test_interval_mutations_and_order(tmp_path):
    run_probe(tmp_path, r'''
func main() {
 path:=os.Args[1]
 if len(os.Args)>2 && os.Args[2]=="write" { w:=writer(path,s.TableFormatVelmorav2)
 must(w.Set(b("z"),b("point"))); must(w.DeleteRange(b(finite("a")),b(finite("c"))))
 must(w.RangeKeySet(b(finite("a")),b(finite("e")),b("x"),b("one")))
 must(w.RangeKeyUnset(b(finite("b")),b(finite("d")),b("y")))
 must(w.RangeKeyDelete(b(finite("c")),b(finite("f")))); must(w.DeleteRange(b(finite("d")),b(finite("f")))); must(w.Close())
 return };childTable(path);var w *s.Writer
 r:=reader(path); ctx:=context.Background()
 di,e:=r.NewRawRangeDelIter(ctx,s.NoFragmentTransforms,s.NoReadEnv); must(e); check(di!=nil,"missing deletions")
 span,e:=di.First(); must(e); for _,v:=range [][2]string{{finite("a"),finite("c")},{finite("d"),finite("f")}} { pos:=v[0]; for pos<v[1] { check(span!=nil && string(span.Start)==pos && string(span.End)>pos && string(span.End)<=v[1] && len(span.Keys)==1 && span.Keys[0].Kind()==s.InternalKeyKindRangeDelete,"range deletion"); pos=string(span.End); span,e=di.Next(); must(e) } }; check(span==nil,"extra deletion"); di.Close()
 ri,e:=r.NewRawRangeKeyIter(ctx,s.NoFragmentTransforms,s.NoReadEnv); must(e); check(ri!=nil,"missing range keys")
 expected:=map[string][3]string{"set:x":{finite("a"),finite("e"),"one"},"unset:y":{finite("b"),finite("d"),""},"delete:":{finite("c"),finite("f"),""}}
 progress:=map[string]string{}
 span,e=ri.First(); must(e); for span!=nil { check(len(span.Keys)>0,"empty interval result"); for _,k:=range span.Keys { typ:=""; switch k.Kind() { case p.InternalKeyKindRangeKeySet: typ="set"; case p.InternalKeyKindRangeKeyUnset: typ="unset"; case p.InternalKeyKindRangeKeyDelete: typ="delete"; default: panic("kind") }; name:=typ+":"; if typ!="delete" { name+=string(k.Suffix) }; want,ok:=expected[name]; check(ok,"unexpected interval mutation"); if typ=="set" { check(string(k.Value)==want[2],"range value") }; start:=progress[name]; if start=="" { start=want[0] }; check(string(span.Start)==start && string(span.End)<=want[1] && string(span.End)>start,"range coverage"); progress[name]=string(span.End) }; span,e=ri.Next(); must(e) }; for k,v:=range expected { check(progress[k]==v[1],"missing range") }; ri.Close(); must(r.Close())
 for i:=0;i<6;i++ { w=writer(fmt.Sprintf("%s-bad%d",path,i),s.TableFormatVelmorav2); var e error; switch i {
 case 0: e=w.DeleteRange(b(finite("b")),b(finite("b")))
 case 1: e=w.RangeKeySet(b(finite("c")),b(finite("b")),b("x"),b("v"))
 case 2: must(w.DeleteRange(b(finite("c")),b(finite("e")))); e=w.DeleteRange(b(finite("b")),b(finite("c")))
 case 3: must(w.DeleteRange(b(finite("a")),b(finite("d")))); e=w.DeleteRange(b(finite("b")),b(finite("e")))
 case 4: must(w.RangeKeySet(b(finite("c")),b(finite("d")),b("x"),b("v"))); e=w.RangeKeyUnset(b(finite("b")),b(finite("c")),b("y"))
 case 5: e=w.RangeKeyDelete(b(finite("c")),b(finite("c")))
 }; if e==nil { e=w.Close() } else { _=w.Close() }; check(e!=nil,"invalid interval accepted") }
}
''')


def test_checksum_validation(tmp_path):
    run_probe(tmp_path, r'''
func main() {
 path:=os.Args[1]
 w:=writer(path,0)
 for j:=0;j<96;j++ { must(w.Set(b(fmt.Sprintf("k%04d",j)),bytes.Repeat([]byte{byte(j+1)},4096))) }; must(w.Close())
 r:=reader(path); must(r.ValidateBlockChecksums()); layout,e:=r.Layout(); must(e); regions:=make([][2]uint64,len(layout.Data));for i,v:=range layout.Data{regions[i]=[2]uint64{v.Offset,v.Length}};must(r.Close())
 original,e:=os.ReadFile(path); must(e)
 // Read block locations from the public layout; do not assume a block size,
 // block count or encoding. Corrupt each observed region independently.
 nonempty:=0
 for _,region:=range regions {
  offset,length:=region[0],region[1];check(offset<=uint64(len(original)) && length<=uint64(len(original))-offset,"invalid data block extent")
  if length==0{continue};nonempty++
  offsets:=[]uint64{offset};if length>1{offsets=append(offsets,offset+length/2)}
  for _,at:=range offsets {
   f,e:=os.OpenFile(path,os.O_WRONLY,0);must(e);_,e=f.WriteAt([]byte{original[at]^1},int64(at));must(e);must(f.Close())
   file,e:=vfs.Default.Open(path);must(e);readable,e:=objstorage.NewSimpleReadable(file);must(e);r,e=s.NewReader(context.Background(),readable,s.ReaderOptions{})
   if e==nil{e=r.ValidateBlockChecksums();_=r.Close()}else{_=file.Close()};check(e!=nil&&p.IsCorruptionError(e),fmt.Sprintf("checksum not reported at %d",at))
   f,e=os.OpenFile(path,os.O_WRONLY,0);must(e);_,e=f.WriteAt([]byte{original[at]},int64(at));must(e);must(f.Close())
  }
 };check(nonempty>0,"missing nonempty data region")
 must(os.WriteFile(path,original,0600)); r=reader(path); must(r.ValidateBlockChecksums()); must(r.Close())
}
''')


def test_table_formats(tmp_path):
    run_probe(tmp_path, r'''
func main() {
 path:=os.Args[1]; formats:=[]s.TableFormat{0,s.TableFormatVelmorav1,s.TableFormatVelmorav2,s.TableFormatVelmorav3,s.TableFormatVelmorav4,s.TableFormatVelmorav5,s.TableFormatVelmorav6,s.TableFormatVelmorav7,s.TableFormatVelmorav8}
 for i,a:=range formats[1:] {for _,b:=range formats[1+i+1:] {check(a!=b,"table generations collapsed")}}
 for i,f:=range formats { name:=fmt.Sprintf("%s-%d",path,i); w:=writer(name,f); must(w.Set(b("k"),b("v"))); if i>=2 { must(w.RangeKeySet(b(finite("a")),b(finite("b")),b("s"),b("v"))) }; must(w.Close()); r:=reader(name); actual,e:=r.TableFormat(); must(e); expected:=f; if f==0 { expected=s.TableFormatVelmorav1 }; check(actual==expected,"table format"); it,e:=r.NewIter(s.NoTransforms,nil,nil,s.AssertNoBlobHandles); must(e); kv:=it.First(); check(kv!=nil && string(kv.K.UserKey)=="k","format point"); v,_,e:=kv.Value(nil); must(e); check(string(v)=="v","format value"); must(it.Close()); if i>=2 { ri,e:=r.NewRawRangeKeyIter(context.Background(),s.NoFragmentTransforms,s.NoReadEnv); must(e); check(ri!=nil,"format range missing"); span,e:=ri.First(); must(e); pos:=finite("a"); for span!=nil { check(string(span.Start)==pos && pos<string(span.End) && string(span.End)<=finite("b") && len(span.Keys)==1 && span.Keys[0].Kind()==p.InternalKeyKindRangeKeySet && string(span.Keys[0].Suffix)=="s" && string(span.Keys[0].Value)=="v","format range"); pos=string(span.End); span,e=ri.Next(); must(e) }; check(pos==finite("b"),"incomplete format range"); ri.Close() }; must(r.Close()) }
 for kind:=0;kind<3;kind++{w:=writer(fmt.Sprintf("%s-old-%d",path,kind),s.TableFormatVelmorav1);var e error;if kind==0{e=w.RangeKeySet(b(finite("a")),b(finite("b")),b("s"),b("v"))}else if kind==1{e=w.RangeKeyUnset(b(finite("a")),b(finite("b")),b("s"))}else{e=w.RangeKeyDelete(b(finite("a")),b(finite("b")))};if e==nil{e=w.Close()}else{_=w.Close()};check(e!=nil,"old format accepted range mutation")}
}
''')
