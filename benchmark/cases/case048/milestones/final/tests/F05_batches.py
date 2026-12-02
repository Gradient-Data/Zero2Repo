# feature: F05
from F05_helpers import run_batch_probe


def test_atomic_ordered_commit(tmp_path):
    run_batch_probe(tmp_path, r'''
func main() {
    db := openPointDB(os.Args[1], &p.Options{FormatMajorVersion:p.FormatNewest})
    before := map[string]string{"a":"old", "b":"gone", "c":"single", "d":"old", "e":"old", "f":"keep", "m":"base"}
    after := map[string]string{"a":"first+tail", "e":"reborn", "f":"keep", "m":"base+one+two"}
    for j:=0; j<256; j++ { k:=fmt.Sprintf("p%03d",j); before[k]="before"; after[k]="after" }
    for k,v := range before { must(db.Set([]byte(k),[]byte(v),p.Sync)) }
    must(db.RangeKeySet([]byte("ra"),[]byte("rg"),[]byte("x"),[]byte("old"),p.Sync))
    must(db.RangeKeySet([]byte("ra"),[]byte("rg"),[]byte("y"),[]byte("side"),p.Sync))
    oldRanges := map[string]map[string]string{}
    for _,k:=range []string{"ra","rb","rc","rd","re","rf"} { oldRanges[k]=map[string]string{"x":"old","y":"side"} }
    newRanges := map[string]map[string]string{
        "ra":{"x":"temp","y":"side"}, "rb":{"y":"side"}, "rc":{"x":"new","y":"side"},
        "rd":{"z":"final"}, "re":{"y":"side"}, "rf":{"x":"temp","y":"side"},
    }
    oldState:=batchState{before,oldRanges}; newState:=batchState{after,newRanges}
    batch:=db.NewBatch()
    must(batch.Set([]byte("a"),[]byte("first"),nil)); must(batch.Merge([]byte("a"),[]byte("+tail"),nil))
    must(batch.Delete([]byte("b"),nil)); must(batch.SingleDelete([]byte("c"),nil))
    must(batch.Merge([]byte("m"),[]byte("+one"),nil)); must(batch.Merge([]byte("m"),[]byte("+two"),nil))
    must(batch.Set([]byte("d"),[]byte("temporary"),nil)); must(batch.DeleteRange([]byte("d"),[]byte("f"),nil))
    must(batch.Set([]byte("e"),[]byte("reborn"),nil))
    must(batch.RangeKeySet([]byte("ra"),[]byte("rg"),[]byte("x"),[]byte("temp"),nil))
    must(batch.RangeKeyUnset([]byte("rb"),[]byte("rf"),[]byte("x"),nil))
    must(batch.RangeKeySet([]byte("rc"),[]byte("re"),[]byte("x"),[]byte("new"),nil))
    must(batch.RangeKeyDelete([]byte("rd"),[]byte("re"),nil))
    must(batch.RangeKeySet([]byte("rd"),[]byte("re"),[]byte("z"),[]byte("final"),nil))
    for j:=0; j<256; j++ { must(batch.Set([]byte(fmt.Sprintf("p%03d",j)),[]byte("after"),nil)) }
    observe:=func() batchState { it,err:=db.NewIter(nil); must(err); state:=batchWholeState(it,len(before)); must(it.Close()); return state }
    require(reflect.DeepEqual(observe(),oldState),"pending mutations escaped before commit")
    start:=make(chan struct{}); committed:=make(chan error,1)
    go func() { <-start; committed<-batch.Commit(p.Sync) }()
    close(start)
    // Every observation uses one iterator view for both points and ranges.
    // Bounded concurrent sampling cannot prove atomicity for every schedule.
    for j:=0; j<128; j++ { state:=observe(); require(reflect.DeepEqual(state,oldState) || reflect.DeepEqual(state,newState),fmt.Sprintf("partial commit: %v",state)) }
    must(<-committed); require(reflect.DeepEqual(observe(),newState),"committed state/order differs")
    must(batch.Close()); must(db.Close())
}
''')


def test_indexed_overlay_and_pending_only(tmp_path):
    run_batch_probe(tmp_path, r'''
func main() {
    db:=openPointDB(os.Args[1],&p.Options{FormatMajorVersion:p.FormatNewest})
    for k,v:=range map[string]string{"a":"db-a","b":"db-b","c":"db-c","d":"db-d","e":"db-e","m":"base","z":"db-only"} { must(db.Set([]byte(k),[]byte(v),p.Sync)) }
    must(db.RangeKeySet([]byte("ra"),[]byte("rg"),[]byte("x"),[]byte("base"),p.Sync))
    must(db.RangeKeySet([]byte("ra"),[]byte("rg"),[]byte("y"),[]byte("side"),p.Sync))
    b:=db.NewIndexedBatch()
    must(b.RangeKeySet([]byte("rb"),[]byte("rf"),[]byte("x"),[]byte("overlay"),nil))
    must(b.RangeKeyUnset([]byte("rc"),[]byte("re"),[]byte("x"),nil))
    must(b.RangeKeyDelete([]byte("rd"),[]byte("re"),nil))
    must(b.RangeKeySet([]byte("rd"),[]byte("re"),[]byte("z"),[]byte("pending"),nil))
    must(b.Set([]byte("a"),[]byte("pending"),nil)); must(b.Delete([]byte("b"),nil))
    must(b.Set([]byte("c"),[]byte("hidden"),nil)); must(b.DeleteRange([]byte("c"),[]byte("e"),nil))
    must(b.Set([]byte("d"),[]byte("revived"),nil))
    must(b.Merge([]byte("m"),[]byte("+one"),nil)); must(b.Merge([]byte("m"),[]byte("+two"),nil))
    must(b.Set([]byte("n"),[]byte("start"),nil)); must(b.Merge([]byte("n"),[]byte("+end"),nil))
    must(b.Set([]byte("q"),[]byte("discard"),nil)); must(b.Delete([]byte("q"),nil)); must(b.Merge([]byte("q"),[]byte("fresh"),nil))
    must(b.Set([]byte("s"),[]byte("once"),nil)); must(b.SingleDelete([]byte("s"),nil))
    overlay:=map[string]string{"a":"pending","d":"revived","e":"db-e","m":"base+one+two","n":"start+end","q":"fresh","z":"db-only"}
    for k,v:=range overlay { batchValue(b,k,v) }; for _,k:=range []string{"b","c","s","absent"} { batchMissing(b,k) }
    it,err:=b.NewIter(nil); must(err); batchExpectPoints(it,overlay); must(it.Close())
    it,err=b.NewBatchOnlyIter(context.Background(),nil); must(err)
    batchExpectPoints(it,map[string]string{"a":"pending","d":"revived","m":"+one+two","n":"start+end","q":"fresh"}); must(it.Close())
    for _,only:=range []bool{false,true} {
        if only { it,err=b.NewBatchOnlyIter(context.Background(),&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges}) } else { it,err=b.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges}) }; must(err)
        expected:=map[string]map[string]string{
            "ra":{"x":"base","y":"side"},"rb":{"x":"overlay","y":"side"},"rc":{"y":"side"},
            "rd":{"z":"pending"},"re":{"x":"overlay","y":"side"},"rf":{"x":"base","y":"side"},
        }
        if only { expected=map[string]map[string]string{"ra":{},"rb":{"x":"overlay"},"rc":{},"rd":{"z":"pending"},"re":{"x":"overlay"},"rf":{}} }
        for target,want:=range expected { batchExpectRange(it,target,want) }; must(it.Close())
    }
    expectValue(db,"a","db-a"); expectValue(db,"b","db-b"); expectValue(db,"m","base"); expectMissing(db,"n")
    plain:=db.NewBatch(); must(plain.Set([]byte("live"),[]byte("write"),nil))
    _,closer,err:=plain.Get([]byte("live")); if closer!=nil { must(closer.Close()) }; require(errors.Is(err,p.ErrNotIndexed),fmt.Sprintf("point read refusal: %v",err))
    it,err=plain.NewIter(nil); if it!=nil { must(it.Close()) }; require(errors.Is(err,p.ErrNotIndexed),fmt.Sprintf("iteration refusal: %v",err))
    it,err=plain.NewBatchOnlyIter(context.Background(),nil); if it!=nil { must(it.Close()) }; require(errors.Is(err,p.ErrNotIndexed),fmt.Sprintf("pending iteration refusal: %v",err))
    must(plain.Commit(p.Sync)); expectValue(db,"live","write")
    must(plain.Close()); must(b.Close()); must(db.Close())
}
''')


def test_refresh_reset_and_discard(tmp_path):
    run_batch_probe(tmp_path, r'''
func main() {
    db:=openPointDB(os.Args[1],&p.Options{FormatMajorVersion:p.FormatNewest})
    for k,v:=range map[string]string{"d":"database-d","e":"database-e","g":"database-g"} { must(db.Set([]byte(k),[]byte(v),p.Sync)) }; must(db.Flush())
    b:=db.NewIndexedBatch(); must(b.Set([]byte("c"),[]byte("batch-c"),nil)); must(b.DeleteRange([]byte("y"),[]byte("z"),nil))
    must(db.RangeKeySet([]byte("ra"),[]byte("rg"),[]byte("x"),[]byte("database-range"),p.Sync))
    must(b.RangeKeySet([]byte("rb"),[]byte("rf"),[]byte("x"),[]byte("batch-range"),nil))
    ranges,err:=b.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges}); must(err)
    batchExpectRange(ranges,"ra",map[string]string{"x":"database-range"}); batchExpectRange(ranges,"rc",map[string]string{"x":"batch-range"})
    pending,err:=b.NewBatchOnlyIter(context.Background(),nil); must(err)
    batchExpectPoints(pending,map[string]string{"c":"batch-c"})
    pendingRanges,err:=b.NewBatchOnlyIter(context.Background(),&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges}); must(err)
    batchExpectRange(pendingRanges,"ra",map[string]string{}); batchExpectRange(pendingRanges,"rc",map[string]string{"x":"batch-range"})
    it,err:=b.NewIter(nil); must(err)
    old:=map[string]string{"c":"batch-c","d":"database-d","e":"database-e","g":"database-g"}; batchExpectPoints(it,old)
    must(b.Set([]byte("b"),[]byte("batch-b"),nil)); must(b.Set([]byte("c"),[]byte("updated-c"),nil))
    must(b.DeleteRange([]byte("d"),[]byte("f"),nil)); must(b.Merge([]byte("g"),[]byte("+pending"),nil))
    must(db.Set([]byte("g"),[]byte("later-g"),p.Sync)); must(db.Set([]byte("h"),[]byte("later-h"),p.Sync))
    must(b.RangeKeyDelete([]byte("rc"),[]byte("re"),nil)); must(b.RangeKeySet([]byte("rd"),[]byte("re"),[]byte("y"),[]byte("fresh-range"),nil))
    must(db.RangeKeySet([]byte("ra"),[]byte("rg"),[]byte("x"),[]byte("later-range"),p.Sync))
    batchExpectRange(ranges,"ra",map[string]string{"x":"database-range"}); batchExpectRange(ranges,"rc",map[string]string{"x":"batch-range"})
    ranges.SetOptions(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges}); require(!ranges.Valid(),"range refresh retained position"); must(ranges.Error())
    batchExpectRange(ranges,"ra",map[string]string{"x":"database-range"}); batchExpectRange(ranges,"rb",map[string]string{"x":"batch-range"})
    batchExpectRange(ranges,"rc",map[string]string{}); batchExpectRange(ranges,"rd",map[string]string{"y":"fresh-range"}); batchExpectRange(ranges,"re",map[string]string{"x":"batch-range"}); must(ranges.Close())
    batchExpectPoints(pending,map[string]string{"c":"batch-c"})
    batchExpectRange(pendingRanges,"ra",map[string]string{}); batchExpectRange(pendingRanges,"rc",map[string]string{"x":"batch-range"})
    pending.SetOptions(&p.IterOptions{}); require(!pending.Valid(),"pending refresh retained position"); must(pending.Error())
    batchExpectPoints(pending,map[string]string{"b":"batch-b","c":"updated-c","g":"+pending"}); must(pending.Close())
    pendingRanges.SetOptions(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges}); require(!pendingRanges.Valid(),"pending range refresh retained position"); must(pendingRanges.Error())
    for target,want:=range map[string]map[string]string{"ra":{},"rb":{"x":"batch-range"},"rc":{},"rd":{"y":"fresh-range"},"re":{"x":"batch-range"},"rf":{}} { batchExpectRange(pendingRanges,target,want) }
    must(pendingRanges.Close())
    batchExpectPoints(it,old)
    require(it.SeekGE([]byte("c")),"missing pre-refresh position")
    it.SetOptions(&p.IterOptions{}); require(!it.Valid(),"refresh retained position"); must(it.Error())
    batchExpectPoints(it,map[string]string{"b":"batch-b","c":"updated-c","g":"database-g+pending"}); must(it.Close())
    must(db.RangeKeySet([]byte("ra"),[]byte("rg"),[]byte("x"),[]byte("durable"),p.Sync))
    must(b.RangeKeyDelete([]byte("ra"),[]byte("rg"),nil)); must(b.RangeKeySet([]byte("ra"),[]byte("rb"),[]byte("ghost"),[]byte("uncommitted"),nil))
    b.Reset()
    for _,k:=range []string{"b","c"} { batchMissing(b,k) }; batchValue(b,"d","database-d"); batchValue(b,"g","later-g")
    it,err=b.NewIter(nil); must(err); batchExpectPoints(it,map[string]string{"d":"database-d","e":"database-e","g":"later-g","h":"later-h"}); must(it.Close())
    it,err=b.NewBatchOnlyIter(context.Background(),nil); must(err); batchExpectPoints(it,map[string]string{}); must(it.Close())
    it,err=b.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges}); must(err); batchExpectRange(it,"ra",map[string]string{"x":"durable"}); must(it.Close())
    it,err=b.NewBatchOnlyIter(context.Background(),&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges}); must(err); batchExpectRange(it,"ra",map[string]string{}); must(it.Close())
    must(b.Set([]byte("reuse"),[]byte("new"),nil)); must(b.Commit(p.Sync)); must(b.Close())
    it,err=db.NewIter(nil); must(err); unchanged:=map[string]string{"d":"database-d","e":"database-e","g":"later-g","h":"later-h","reuse":"new"}; batchExpectPoints(it,unchanged); must(it.Close())
    it,err=db.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges}); must(err); batchExpectRange(it,"ra",map[string]string{"x":"durable"}); must(it.Close())
    discard:=db.NewIndexedBatch(); must(discard.RangeKeyDelete([]byte("ra"),[]byte("rg"),nil)); must(discard.DeleteRange([]byte("a"),[]byte("z"),nil)); must(discard.Set([]byte("ghost"),[]byte("uncommitted"),nil)); must(discard.Close())
    it,err=db.NewIter(nil); must(err); batchExpectPoints(it,unchanged); must(it.Close())
    it,err=db.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges}); must(err); batchExpectRange(it,"ra",map[string]string{"x":"durable"}); must(it.Close()); must(db.Close())
}
''')


def test_reported_size_limit(tmp_path):
    run_batch_probe(tmp_path, r'''
func tooLarge(b *p.Batch, keyLen,valueLen int) {
    var refusal any
    func() { defer func() { refusal=recover() }(); _=b.SetDeferred(keyLen,valueLen) }()
    err,ok:=refusal.(error); require(ok && errors.Is(err,p.ErrBatchTooLarge),fmt.Sprintf("expected too-large refusal, got %v",refusal))
}
func main() {
    const limit=4294967294
    db:=openPointDB(os.Args[1],nil)
    b:=db.NewIndexedBatch(); require(b.Len()>=0 && b.Len()<=limit,"invalid empty batch size")
    must(b.Set([]byte("seed"),[]byte("small"),nil))
    require(b.Len()>=len("seed")+len("small") && b.Len()<=limit,"reported size omits input bytes or exceeds limit")
    // Use the public length-based append entry; all reserved bytes are initialized.
    // A bounded payload exercises successful reservation without assuming record overhead.
    payload:=8<<20
    op:=b.SetDeferred(1,payload); require(len(op.Key)==1 && len(op.Value)==payload,"reservation slice lengths"); op.Key[0]='k'; for i:=range op.Value { op.Value[i]=byte(i%251+1) }; must(op.Finish())
    supplied:=len("seed")+len("small")+1+payload
    require(b.Len()>=supplied && b.Len()<=limit,"legal addition has incorrect size")

    v,closer,err:=b.Get([]byte("k")); must(err)
    require(len(v)==payload,"deferred length"); for i,x:=range v { require(x==byte(i%251+1),"deferred value was not retained") }; must(closer.Close())
    expectMissing(db,"k")
    // Total input bytes alone exceed the limit, even with zero or changing overhead.
    before:=b.Len(); tooLarge(b,1,int(limit)-supplied)
    require(b.Len()==before,"refused addition changed the reported size")
    batchValue(b,"seed","small"); v,closer,err=b.Get([]byte("k"));must(err);require(len(v)==payload,"refusal changed legal payload");for i,x:=range v{require(x==byte(i%251+1),"refusal changed retained bytes")};must(closer.Close());expectMissing(db,"seed");expectMissing(db,"k")
    must(b.Close())
    // The PRD fixes usable capacity independently of representation overhead.
    for _,indexed:=range []bool{false,true}{
    big:=db.NewBatch();if indexed{must(big.Close());big=db.NewIndexedBatch()};capacity:=int(uint64(limit)*99/100);large:=big.SetDeferred(1,capacity-1)
    require(len(large.Key)==1 && len(large.Value)==capacity-1,"large reservation lengths");large.Key[0]='L'
    for i:=range large.Value{large.Value[i]=byte(i%251+1)};must(large.Finish())
    require(big.Len()>=capacity&&big.Len()<=limit,"large legal payload size")
    if indexed{v,c,e:=big.Get([]byte("L"));must(e);require(len(v)==capacity-1,"large retained length");for i,x:=range v{require(x==byte(i%251+1),"large payload was not retained")};must(c.Close())}
    before=big.Len();tooLarge(big,1,int(limit)-capacity);require(big.Len()==before,"large refused addition changed size");must(big.Close())
    };expectMissing(db,"L");must(db.Close())
}
''')
