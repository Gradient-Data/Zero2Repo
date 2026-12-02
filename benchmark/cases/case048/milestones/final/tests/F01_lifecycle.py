# feature: F01
import os
from pathlib import Path

from _helpers import PROBE_TIMEOUT_SECONDS, run_command, completed_go_program, assert_probe_completed


GO = r'''package main
import (
 "bytes"
 "context"
 "fmt"
 "os"
 "os/exec"
 "strings"
 "strconv"
 p "github.com/velmora/velmora"
 "github.com/velmora/velmora/vfs"
 "github.com/velmora/velmora/vfs/atomicfs"
)
func ok(e error) { if e != nil { panic(e) } }
func yes(b bool) { if !b { panic("assertion failed") } }
func get(d *p.DB, k, want string) { v,c,e:=d.Get([]byte(k)); ok(e); yes(string(v)==want); ok(c.Close()) }
func closed(f func()) { defer func(){ yes(recover()!=nil) }(); f() }
func open(path string, o *p.Options) *p.DB { d,e:=p.Open(path,o); ok(e); return d }
func ranges(d *p.DB) {
 it,e:=d.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly}); ok(e)
 yes(it.SeekGE([]byte("c"))); ok(it.Error()); pt,rg:=it.HasPointAndRange(); yes(!pt && rg)
 a,z:=it.RangeBounds(); kv:=it.RangeKeys(); yes(string(a)<="c" && "c"<string(z) && len(kv)==1 && string(kv[0].Suffix)=="s" && string(kv[0].Value)=="original"); ok(it.Close())
}
func main() {
 path, mode := os.Args[1], os.Args[2]
 switch mode {
 case "lifecycle":
  _,e:=p.Open(path,&p.Options{ErrorIfNotExists:true}); yes(e!=nil)
  d:=open(path,nil); ok(d.Set([]byte("key"),[]byte("value"),p.Sync))
  _,e=p.Open(path,&p.Options{}); yes(e!=nil)
  // An opening from another process is refused while this handle is open.
  child:=exec.Command(os.Args[0],path,"try-open"); out,e:=child.CombinedOutput(); x,isExit:=e.(*exec.ExitError); yes(isExit && x.ExitCode()==3); yes(bytes.Contains(out,[]byte("NESTED_REFUSED")))
  ok(d.Close())
  // After closing, another process can open the database and observe the synchronized write.
  child=exec.Command(os.Args[0],path,"try-open"); out,e=child.CombinedOutput(); ok(e); yes(bytes.Contains(out,[]byte("NESTED_SUCCESS"))); closed(func(){ _,_,_ = d.Get([]byte("key")) }); closed(func(){ _=d.Set([]byte("x"),[]byte("y"),p.Sync) })
  _,e=p.Open(path,&p.Options{ErrorIfExists:true}); yes(e!=nil)
  d=open(path,&p.Options{ErrorIfNotExists:true}); get(d,"key","value"); ok(d.Close())
 case "readonly":
  _,e:=p.Open(path+"missing",&p.Options{ReadOnly:true}); yes(e!=nil)
  d:=open(path,nil); ok(d.Set([]byte("key"),[]byte("value"),p.Sync)); ok(d.RangeKeySet([]byte("a"),[]byte("z"),[]byte("s"),[]byte("original"),p.Sync)); ranges(d); ok(d.Close())
  d=open(path,&p.Options{ReadOnly:true}); get(d,"key","value"); ranges(d)
  yes(d.Set([]byte("key"),[]byte("bad"),p.Sync)!=nil)
  yes(d.SingleDelete([]byte("key"),p.Sync)!=nil)
  yes(d.RangeKeySet([]byte("a"),[]byte("z"),nil,[]byte("bad"),p.Sync)!=nil)
  yes(d.RangeKeyUnset([]byte("a"),[]byte("z"),[]byte("s"),p.Sync)!=nil)
  yes(d.RangeKeyDelete([]byte("a"),[]byte("z"),p.Sync)!=nil)
  batch:=d.NewBatch(); staged:=batch.Set([]byte("new-key"),[]byte("bad"),nil)
  if staged==nil { yes(batch.Commit(p.Sync)!=nil) }; ok(batch.Close()); ranges(d)
  yes(d.Delete([]byte("key"),p.Sync)!=nil)
  yes(d.DeleteRange([]byte("a"),[]byte("z"),p.Sync)!=nil)
  yes(d.Merge([]byte("key"),[]byte("bad"),p.Sync)!=nil)
  yes(d.Flush()!=nil); yes(d.Compact(context.Background(),[]byte("a"),[]byte("z"),false)!=nil)
  yes(d.RatchetFormatMajorVersion(14)!=nil); get(d,"key","value"); yes(d.FormatMajorVersion()==13); ok(d.Close())
  // The refused operations left no trace once the database is opened writable again.
  d=open(path,nil); get(d,"key","value"); ranges(d); yes(d.FormatMajorVersion()==13)
  it,e:=d.NewIter(nil); ok(e); yes(it.First()); pt,rg:=it.HasPointAndRange(); yes(pt && !rg); yes(string(it.Key())=="key" && string(it.Value())=="value"); yes(!it.Next()); ok(it.Error()); ok(it.Close()); ok(d.Close())
 case "write-default", "write-sync", "write-flush":
  d:=open(path,nil)
  w:=p.NoSync; if mode=="write-default" { w=nil }; if mode=="write-sync" { w=p.Sync }; value:=strings.TrimPrefix(mode,"write-")
  // Several mutation kinds; in the flush mode none is synchronized before the flush.
  for _,k:=range []string{"k1","k2","k3","k4"} { ok(d.Set([]byte(k),[]byte(value),w)) }
  ok(d.Delete([]byte("k2"),w)); ok(d.DeleteRange([]byte("k3"),[]byte("k4"),w))
  ok(d.Merge([]byte("m"),[]byte("x"),w)); ok(d.Merge([]byte("m"),[]byte("y"),w))
  ok(d.RangeKeySet([]byte("r1"),[]byte("r3"),[]byte("s"),[]byte(value),w))
  ok(d.Set([]byte("key"),[]byte(value),w))
  if mode=="write-flush" { ok(d.Flush()) }
  os.Exit(0)
 case "read":
  d:=open(path,nil); get(d,"key",os.Args[3]); get(d,"k1",os.Args[3]); get(d,"k4",os.Args[3]); get(d,"m","xy")
  for _,k:=range []string{"k2","k3"} { _,_,e:=d.Get([]byte(k)); yes(e==p.ErrNotFound) }
  it,e:=d.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly}); ok(e); yes(it.SeekGE([]byte("r2"))); ok(it.Error())
  a,z:=it.RangeBounds(); rk:=it.RangeKeys(); yes(string(a)<="r2" && "r2"<string(z) && len(rk)==1 && string(rk[0].Suffix)=="s" && string(rk[0].Value)==os.Args[3]); ok(it.Close())
  ok(d.Close())
 case "try-open":
  d,e:=p.Open(path,nil); if e!=nil { os.Exit(3) }; get(d,"key","value"); ok(d.Close())
 case "ordering":
  d:=open(path,nil); for _,k:=range []string{"b","a","aa"} { ok(d.Set([]byte(k),[]byte(k),p.Sync)) }; it,e:=d.NewIter(nil); ok(e)
  var keys []string; for valid:=it.First();valid;valid=it.Next(){ yes(len(keys)<3); keys=append(keys,string(it.Key())) }; ok(it.Error()); ok(it.Close()); yes(strings.Join(keys,",")=="a,aa,b"); ok(d.Close())
  c:=*p.DefaultComparer; c.Name="case-fold-suffix"; c.Split=func(k []byte) int { if len(k)==0 { return 0 }; return 1 }; c.Compare=nil; c.Equal=nil; suffixOrder:=func(a,b []byte) int { if len(a)==0 || len(b)==0 { return bytes.Compare(a,b) }; return -bytes.Compare(bytes.ToLower(a),bytes.ToLower(b)) }; c.ComparePointSuffixes=suffixOrder; c.CompareRangeSuffixes=suffixOrder; c.AbbreviatedKey=func([]byte) uint64 { return 0 }
  other:=path+"custom"; d=open(other,&p.Options{Comparer:&c}); ok(d.Set([]byte("aAlpha"),[]byte("one"),p.Sync)); get(d,"aalpha","one"); ok(d.Set([]byte("a"),[]byte("empty"),p.Sync)); ok(d.Set([]byte("bBeta"),[]byte("two"),p.Sync))
  ok(d.Set([]byte("aZulu"),[]byte("last"),p.Sync)); it,e=d.NewIter(nil); ok(e); keys=nil; for valid:=it.First();valid;valid=it.Next(){ yes(len(keys)<4); keys=append(keys,string(it.Key())) }; ok(it.Error()); ok(it.Close()); yes(strings.Join(keys,",")=="a,aZulu,aAlpha,bBeta"); ok(d.Close())
  _,e=p.Open(other,nil); yes(e!=nil); d=open(other,&p.Options{Comparer:&c}); get(d,"aALPHA","one"); ok(d.Close())
  m:=*p.DefaultMerger; m.Name="other-merger"; _,e=p.Open(path,&p.Options{Merger:&m}); yes(e!=nil)
 case "format":
  yes(p.FormatNewest==p.FormatMajorVersion(30))
  d:=open(path,nil); yes(d.FormatMajorVersion()==13); ok(d.Set([]byte("key"),[]byte("value"),p.Sync))
  for v:=p.FormatMajorVersion(14);v<=30;v++ { ok(d.RatchetFormatMajorVersion(v)); yes(d.FormatMajorVersion()==v) }
  ok(d.RatchetFormatMajorVersion(30)); yes(d.RatchetFormatMajorVersion(29)!=nil); yes(d.RatchetFormatMajorVersion(31)!=nil); ok(d.Close())
  d=open(path,&p.Options{FormatMajorVersion:13}); yes(d.FormatMajorVersion()==30); get(d,"key","value"); ok(d.Close())
  d=open(path,nil); yes(d.FormatMajorVersion()==30); get(d,"key","value"); ok(d.Close())
  _,e:=p.Open(path,&p.Options{FormatMajorVersion:31}); yes(e!=nil)
  // Change only the public version marker of an otherwise usable, closed database.
  marker,stored,e:=atomicfs.LocateMarker(vfs.Default,path,"format-version"); ok(e)
  storedVersion,e:=strconv.ParseUint(stored,10,64); ok(e); yes(storedVersion==30)
  for _,version:=range []string{"12","31"} {
   ok(marker.Move(version)); _,e=p.Open(path,nil); yes(e!=nil)
   ok(marker.Move(stored)); d=open(path,nil); yes(d.FormatMajorVersion()==30); get(d,"key","value"); ok(d.Close())
  }
  ok(marker.Close())
  // A stored intermediate version is kept without a request or with a lower one; a higher request upgrades it.
  mid:=path+"intermediate"; d=open(mid,nil); ok(d.Set([]byte("key"),[]byte("value"),p.Sync)); ok(d.RatchetFormatMajorVersion(17)); ok(d.RatchetFormatMajorVersion(17)); yes(d.FormatMajorVersion()==17); ok(d.Close())
  d=open(mid,nil); yes(d.FormatMajorVersion()==17); get(d,"key","value"); ok(d.Close())
  d=open(mid,&p.Options{FormatMajorVersion:15}); yes(d.FormatMajorVersion()==17); ok(d.Close())
  d=open(mid,&p.Options{FormatMajorVersion:22}); yes(d.FormatMajorVersion()==22); ok(d.Close())
  d=open(mid,nil); yes(d.FormatMajorVersion()==22); get(d,"key","value"); ok(d.Close())
  other:=path+"upgrade"; d=open(other,nil); ok(d.Set([]byte("key"),[]byte("value"),p.Sync)); ok(d.Close()); d=open(other,&p.Options{FormatMajorVersion:30}); yes(d.FormatMajorVersion()==30); get(d,"key","value"); ok(d.Close())
 default: panic(fmt.Sprintf("unknown mode %s",mode))
 }
}
'''


def invoke(tmp_path, mode, *args):
    source = tmp_path / "probe.go"
    program, token = completed_go_program(GO, lifecycle=True)
    source.write_text(program, encoding="utf-8")
    env = os.environ.copy()
    env.update(GOTOOLCHAIN="local", GOMODCACHE="/opt/go-mod", GOPROXY="file:///opt/go-mod/cache/download", GOSUMDB="off")
    result = run_command(["go", "run", str(source), str(tmp_path / "db"), mode, *args], timeout=PROBE_TIMEOUT_SECONDS, env=env)
    assert_probe_completed(result, token + ":" + mode)


def test_lifecycle(tmp_path):
    invoke(tmp_path, "lifecycle")


def test_read_only(tmp_path):
    invoke(tmp_path, "readonly")


def test_interrupted_durability(tmp_path):
    for mode in ("default", "sync", "flush"):
        directory = tmp_path / mode
        directory.mkdir()
        invoke(directory, "write-" + mode)
        invoke(directory, "read", mode)


def test_ordering_and_identity(tmp_path):
    invoke(tmp_path, "ordering")


def test_format_versions(tmp_path):
    invoke(tmp_path, "format")
