# feature: F07
from F06_sstable import run_probe


COMMON = r'''
func dbopen(path string, version p.FormatMajorVersion, ro bool) *p.DB {
 d,e:=p.Open(path,&p.Options{FormatMajorVersion:version,ReadOnly:ro}); must(e); return d
}
func table(path string, format s.TableFormat, keys ...string) {
 w:=writer(path,format); for _,k:=range keys { must(w.Set(b(k),b("new-"+k))) }; must(w.Close())
}
func value(d *p.DB,k,v string) { x,c,e:=d.Get(b(k)); must(e); check(string(x)==v,"wrong value for "+k); must(c.Close()) }
func missing(d *p.DB,k string) { _,c,e:=d.Get(b(k)); if c!=nil { must(c.Close()) }; check(e==p.ErrNotFound,"expected missing "+k) }
func span(a,z string) p.KeyRange { return p.KeyRange{Start:b(a),End:b(z)} }
// FP-04.03/.05/.06: exact mappings at a covered target, independent of fragmentation/order.
func rangeAt(it *p.Iterator, key string) map[string]string {
 got:=map[string]string{};valid:=it.SeekGE(b(key));must(it.Error())
 if valid {
  point,has:=it.HasPointAndRange();_ = point
  check(string(it.Key())>=key,"backwards range seek")
  if has {a,z:=it.RangeBounds();check(string(a)<=string(it.Key()) && string(it.Key())<string(z),"range bounds")
   if string(it.Key())==key {for _,kv:=range it.RangeKeys(){suffix:=string(kv.Suffix);_,dup:=got[suffix];check(!dup,"duplicate suffix");got[suffix]=string(kv.Value)}} else {check(string(a)>key,"missed covering range")}
  }
 }
 return got
}
func equalMappings(got,want map[string]string) bool {
 if len(got)!=len(want){return false};for k,v:=range want{x,ok:=got[k];if !ok||x!=v{return false}};return true
}
func ranges(d *p.DB,key string,want map[string]string){
 it,e:=d.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly});must(e)
 got:=rangeAt(it,key);check(equalMappings(got,want),"range contents");if len(got)>0{point,has:=it.HasPointAndRange();check(!point&&has,"ranges-only flags")};must(it.Close())
}
'''


ATOMIC = r'''
type ingestView struct { points map[string]string; ranges map[string]map[string]string }
func ingestState(d *p.DB, targets []string, maxPoints int) ingestView {
 it,e:=d.NewIter(nil); must(e)
 points:=map[string]string{}; steps:=0
 for valid:=it.First();valid;valid=it.Next() {
  steps++; check(steps<=maxPoints,"point traversal exceeded input size")
  points[string(it.Key())]=string(it.Value())
 }; must(it.Error())
 it.SetOptions(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges})
 mappings:=map[string]map[string]string{}
 for _,target:=range targets {
  mappings[target]=rangeAt(it,target)
 }
 must(it.Close()); return ingestView{points:points,ranges:mappings}
}
func atomicIngest(d *p.DB, targets []string, beforePoints,afterPoints map[string]string, beforeRanges,afterRanges map[string]map[string]string, update func() error) {
 maxPoints:=len(beforePoints)+len(afterPoints)
 before:=ingestView{points:beforePoints,ranges:beforeRanges}; after:=ingestView{points:afterPoints,ranges:afterRanges}
 check(reflect.DeepEqual(ingestState(d,targets,maxPoints),before),"unexpected state before ingestion")
 start:=make(chan struct{}); started:=make(chan struct{}); done:=make(chan error,1)
 go func(){ <-start; close(started); done<-update() }()
 close(start); <-started
 // Keep sampling until completion; every sample uses one point/range view.
 // The process execution budget bounds a stuck operation.
 for {
  state:=ingestState(d,targets,maxPoints)
  check(reflect.DeepEqual(state,before) || reflect.DeepEqual(state,after),fmt.Sprintf("partial atomic update: %+v",state))
  select {
  case err:=<-done:
   must(err); check(reflect.DeepEqual(ingestState(d,targets,maxPoints),after),"unexpected state after ingestion"); return
  default: runtime.Gosched()
  }
 }
}
'''


def test_ingest_updates_and_cleanup(tmp_path):
    run_probe(tmp_path, COMMON + ATOMIC + r'''
func main() {
 root:=os.Args[1]; d:=dbopen(root+"db",p.FormatNewest,false); defer func(){ must(d.Close()) }()
 must(d.Set(b("a"),b("old"),p.Sync));must(d.Set(b("n"),b("base"),p.Sync));must(d.Set(b("o"),b("removed"),p.Sync)); table(root+"1",s.TableFormatVelmorav1,"a"); table(root+"2",s.TableFormatVelmorav1,"z"); table(root+"empty",s.TableFormatVelmorav1); w:=writer(root+"3",s.TableFormatVelmorav2);must(w.Set(b("m"),b("new-m")));must(w.Merge(b("n"),b("+tail")));must(w.Delete(b("o")));must(w.RangeKeySet(b("m"),b("p"),b("s"),b("ingested")));must(w.Close())
 before:=map[string]string{"a":"old","n":"base","o":"removed"}; after:=map[string]string{"a":"new-a","m":"new-m","n":"base+tail","z":"new-z"}; targets:=[]string{"n"};beforeRanges:=map[string]map[string]string{"n":{}};afterRanges:=map[string]map[string]string{"n":{"s":"ingested"}}
 // More than one independently covered table must become visible together.
 atomicIngest(d,targets,before,after,beforeRanges,afterRanges,func() error {
  return d.Ingest(context.Background(),[]string{root+"2",root+"empty",root+"3",root+"1"})
 })
 value(d,"a","new-a"); value(d,"z","new-z")
 for _,f:=range []string{root+"1",root+"2",root+"3"} { _,e:=os.Stat(f); check(os.IsNotExist(e),"input not removed") }
 table(root+"empty2",s.TableFormatVelmorav1); must(d.Ingest(context.Background(),[]string{root+"empty2"})); value(d,"a","new-a"); value(d,"z","new-z"); value(d,"m","new-m");value(d,"n","base+tail");missing(d,"o");ranges(d,"n",map[string]string{"s":"ingested"})
 // The ingested update persists across reopening.
 must(d.Close()); d=dbopen(root+"db",p.FormatNewest,false)
 check(reflect.DeepEqual(ingestState(d,targets,4),ingestView{points:after,ranges:afterRanges}),"ingested data lost after reopening")
}
''', imports=("reflect", "runtime",))


def test_ingest_coverage_and_read_only(tmp_path):
    run_probe(tmp_path, COMMON + r'''
func main() {
 root:=os.Args[1]; d:=dbopen(root+"db",p.FormatNewest,false); ctx:=context.Background()
 table(root+"1",s.TableFormatVelmorav1,"a","c"); table(root+"2",s.TableFormatVelmorav1,"b","d")
 check(d.Ingest(ctx,[]string{root+"1",root+"2"})!=nil,"overlap accepted"); missing(d,"a"); missing(d,"b")
 table(root+"fresh",s.TableFormatVelmorav1,"a","c");table(root+"3",s.TableFormatVelmorav1,"c","e"); check(d.Ingest(ctx,[]string{root+"fresh",root+"3"})!=nil,"point endpoint accepted");missing(d,"c");missing(d,"e")
 for kind:=0;kind<2;kind++{prefix:=fmt.Sprintf("%s-overlap%d",root,kind);w:=writer(prefix+"range",s.TableFormatVelmorav2)
  if kind==0{must(w.DeleteRange(b("f"),b("h")))}else{must(w.RangeKeySet(b("f"),b("h"),b("s"),b("rejected")))};must(w.Close());table(prefix+"point",s.TableFormatVelmorav1,"g")
  check(d.Ingest(ctx,[]string{prefix+"point",prefix+"range"})!=nil,"interval interior overlap accepted");missing(d,"g");ranges(d,"g",map[string]string{})
 }
 w:=writer(root+"4",s.TableFormatVelmorav1); must(w.DeleteRange(b("f"),b("h"))); must(w.Close())
 table(root+"5",s.TableFormatVelmorav1,"h"); must(d.Ingest(ctx,[]string{root+"4",root+"5"})); value(d,"h","new-h"); must(d.Close())
 d=dbopen(root+"db",p.FormatNewest,true); defer d.Close(); table(root+"6",s.TableFormatVelmorav1,"z"); check(d.Ingest(ctx,[]string{root+"6"})!=nil,"read-only ingest accepted"); value(d,"h","new-h"); missing(d,"z")
}
''')


def test_excise_and_replace(tmp_path):
    run_probe(tmp_path, COMMON + ATOMIC + r'''
func main() {
 root:=os.Args[1]; ctx:=context.Background(); d:=dbopen(root+"db",p.FormatNewest,false); defer func(){ must(d.Close()) }()
 for _,k:=range []string{"a","b","c","d","e"} { must(d.Set(b(k),b("old-"+k),p.Sync)) }
 must(d.Excise(ctx,span("b","d"))); value(d,"a","old-a"); missing(d,"b"); missing(d,"c"); value(d,"d","old-d")
 must(d.RangeKeySet(b("a"),b("f"),b("s"),b("old"),p.Sync))
 w:=writer(root+"1",s.TableFormatVelmorav2); must(w.Set(b("c"),b("new-c"))); must(w.Set(b("d"),b("new-d"))); must(w.RangeKeySet(b("c"),b("e"),b("t"),b("new"))); must(w.Close())
 beforeRanges:=map[string]map[string]string{"b":{"s":"old"},"c":{"s":"old"},"d":{"s":"old"},"e":{"s":"old"}}
 afterRanges:=map[string]map[string]string{"b":{"s":"old"},"c":{"t":"new"},"d":{"t":"new"},"e":{"s":"old"}}
 targets:=[]string{"b","c","d","e"}; afterPoints:=map[string]string{"a":"old-a","c":"new-c","d":"new-d","e":"old-e"}
 // Concurrent readers are not sampled: the PRD promises only the completed result of the combined operation.
 check(reflect.DeepEqual(ingestState(d,targets,8),ingestView{points:map[string]string{"a":"old-a","d":"old-d","e":"old-e"},ranges:beforeRanges}),"unexpected state before excision")
 _,e:=d.IngestAndExcise(ctx,[]string{root+"1"},nil,nil,span("c","e")); must(e)
 check(reflect.DeepEqual(ingestState(d,targets,8),ingestView{points:afterPoints,ranges:afterRanges}),"unexpected state after excision")
 value(d,"a","old-a"); value(d,"c","new-c"); value(d,"d","new-d"); value(d,"e","old-e")
 ranges(d,"b",map[string]string{"s":"old"}); ranges(d,"c",map[string]string{"t":"new"}); ranges(d,"e",map[string]string{"s":"old"})
 // Both excisions and the combined ingestion persist across reopening.
 must(d.Close()); d=dbopen(root+"db",p.FormatNewest,false)
 check(reflect.DeepEqual(ingestState(d,targets,8),ingestView{points:afterPoints,ranges:afterRanges}),"excision or ingestion lost after reopening")
 missing(d,"b")
 // Excision is refused below major version 16 and accepted from 16 on.
 old:=dbopen(root+"old",p.FormatMajorVersion(15),false); must(old.Set(b("m"),b("v"),p.Sync)); check(old.Excise(ctx,span("a","z"))!=nil,"old format accepted"); value(old,"m","v"); must(old.Close())
 v16:=dbopen(root+"v16",p.FormatMajorVersion(16),false); must(v16.Set(b("m"),b("v"),p.Sync)); must(v16.Set(b("y"),b("v"),p.Sync)); must(v16.Excise(ctx,span("a","n"))); missing(v16,"m"); value(v16,"y","v"); must(v16.Close())
 cmp:=*p.DefaultComparer; cmp.Split=func(k []byte) int { for i,c:=range k { if c==':' { return i+1 } }; return len(k) }
 suffix,e:=p.Open(root+"suffix",&p.Options{FormatMajorVersion:p.FormatNewest,Comparer:&cmp}); must(e)
 must(suffix.Set(b("b:1"),b("v"),p.Sync)); check(suffix.Excise(ctx,span("a:1","c:"))!=nil,"suffixed start accepted"); check(suffix.Excise(ctx,span("a:","c:1"))!=nil,"suffixed end accepted"); value(suffix,"b:1","v"); must(suffix.Close())
}
''', imports=("reflect", "runtime",))


def test_same_table_point_precedence(tmp_path):
    run_probe(tmp_path, COMMON + r'''
func main() {
 root:=os.Args[1]; d:=dbopen(root+"db",p.FormatNewest,false); defer d.Close()
 must(d.Set(b("b"),b("old-b"),p.Sync)); must(d.Set(b("c"),b("old-c"),p.Sync))
 w:=writer(root+"1",s.TableFormatVelmorav1); must(w.Set(b("b"),b("new-b"))); must(w.DeleteRange(b("a"),b("d"))); must(w.Close())
 must(d.Ingest(context.Background(),[]string{root+"1"})); value(d,"b","new-b"); missing(d,"c")
 must(d.RangeKeySet(b("e"),b("h"),b("x"),b("old-x"),p.Sync)); must(d.RangeKeySet(b("e"),b("h"),b("y"),b("old-y"),p.Sync)); must(d.RangeKeySet(b("e"),b("h"),b("z"),b("old-z"),p.Sync))
 w=writer(root+"2",s.TableFormatVelmorav2); must(w.RangeKeySet(b("e"),b("h"),b("x"),b("new-x"))); must(w.RangeKeyUnset(b("e"),b("h"),b("y"))); must(w.RangeKeyDelete(b("e"),b("h"))); must(w.Close())
 must(d.Ingest(context.Background(),[]string{root+"2"})); ranges(d,"f",map[string]string{"x":"new-x"})
}
''')


def test_table_generation_boundaries(tmp_path):
    run_probe(tmp_path, COMMON + r'''
func main() {
 root:=os.Args[1]; ctx:=context.Background()
 for _,tc:=range []struct{version int; max,next s.TableFormat}{
  {13,s.TableFormatVelmorav3,s.TableFormatVelmorav4},{14,s.TableFormatVelmorav3,s.TableFormatVelmorav4},{15,s.TableFormatVelmorav4,s.TableFormatVelmorav5},{18,s.TableFormatVelmorav4,s.TableFormatVelmorav5},
  {19,s.TableFormatVelmorav5,s.TableFormatVelmorav6},{20,s.TableFormatVelmorav5,s.TableFormatVelmorav6},{21,s.TableFormatVelmorav6,s.TableFormatVelmorav7},{22,s.TableFormatVelmorav6,s.TableFormatVelmorav7},{23,s.TableFormatVelmorav7,s.TableFormatVelmorav8},{30,s.TableFormatVelmorav7,s.TableFormatVelmorav8},
 } {
  path:=fmt.Sprintf("%s-%d",root,tc.version); d:=dbopen(path+"db",p.FormatMajorVersion(tc.version),false)
  table(path+"ok",tc.max,"a"); must(d.Ingest(ctx,[]string{path+"ok"})); value(d,"a","new-a")
  table(path+"bad",tc.next,"b"); check(d.Ingest(ctx,[]string{path+"bad"})!=nil,"newer format accepted"); missing(d,"b"); value(d,"a","new-a"); must(d.Close())
 }
 d:=dbopen(root+"identitydb",p.FormatNewest,false); defer d.Close()
 for i:=0;i<2;i++ { path:=fmt.Sprintf("%s-identity%d",root,i); f,e:=vfs.Default.Create(path,vfs.WriteCategoryUnspecified); must(e)
  opts:=s.WriterOptions{TableFormat:s.TableFormatVelmorav1}; if i==0 { cmp:=*p.DefaultComparer; cmp.Name="unknown-order"; opts.Comparer=&cmp } else { opts.MergerName="unknown-merge" }
  w:=s.NewWriter(objstorageprovider.NewFileWritable(syncBeforeCloseFile{f}),opts); must(w.Set(b("x"),b("v"))); must(w.Close())
  check(d.Ingest(ctx,[]string{path})!=nil,"unknown identity accepted"); missing(d,"x")
  // FP-07.01/.06: configured identities are known, rather than universally forbidden.
  cmp:=*p.DefaultComparer;merger:=*p.DefaultMerger;if i==0{cmp.Name="unknown-order"}else{merger.Name="unknown-merge"}
  known,e:=p.Open(path+"-db",&p.Options{FormatMajorVersion:p.FormatNewest,Comparer:&cmp,Merger:&merger});must(e)
  // Refusal need not retain caller files; create a fresh table for the positive.
  f,e=vfs.Default.Create(path+"-known",vfs.WriteCategoryUnspecified);must(e);w=s.NewWriter(objstorageprovider.NewFileWritable(syncBeforeCloseFile{f}),opts);must(w.Set(b("x"),b("known-value")));must(w.Close())
  must(known.Ingest(ctx,[]string{path+"-known"}));value(known,"x","known-value");must(known.Close())
 }
}
''')
