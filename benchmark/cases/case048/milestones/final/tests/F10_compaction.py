# feature: F10
from statistics import median

from _helpers import allocated_bytes
from F06_sstable import run_probe
from F07_ingest import COMMON
from F08_snapshots import SNAPSHOT_CHECKS


def test_compaction_preserves_views_and_rejects_invalid_bounds(tmp_path):
    run_probe(tmp_path, COMMON + SNAPSHOT_CHECKS + r'''
func rangeview(r p.Reader, key, want string) {
 snapranges(r,key,map[string]string{"s":want})
}
func main() {
 d,e:=p.Open(os.Args[1]+"db",&p.Options{FormatMajorVersion:p.FormatNewest,DisableAutomaticCompactions:true}); must(e); defer func(){ must(d.Close()) }()
 must(d.Set(b("b"),b("old"),p.Sync)); must(d.Set(b("d"),b("keep"),p.Sync))
 must(d.RangeKeySet(b("a"),b("f"),b("s"),b("old-range"),p.Sync)); must(d.Flush())
 snap:=d.NewSnapshot()
 must(d.Set(b("b"),b("new"),p.Sync)); must(d.Delete(b("d"),p.Sync)); must(d.Set(b("e"),b("added"),p.Sync))
 must(d.RangeKeySet(b("a"),b("f"),b("s"),b("new-range"),p.Sync)); must(d.Flush())
 for i:=0;i<2;i++ {
  value(d,"b","new"); missing(d,"d"); value(d,"e","added"); rangeview(d,"c","new-range")
  snapvalue(snap,"b","old"); snapvalue(snap,"d","keep"); snapmissing(snap,"e"); rangeview(snap,"c","old-range")
  if i==0 { must(d.Compact(context.Background(),b("a"),b("z"),false)) }
 }
 check(d.Compact(context.Background(),b("b"),b("b"),false)!=nil,"equal bounds accepted")
 check(d.Compact(context.Background(),b("z"),b("a"),false)!=nil,"reversed bounds accepted")
 value(d,"b","new"); snapvalue(snap,"b","old")
 // The compacted current state is what a reopened database reads.
 must(snap.Close()); must(d.Close())
 d,e=p.Open(os.Args[1]+"db",&p.Options{FormatMajorVersion:p.FormatNewest,DisableAutomaticCompactions:true}); must(e)
 value(d,"b","new"); missing(d,"d"); value(d,"e","added"); rangeview(d,"c","new-range")
}
''')


def test_deleted_value_volume_after_full_compaction(tmp_path):
    source = COMMON + r'''
func payload(i,size int) []byte {
 v:=make([]byte,size); x:=uint32(i+1)
 for j:=range v { x^=x<<13; x^=x>>17; x^=x<<5; v[j]=byte(x) }
 return v
}
func workload(path string, size int) {
 opts:=&p.Options{FormatMajorVersion:p.FormatNewest,DisableAutomaticCompactions:true}
 d,e:=p.Open(path,opts); must(e)
 for i:=0;i<128;i++ {
  key:=fmt.Sprintf("k%04d",i)
  must(d.Set(b(key),payload(i,size),p.NoSync))
 }
 must(d.Flush()); must(d.Close())
 // Establish persisted input data before measuring its later reclamation.
 d,e=p.Open(path,opts); must(e)
 for i:=0;i<128;i++ {
  key:=fmt.Sprintf("k%04d",i); v,c,e:=d.Get(b(key)); must(e)
  check(bytes.Equal(v,payload(i,size)),"flushed workload value changed"); must(c.Close())
 }
 for i:=0;i<128;i++ { must(d.Delete(b(fmt.Sprintf("k%04d",i)),p.NoSync)) }
 must(d.Flush()); must(d.Compact(context.Background(),b("k"),b("l"),false)); must(d.Close())
 d,e=p.Open(path,opts); must(e)
 for i:=0;i<128;i++ { missing(d,fmt.Sprintf("k%04d",i)) }
 must(d.Close())
}
func main() { workload(os.Args[1]+"small",4096); workload(os.Args[1]+"large",40960) }
'''
    measurements = []
    for repetition in range(3):
        directory = tmp_path / str(repetition)
        directory.mkdir()
        run_probe(directory, source)
        measurements.append((allocated_bytes(directory / "tablesmall"),
                             allocated_bytes(directory / "tablelarge")))
    # Original, judge container filesystem: both workloads allocated 20480 bytes.
    small = median(pair[0] for pair in measurements)
    large = median(pair[1] for pair in measurements)
    assert large <= 2 * small, measurements

