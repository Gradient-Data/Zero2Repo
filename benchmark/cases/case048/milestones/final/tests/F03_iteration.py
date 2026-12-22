# feature: F03
from F00_point_helpers import run_point_probe
from F03_helpers import run_iteration_probe


COMMON = r'''
func put(db *p.DB, key, value string) { must(db.Set([]byte(key), []byte(value), p.Sync)) }
func at(it *p.Iterator, ok bool, key, value string) {
    must(it.Error())
    require(ok && it.Valid(), "expected valid position")
    require(string(it.Key()) == key && string(it.Value()) == value, fmt.Sprintf("unexpected position %q=%q", it.Key(), it.Value()))
}
func exhausted(it *p.Iterator, ok bool) { require(!ok && !it.Valid(), "expected exhaustion"); must(it.Error()) }
'''


def test_positioning_and_bounds(tmp_path):
    run_point_probe(tmp_path, COMMON + r'''
func main() {
    db := openPointDB(os.Args[1], nil)
    for _, k := range []string{"a", "c", "e", "g"} { put(db,k,"v"+k) }
    it, err := db.NewIter(nil); must(err)
    require(!it.Valid(), "new iterator positioned")
    at(it,it.First(),"a","va"); at(it,it.Next(),"c","vc"); at(it,it.Next(),"e","ve")
    at(it,it.Prev(),"c","vc"); at(it,it.Last(),"g","vg")
    exhausted(it,it.Next()); at(it,it.Last(),"g","vg")
    at(it,it.SeekGE([]byte("b")),"c","vc"); at(it,it.SeekLT([]byte("e")),"c","vc")
    exhausted(it,it.SeekLT([]byte("a")))
    at(it,it.SeekGE([]byte("c")),"c","vc")
    it.SetBounds([]byte("c"),[]byte("g")); require(!it.Valid(), "bounds did not invalidate")
    at(it,it.First(),"c","vc"); at(it,it.Next(),"e","ve"); exhausted(it,it.Next())
    at(it,it.Last(),"e","ve"); at(it,it.Prev(),"c","vc"); exhausted(it,it.Prev())
    at(it,it.SeekGE([]byte("c")),"c","vc")
    it.SetBounds([]byte("a"),[]byte("e")); require(!it.Valid(), "bounds did not invalidate")
    at(it,it.SeekGE([]byte("a")),"a","va"); at(it,it.Last(),"c","vc")
    it.SetOptions(&p.IterOptions{LowerBound:[]byte("e"),UpperBound:[]byte("h")})
    require(!it.Valid(), "option replacement did not invalidate")
    at(it,it.First(),"e","ve"); at(it,it.Next(),"g","vg"); exhausted(it,it.Next())
    at(it,it.Last(),"g","vg"); at(it,it.Prev(),"e","ve"); exhausted(it,it.Prev())
    at(it,it.SeekGE([]byte("e")),"e","ve")
    it.SetOptions(&p.IterOptions{})
    require(!it.Valid(), "clearing options did not invalidate")
    at(it,it.First(),"a","va"); at(it,it.Last(),"g","vg")
    must(it.Close()); must(db.Close())
}
''')


def test_prefix_iteration(tmp_path):
    run_point_probe(tmp_path, COMMON + r'''
func main() {
    cmp := *p.DefaultComparer
    cmp.Split = func(k []byte) int { for n,b := range k { if b == ':' { return n+1 } }; return len(k) }
    db := openPointDB(os.Args[1], &p.Options{Comparer:&cmp})
    for _, k := range []string{"a:1","a:3","a:5","b:1"} { put(db,k,"v"+k) }
    it,err := db.NewIter(nil); must(err)
    at(it,it.SeekPrefixGE([]byte("a:2")),"a:3","va:3"); at(it,it.Next(),"a:5","va:5"); exhausted(it,it.Next())
    at(it,it.SeekGE([]byte("b:1")),"b:1","vb:1")
    at(it,it.SeekPrefixGE([]byte("a:1")),"a:1","va:1")
    at(it,it.First(),"a:1","va:1"); at(it,it.Next(),"a:3","va:3"); at(it,it.Next(),"a:5","va:5"); at(it,it.Next(),"b:1","vb:1"); exhausted(it,it.Next())
    at(it,it.SeekPrefixGE([]byte("a:1")),"a:1","va:1"); at(it,it.Last(),"b:1","vb:1")
    at(it,it.SeekPrefixGE([]byte("a:1")),"a:1","va:1")
    require(!it.Prev(), "reverse prefix movement succeeded"); require(it.Error()!=nil, "reverse prefix movement did not report failure")
    // Cleanup may repeat the already observed failure; preserve its diagnostic.
    if err:=it.Close(); err!=nil { fmt.Fprintln(os.Stderr,err) }; must(db.Close())
}
''')


def test_clones_and_stable_view(tmp_path):
    run_iteration_probe(tmp_path, COMMON + r'''
func main() {
    db := openPointDB(os.Args[1], &p.Options{FormatMajorVersion:p.FormatNewest})
    for _, k := range []string{"a","b","c","d"} { put(db,k,"old"+k) }; must(db.Flush())
    it,err := db.NewIter(&p.IterOptions{LowerBound:[]byte("b"),UpperBound:[]byte("d")}); must(err)
    at(it,it.First(),"b","oldb")
    put(db,"b","newb"); put(db,"e","newe")
    f,err := vfs.Default.Create(os.Args[1]+"-ingest", vfs.WriteCategoryUnspecified); must(err)
    w := sstable.NewWriter(objstorageprovider.NewFileWritable(syncBeforeCloseFile{f}), sstable.WriterOptions{})
    must(w.Set([]byte("f"),[]byte("newf"))); must(w.Close())
    must(db.Ingest(context.Background(), []string{os.Args[1]+"-ingest"}))
    _,err = db.IngestAndExcise(context.Background(),nil,nil,nil,p.KeyRange{Start:[]byte("c"),End:[]byte("d")}); must(err)
    clone,err := it.Clone(p.CloneOptions{}); must(err); require(!clone.Valid(), "clone positioned")
    at(clone,clone.First(),"b","oldb"); at(clone,clone.Next(),"c","oldc"); exhausted(clone,clone.Next())
    at(it,it.Next(),"c","oldc"); at(clone,clone.First(),"b","oldb"); at(it,it.Prev(),"b","oldb")
    replacement,err := it.Clone(p.CloneOptions{IterOptions:&p.IterOptions{}}); must(err)
    require(!replacement.Valid(), "replacement clone positioned")
    at(replacement,replacement.First(),"a","olda"); at(replacement,replacement.Last(),"d","oldd")
    expectValue(db,"b","newb"); expectMissing(db,"c"); expectValue(db,"f","newf")
    must(replacement.Close()); must(clone.Close()); must(it.Close()); must(db.Close())
}
''')


def test_point_filter(tmp_path):
    run_point_probe(tmp_path, COMMON + r'''
func main() {
    db := openPointDB(os.Args[1],nil)
    for _,k := range []string{"a","b","c","d"} { put(db,k,"v"+k) }
    it,err := db.NewIter(&p.IterOptions{SkipPoint:func(k []byte) bool { return string(k)=="b" || string(k)=="d" }}); must(err)
    at(it,it.First(),"a","va"); at(it,it.Next(),"c","vc"); exhausted(it,it.Next())
    at(it,it.SeekGE([]byte("b")),"c","vc"); at(it,it.Last(),"c","vc"); at(it,it.Prev(),"a","va")
    expectValue(db,"b","vb"); expectValue(db,"d","vd"); must(it.Close()); must(db.Close())
}
''')


def test_durable_iteration(tmp_path):
    run_point_probe(tmp_path, COMMON + r'''
func rejected(reader p.Reader) bool {
    var it *p.Iterator; var err error; panicked:=false
    func(){ defer func(){ if recover()!=nil { panicked=true } }(); it,err=reader.NewIter(&p.IterOptions{OnlyReadGuaranteedDurable:true}) }()
    if panicked || err!=nil { return true }
    require(it!=nil,"durable refusal returned nil iterator without error")
    func(){ defer func(){ if recover()!=nil { panicked=true } }(); it.First() }()
    failed:=panicked || it.Error()!=nil
    if err:=it.Close(); err!=nil { fmt.Fprintln(os.Stderr,err) }
    return failed
}
func main() {
    db := openPointDB(os.Args[1],nil)
    put(db,"a","flushed"); put(db,"b","flushed"); must(db.Flush())
    put(db,"a","synced"); put(db,"b","synced")
    must(db.Set([]byte("b"),[]byte("unsynced"),p.NoSync)); must(db.Set([]byte("c"),[]byte("unsynced"),p.NoSync))
    it,err := db.NewIter(&p.IterOptions{OnlyReadGuaranteedDurable:true}); must(err)
    require(it.First(), "missing flushed state"); must(it.Error())
    require(string(it.Key())=="a", "invalid durable first key"); a:=string(it.Value())
    require(it.Next(),"missing durable b"); must(it.Error()); require(string(it.Key())=="b","invalid durable second key"); b:=string(it.Value())
    require((a=="flushed" && b=="flushed") || (a=="synced" && b=="flushed") || (a=="synced" && b=="synced"),"fractured durable history")
    exhausted(it,it.Next()); must(it.Close())
    readable := func(reader p.Reader) {
        it,err := reader.NewIter(nil); must(err); at(it,it.First(),"a","synced"); must(it.Close())
    }
    batch := db.NewIndexedBatch(); readable(batch); require(rejected(batch), "batch accepted durable option"); must(batch.Close())
    snap := db.NewSnapshot(); readable(snap); require(rejected(snap), "snapshot accepted durable option"); must(snap.Close())
    must(db.Flush()); it,err = db.NewIter(&p.IterOptions{OnlyReadGuaranteedDurable:true}); must(err)
    at(it,it.First(),"a","synced"); at(it,it.Next(),"b","unsynced"); at(it,it.Next(),"c","unsynced"); exhausted(it,it.Next())
    must(it.Close()); must(db.Close())
}
''')
