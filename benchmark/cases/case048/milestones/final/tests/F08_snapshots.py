# feature: F08
from F06_sstable import run_probe
from F07_ingest import COMMON


SNAPSHOT_CHECKS = r'''
func snapranges(r p.Reader, key string, want map[string]string) {
 it,e:=r.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly}); must(e)
 got:=rangeAt(it,key)
 if len(got)>0{point,has:=it.HasPointAndRange();check(!point&&has,"snapshot ranges-only flags")}
 check(equalMappings(got,want),fmt.Sprintf("snapshot ranges at %q: got %v want %v",key,got,want));must(it.Close())
}

func snapvalue(r p.Reader, k, want string) {
 v,c,e:=r.Get(b(k)); must(e); check(string(v)==want,"snapshot value "+k); must(c.Close())
}
func snapmissing(r p.Reader, k string) {
 _,c,e:=r.Get(b(k)); if c!=nil { must(c.Close()) }; check(e==p.ErrNotFound,"snapshot missing "+k)
}
func contents(r p.Reader, lo, hi string, want map[string]string) {
 it,e:=r.NewIter(&p.IterOptions{LowerBound:b(lo),UpperBound:b(hi)}); must(e)
 got:=map[string]string{};steps:=0;last:="";for ok:=it.First();ok;ok=it.Next(){steps++;check(steps<=len(want),"snapshot traversal exceeded expected size");key:=string(it.Key());check(steps==1||last<key,"snapshot traversal not increasing");last=key;got[key]=string(it.Value())}; must(it.Error()); must(it.Close())
 check(len(got)==len(want),fmt.Sprintf("snapshot iteration: got %v want %v",got,want)); for k,v:=range want { x,ok:=got[k];check(ok&&x==v,"snapshot iteration "+k) }
}
'''


def test_ordinary_snapshot_writes_and_excision(tmp_path):
    run_probe(tmp_path, COMMON + SNAPSHOT_CHECKS + r'''
func main() {
 d:=dbopen(os.Args[1]+"db",p.FormatNewest,false); defer d.Close()
 for _,k:=range []string{"a","b","c","d"} { must(d.Set(b(k),b("old-"+k),p.Sync)) }; must(d.Flush())
 must(d.RangeKeySet(b("a"),b("e"),b("x"),b("old-range"),p.Sync))
 must(d.RangeKeySet(b("a"),b("e"),b("y"),b("side"),p.Sync))
 s:=d.NewSnapshot(); defer s.Close()
 must(d.RangeKeySet(b("b"),b("d"),b("x"),b("later"),p.Sync))
 must(d.RangeKeyUnset(b("c"),b("e"),b("y"),p.Sync))
 must(d.RangeKeyDelete(b("b"),b("c"),p.Sync))
 for _,k:=range []string{"a","b","c","d"} { snapranges(s,k,map[string]string{"x":"old-range","y":"side"}) }
 must(d.Set(b("a"),b("new-a"),p.Sync)); must(d.Delete(b("b"),p.Sync)); must(d.Set(b("e"),b("new-e"),p.Sync))
 snapvalue(s,"a","old-a"); snapvalue(s,"b","old-b"); snapmissing(s,"e")
 contents(s,"a","z",map[string]string{"a":"old-a","b":"old-b","c":"old-c","d":"old-d"})
 must(d.Excise(context.Background(),span("b","d"))); must(d.Flush())
 contents(s,"a","z",map[string]string{"a":"old-a","d":"old-d"})
 for _,k:=range []string{"a","d"} { snapranges(s,k,map[string]string{"x":"old-range","y":"side"}) }
 for _,k:=range []string{"b","c"} { snapranges(s,k,map[string]string{}) }
}
''')


def test_protected_snapshot_intervals_and_rejection(tmp_path):
    run_probe(tmp_path, COMMON + SNAPSHOT_CHECKS + r'''
func rejected(d *p.DB, ranges []p.KeyRange) (panicked bool) {
 var s *p.EventuallyFileOnlySnapshot
 func(){defer func(){if recover()!=nil{panicked=true}}();s=d.NewEventuallyFileOnlySnapshot(ranges)}()
 if !panicked && s!=nil{must(s.Close())};return panicked
}
func main() {
 d:=dbopen(os.Args[1]+"db",p.FormatNewest,false); defer d.Close()
 for _,k:=range []string{"a","b","c","d","e","f","g"} { must(d.Set(b(k),b("old-"+k),p.Sync)) }; must(d.Flush())
 must(d.RangeKeySet(b("a"),b("h"),b("s"),b("protected-range"),p.NoSync));must(d.Set(b("b"),b("captured-b"),p.NoSync))
 s:=d.NewEventuallyFileOnlySnapshot([]p.KeyRange{span("b","d"),span("e","g")}); defer s.Close()
 must(d.RangeKeyDelete(b("a"),b("h"),p.Sync))
 must(d.Set(b("b"),b("new-b"),p.Sync)); must(d.Delete(b("f"),p.Sync))
 must(d.Excise(context.Background(),span("a","h")))
 for _,k:=range []string{"b","c","e","f"} { want:="old-"+k;if k=="b"{want="captured-b"};snapvalue(s,k,want); snapranges(s,k,map[string]string{"s":"protected-range"}) }
 contents(s,"b","d",map[string]string{"b":"captured-b","c":"old-c"})
 contents(s,"e","g",map[string]string{"e":"old-e","f":"old-f"})
 missing(d,"b"); missing(d,"f")
 check(rejected(d,[]p.KeyRange{span("e","g"),span("a","c")}),"unordered ranges accepted")
 check(rejected(d,[]p.KeyRange{span("a","d"),span("c","f")}),"overlapping ranges accepted")
}
''')
