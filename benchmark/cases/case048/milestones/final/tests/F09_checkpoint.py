# feature: F09
from F00_point_helpers import run_point_probe


def test_checkpoint_contents_independence_and_existing_destination(tmp_path):
    run_point_probe(tmp_path, r'''
func checkpointFinal(path string){
 d:=openPointDB(path,&p.Options{ErrorIfNotExists:true});defer func(){must(d.Close())}()
 expectValue(d,"shared","before");expectValue(d,"retained","copy");expectValue(d,"copy-only","c");expectValue(d,"flushed","disk-new");expectValue(d,"merged","base+tail");expectMissing(d,"removed");expectMissing(d,"source-only")
 it,e:=d.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly});must(e);require(it.SeekGE([]byte("rm"))&&string(it.Key())=="rm","checkpoint child range position");must(it.Error());point,has:=it.HasPointAndRange();require(!point&&has,"checkpoint child range-only flags");a,z:=it.RangeBounds();pairs:=it.RangeKeys();require(string(a)<="rm"&&"rm"<string(z)&&len(pairs)==1&&string(pairs[0].Suffix)=="s"&&string(pairs[0].Value)=="range-before","checkpoint child range contents");must(it.Close())
}
func scenario(root string, syncWrites bool) {
    source := openPointDB(root+"-source", &p.Options{})
    writeOption := p.NoSync
    if syncWrites { writeOption = p.Sync }
    // Include durable table data and a newer table generation as well as WAL data.
    must(source.Set([]byte("flushed"), []byte("disk"), p.Sync))
    must(source.Set([]byte("removed"), []byte("old"), p.Sync))
    must(source.Set([]byte("merged"), []byte("base"), p.Sync))
    must(source.RangeKeySet([]byte("ra"), []byte("rz"), []byte("s"), []byte("range-before"), p.Sync))
    must(source.Flush())
    must(source.Set([]byte("flushed"), []byte("disk-new"), p.Sync))
    must(source.Delete([]byte("removed"), p.Sync))
    must(source.Merge([]byte("merged"), []byte("+tail"), p.Sync))
    must(source.Flush())
    must(source.Set([]byte("shared"), []byte("before"), writeOption))
    must(source.Set([]byte("retained"), []byte("original"), writeOption))
    empty:=root+"-empty";must(os.Mkdir(empty,0700));require(source.Checkpoint(empty)!=nil,"checkpoint accepted existing empty directory");entries,e:=os.ReadDir(empty);must(e);require(len(entries)==0,"refusal modified destination")
    dest := root+"-checkpoint"
    if syncWrites { must(source.Checkpoint(dest)) } else { must(source.Checkpoint(dest, p.WithFlushedWAL())) }
    copyDB := openPointDB(dest, &p.Options{})
    expectValue(copyDB, "shared", "before")
    expectValue(copyDB, "retained", "original")
    expectValue(copyDB, "flushed", "disk-new")
    expectValue(copyDB, "merged", "base+tail")
    expectMissing(copyDB, "removed")
    it,err:=copyDB.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly}); must(err)
    require(it.SeekGE([]byte("rm")),"checkpoint lost range mapping"); must(it.Error())
    a,z:=it.RangeBounds(); pairs:=it.RangeKeys()
    require(string(a)<="rm" && "rm"<string(z) && len(pairs)==1 && string(pairs[0].Suffix)=="s" && string(pairs[0].Value)=="range-before","checkpoint range contents")
    must(it.Close())
    must(source.Delete([]byte("flushed"), p.Sync))
    expectValue(copyDB, "flushed", "disk-new")
    must(source.Set([]byte("shared"), []byte("source"), p.Sync))
    must(source.Set([]byte("source-only"), []byte("s"), p.Sync))
    must(copyDB.Set([]byte("retained"), []byte("copy"), p.Sync))
    must(copyDB.Set([]byte("copy-only"), []byte("c"), p.Sync))
    expectValue(copyDB, "shared", "before")
    expectMissing(copyDB, "source-only")
    expectValue(source, "retained", "original")
    expectMissing(source, "copy-only")
    expectValue(source, "shared", "source")
    expectValue(copyDB, "retained", "copy")
    must(copyDB.Close())
    err = source.Checkpoint(dest)
    require(err != nil, "checkpoint accepted an existing destination")
    reopened := openPointDB(dest, &p.Options{})
    expectValue(reopened, "retained", "copy")
    expectValue(reopened, "copy-only", "c")
    expectValue(reopened, "flushed", "disk-new")
    expectValue(reopened, "merged", "base+tail")
    expectMissing(reopened, "removed")
    must(reopened.Close())
    must(source.Close())
    must(os.Rename(root+"-source",root+"-source-aside"))
    child:=exec.Command(os.Args[0],dest,"consume");out,e:=child.CombinedOutput();if e!=nil{panic(fmt.Sprintf("checkpoint child: %v\n%s",e,out))}
    completed:=false;for _,line:=range bytes.Split(out,[]byte{'\n'}){if string(line)=="PROBE_CHILD_COMPLETION"{completed=true}};require(completed,"checkpoint consumer did not complete")
}
func main() {
    if len(os.Args)>2 && os.Args[2]=="consume"{checkpointFinal(os.Args[1]);return}
    scenario(os.Args[1]+"-synced", true)
    scenario(os.Args[1]+"-flush", false)
}
''', imports=("os/exec",))
