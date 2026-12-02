# feature: F02
from F00_point_helpers import run_point_probe


def test_point_values_and_deletions(tmp_path):
    run_point_probe(tmp_path, r'''
func main() {
    db := openPointDB(os.Args[1], nil)
    expectMissing(db, "never-written")
    must(db.Delete([]byte("never-written"), p.Sync))
    expectMissing(db, "never-written")

    // Binary keys and values must retain their bytes, independently of neighbors.
    must(db.Set([]byte("\x00\xffkey"), []byte("\xff\x00first"), p.Sync))
    must(db.Set([]byte("\x00\xffkey\x00"), []byte("neighbor"), p.Sync))
    expectValue(db, "\x00\xffkey", "\xff\x00first")
    must(db.Set([]byte("\x00\xffkey"), []byte("replacement\x00"), p.Sync))
    expectValue(db, "\x00\xffkey", "replacement\x00")
    expectValue(db, "\x00\xffkey\x00", "neighbor")
    must(db.Set([]byte("\x00\xffkey"), []byte{}, p.Sync))
    expectValue(db, "\x00\xffkey", "")
    must(db.Delete([]byte("\x00\xffkey"), p.Sync))
    expectMissing(db, "\x00\xffkey")
    expectValue(db, "\x00\xffkey\x00", "neighbor")

    must(db.Set([]byte{}, []byte("empty-key-value"), p.Sync))
    expectValue(db, "", "empty-key-value")
    must(db.Set([]byte{}, []byte{}, p.Sync))
    expectValue(db, "", "")
    must(db.Delete([]byte{}, p.Sync))
    expectMissing(db, "")
    must(db.Set([]byte{}, []byte("revived"), p.Sync))
    expectValue(db, "", "revived")

    // Each single deletion has exactly one Set since the previous deletion.
    must(db.Set([]byte("once"), []byte("first"), p.Sync))
    expectValue(db, "once", "first")
    must(db.SingleDelete([]byte("once"), p.Sync))
    expectMissing(db, "once")
    must(db.Set([]byte("once"), []byte("second"), p.Sync))
    expectValue(db, "once", "second")
    must(db.SingleDelete([]byte("once"), p.Sync))
    expectMissing(db, "once")
    must(db.Delete([]byte("reset"), p.Sync))
    must(db.Set([]byte("reset"), []byte{}, p.Sync))
    expectValue(db, "reset", "")
    must(db.SingleDelete([]byte("reset"), p.Sync))
    expectMissing(db, "reset")
    expectValue(db, "", "revived")
    must(db.Close())
}
''')


def test_merges_and_point_range_deletion(tmp_path):
    run_point_probe(tmp_path, r'''
// This associative caller operation combines x and y as y followed by x.
type reverseMerge struct { value []byte }
func (s *reverseMerge) MergeNewer(value []byte) error { s.value=append(append([]byte(nil),value...),s.value...); return nil }
func (s *reverseMerge) MergeOlder(value []byte) error { s.value=append(s.value,value...); return nil }
func (s *reverseMerge) Finish(bool) ([]byte, io.Closer, error) { return s.value,nil,nil }
func expectRangeMapping(db *p.DB) {
    it, err := db.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly})
    must(err)
    // Read coverage, not a particular fragmentation or number of positions.
    for _, key := range []string{"a", "b", "c", "c\x00", "d"} {
        valid := it.SeekGE([]byte(key))
        must(it.Error())
        require(valid, "missing range-key coverage")
        start, end := it.RangeBounds()
        require(bytes.Compare(start, []byte(key)) <= 0 && bytes.Compare([]byte(key), end) < 0,
            "range mapping does not cover query")
        mappings := it.RangeKeys()
        require(len(mappings) == 1, "range-key mapping count changed")
        require(len(mappings[0].Suffix) == 0 && string(mappings[0].Value) == "range\x00value",
            "point-range deletion changed range-key contents")
    }
    must(it.Error())
    must(it.Close())
}
func main() {
    comparer := *p.DefaultComparer
    comparer.Split = func(key []byte) int { return len(key) }
    db := openPointDB(os.Args[1], &p.Options{Comparer:&comparer})
    must(db.Merge([]byte("m"), []byte("A"), p.Sync))
    expectValue(db, "m", "A")
    must(db.Merge([]byte("m"), []byte("\x00B"), p.Sync))
    expectValue(db, "m", "A\x00B")
    must(db.Flush())
    must(db.Merge([]byte("m"), []byte("C"), p.Sync))
    expectValue(db, "m", "A\x00BC")
    must(db.Set([]byte("m"), []byte("root"), p.Sync))
    expectValue(db, "m", "root")
    must(db.Merge([]byte("m"), []byte("D"), p.Sync))
    must(db.Merge([]byte("m"), []byte("E"), p.Sync))
    expectValue(db, "m", "rootDE")
    must(db.Delete([]byte("m"), p.Sync))
    expectMissing(db, "m")
    must(db.Merge([]byte("m"), []byte("F"), p.Sync))
    must(db.Merge([]byte("m"), []byte("G"), p.Sync))
    expectValue(db, "m", "FG")
    must(db.DeleteRange([]byte("m"), []byte("n"), p.Sync))
    expectMissing(db, "m")
    must(db.Merge([]byte("m"), []byte("H"), p.Sync))
    must(db.Merge([]byte("m"), []byte("I"), p.Sync))
    expectValue(db, "m", "HI")
    must(db.Set([]byte("m"), []byte("J"), p.Sync))
    must(db.Merge([]byte("m"), []byte("K"), p.Sync))
    expectValue(db, "m", "JK")

    for _, key := range []string{"a", "b", "c", "c\x00", "d", "e"} {
        must(db.Set([]byte(key), []byte("value:"+key), p.Sync))
        expectValue(db, key, "value:"+key)
    }
    must(db.RangeKeySet([]byte("a"), []byte("e"), nil, []byte("range\x00value"), p.Sync))
    expectRangeMapping(db)
    must(db.DeleteRange([]byte("b"), []byte("d"), p.Sync))
    expectValue(db, "a", "value:a")
    expectMissing(db, "b")
    expectMissing(db, "c")
    expectMissing(db, "c\x00")
    expectValue(db, "d", "value:d")
    expectValue(db, "e", "value:e")
    expectRangeMapping(db)
    must(db.Set([]byte("b"), []byte("new-start"), p.Sync))
    must(db.Set([]byte("c"), []byte{}, p.Sync))
    expectValue(db, "b", "new-start")
    expectValue(db, "c", "")
    expectMissing(db, "c\x00")
    expectRangeMapping(db)
    must(db.Close())

    merger := &p.Merger{Name:"caller-reversed-concatenation", Merge:func(_ []byte, value []byte) (p.ValueMerger, error) {
        return &reverseMerge{value:append([]byte(nil),value...)},nil
    }}
    db = openPointDB(os.Args[1]+"-custom", &p.Options{Merger:merger})
    must(db.Merge([]byte("total"), []byte("AB"), p.Sync))
    must(db.Merge([]byte("total"), []byte("cD"), p.Sync))
    expectValue(db, "total", "cDAB")
    must(db.Set([]byte("total"), []byte("base"), p.Sync)); must(db.Flush())
    must(db.Merge([]byte("total"), []byte("XY"), p.Sync))
    must(db.Merge([]byte("total"), []byte("z!"), p.Sync))
    expectValue(db, "total", "z!XYbase")
    must(db.Delete([]byte("total"), p.Sync))
    must(db.Merge([]byte("total"), []byte("reset"), p.Sync))
    must(db.Merge([]byte("total"), []byte("tail"), p.Sync))
    expectValue(db, "total", "tailreset")
    must(db.Close())
}
''')
