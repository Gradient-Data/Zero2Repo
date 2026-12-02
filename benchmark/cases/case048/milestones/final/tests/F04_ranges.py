# feature: F04
from F00_point_helpers import run_point_probe


COMMON = r'''
var rangeCompare=bytes.Compare
func sameMappings(a,b map[string]string) bool { if len(a)!=len(b){return false}; for k,v:=range b { x,ok:=a[k]; if !ok || x!=v{return false} };return true }
func finite(k string) string { return "finite"+string(make([]byte,int(k[0]-'a'))) }

func rangePosition(it *p.Iterator, target, start, end string, want map[string]string) string {
    require(it.SeekGE([]byte(target)), "missing range position"); must(it.Error())
    require(string(it.Key()) == target, "seek did not stop at target")
    _, hasRange := it.HasPointAndRange(); require(hasRange, "missing range")
    a,b := it.RangeBounds()
    require(rangeCompare([]byte(start),a)<=0 && rangeCompare(a,[]byte(target))<=0 && rangeCompare([]byte(target),b)<0 && rangeCompare(b,[]byte(end))<=0, fmt.Sprintf("bounds %q %q",a,b))
    got := map[string]string{}; for _, kv := range it.RangeKeys() { _,duplicate:=got[string(kv.Suffix)]; require(!duplicate,"duplicate suffix"); got[string(kv.Suffix)] = string(kv.Value) }
    require(len(got)==len(want), fmt.Sprintf("range keys: %v",got))
    for k,v := range want { actual,present:=got[k]; require(present && actual==v, fmt.Sprintf("range keys: %v",got)) }
    return string(b)
}
func rangeAt(it *p.Iterator, target, start, end string, want map[string]string) {
    // Check complete semantic coverage while accepting any equivalent subdivision.
    if len(start)>=6 && start[:6]=="finite" { for pos:=start;pos<end; { pos=rangePosition(it,pos,start,end,want) } } else { rangePosition(it,start,start,end,want) }
    rangePosition(it,target,start,end,want)
}
func nextDelimitedPrefix(dst, prefix []byte) []byte {
    dst=append(dst,prefix...)
    if len(prefix)>0 && prefix[len(prefix)-1]==':' { dst[len(dst)-1]++ } else { dst=append(dst,0) }
    return dst
}
func setRange(db *p.DB, a,b,s,v string) { must(db.RangeKeySet([]byte(a),[]byte(b),[]byte(s),[]byte(v),p.Sync)) }
func openRange(path string, cmp *p.Comparer) *p.DB {
    rangeCompare=bytes.Compare
    if cmp!=nil { rangeCompare=func(a,b []byte)int { split:=cmp.Split; if split==nil{return bytes.Compare(a,b)}; x,y:=split(a),split(b); if c:=bytes.Compare(a[:x],b[:y]);c!=0{return c}; order:=cmp.ComparePointSuffixes;if order==nil{order=bytes.Compare};return order(a[x:],b[y:]) } }
    return openPointDB(path,&p.Options{FormatMajorVersion:p.FormatNewest,Comparer:cmp})
}
'''


def test_range_mutations(tmp_path):
    run_point_probe(tmp_path, COMMON + r'''
func main() {
    db:=openRange(os.Args[1],nil)
    must(db.Set([]byte(finite("e")),[]byte("point"),p.Sync))
    setRange(db,finite("a"),finite("g"),"x","old"); setRange(db,finite("c"),finite("e"),"x","new"); setRange(db,finite("b"),finite("f"),"y","other")
    it,err:=db.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly}); must(err)
    rangeAt(it,finite("a"),finite("a"),finite("b"),map[string]string{"x":"old"})
    rangeAt(it,finite("b"),finite("b"),finite("c"),map[string]string{"x":"old","y":"other"})
    rangeAt(it,finite("d"),finite("c"),finite("e"),map[string]string{"x":"new","y":"other"})
    rangeAt(it,finite("e"),finite("e"),finite("f"),map[string]string{"x":"old","y":"other"}); must(it.Close())
    must(db.RangeKeyUnset([]byte(finite("c")),[]byte(finite("f")),[]byte("x"),p.Sync))
    must(db.RangeKeyDelete([]byte(finite("d")),[]byte(finite("e")),p.Sync))
    it,err=db.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly}); must(err)
    rangeAt(it,finite("b"),finite("b"),finite("c"),map[string]string{"x":"old","y":"other"})
    rangeAt(it,finite("c"),finite("c"),finite("d"),map[string]string{"y":"other"})
    require(it.SeekGE([]byte(finite("d"))) && string(it.Key())==finite("e"), "deleted interval remains"); must(it.Error())
    rangeAt(it,finite("e"),finite("e"),finite("f"),map[string]string{"y":"other"})
    rangeAt(it,finite("f"),finite("f"),finite("g"),map[string]string{"x":"old"})
    must(it.Close())
    // Traversal in both directions visits the start of every visible interval;
    // each position reports an enclosing interval with exactly its mappings.
    visible:=[]struct{ start,end string; want map[string]string }{
        {finite("a"),finite("b"),map[string]string{"x":"old"}},{finite("b"),finite("c"),map[string]string{"x":"old","y":"other"}},
        {finite("c"),finite("d"),map[string]string{"y":"other"}},{finite("e"),finite("f"),map[string]string{"y":"other"}},{finite("f"),finite("g"),map[string]string{"x":"old"}},
    }
    it,err=db.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly}); must(err)
    for _,forward:=range []bool{true,false} {
        seen:=map[string]bool{}; prev:=""
        ok:=it.First(); if !forward { ok=it.Last() }
        for ; ok; {
            key:=string(it.Key()); require(len(seen)<7,"too many finite-domain positions"); _,duplicate:=seen[key]; require(!duplicate,"repeated position"); seen[key]=true
            if prev!="" { require((forward && key>prev) || (!forward && key<prev),"traversal order") }; prev=key
            a,z:=it.RangeBounds(); got:=map[string]string{}; for _,kv:=range it.RangeKeys() { _,duplicate:=got[string(kv.Suffix)]; require(!duplicate,"duplicate suffix"); got[string(kv.Suffix)]=string(kv.Value) }
            matched:=false
            for _,v:=range visible { if v.start<=string(a) && string(z)<=v.end && string(a)<=key && key<string(z) && sameMappings(got,v.want) { matched=true } }
            require(matched,fmt.Sprintf("position %q bounds %q-%q mappings %v",key,a,z,got))
            if forward { ok=it.Next() } else { ok=it.Prev() }
        }
        must(it.Error())
        for _,v:=range visible { require(seen[v.start],fmt.Sprintf("traversal skipped interval start %q",v.start)) }
    }
    expectValue(db,finite("e"),"point"); must(it.Close())
    // The optional empty suffix is an independent mapping, not a wildcard.
    must(db.RangeKeySet([]byte(finite("a")),[]byte(finite("c")),nil,[]byte("unsuffixed"),p.Sync))
    it,err=db.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly}); must(err)
    rangeAt(it,finite("a"),finite("a"),finite("b"),map[string]string{"":"unsuffixed","x":"old"})
    rangeAt(it,finite("b"),finite("b"),finite("c"),map[string]string{"":"unsuffixed","x":"old","y":"other"}); must(it.Close())
    must(db.RangeKeyUnset([]byte(finite("b")),[]byte(finite("c")),nil,p.Sync))
    it,err=db.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly}); must(err)
    rangeAt(it,finite("a"),finite("a"),finite("b"),map[string]string{"":"unsuffixed","x":"old"})
    rangeAt(it,finite("b"),finite("b"),finite("c"),map[string]string{"x":"old","y":"other"})
    expectValue(db,finite("e"),"point"); must(it.Close()); must(db.Close())
}
''')


def test_range_iteration_and_seek(tmp_path):
    run_point_probe(tmp_path, COMMON + r'''
func main() {
    cmp:=*p.DefaultComparer
    cmp.Split=func(k []byte) int { for i,b:=range k { if b==':' { return i+1 } }; return len(k) }
    cmp.ImmediateSuccessor=nextDelimitedPrefix
    db:=openRange(os.Args[1],&cmp)
    setRange(db,"a:","c:","s","v"); must(db.Set([]byte("b:2"),[]byte("point"),p.Sync))
    it,err:=db.NewIter(nil); must(err)
    require(it.First() && string(it.Key())=="b:2", "default point iteration"); point,rng:=it.HasPointAndRange(); require(point && !rng,"default type")
    require(!it.Next(),"unexpected default position"); must(it.Error()); must(it.Close())
    it,err=db.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges,LowerBound:[]byte("a:5"),UpperBound:[]byte("b:9")}); must(err)
    require(it.First() && string(it.Key())=="a:5", "missing bounded range start")
    point,rng=it.HasPointAndRange(); require(!point && rng,"range-only position")
    rangeAt(it,"a:7","a:5","b:9",map[string]string{"s":"v"})
    rangeAt(it,"b:2","a:5","b:9",map[string]string{"s":"v"}); point,rng=it.HasPointAndRange(); require(point && rng && string(it.Value())=="point","combined position")
    must(it.Close())
    it,err=db.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly}); must(err)
    require(it.SeekPrefixGE([]byte("b:1")),"prefix seek missing range"); must(it.Error())
    a,b:=it.RangeBounds(); upper:=cmp.ImmediateSuccessor(nil,[]byte("b:")); require("b:"<=string(a) && string(a)<="b:1" && "b:1"<string(b) && bytes.Compare(b,upper)<=0,fmt.Sprintf("prefix bounds %q %q",a,b))
    require(string(it.Key())=="b:1" && len(it.RangeKeys())==1 && string(it.RangeKeys()[0].Suffix)=="s" && string(it.RangeKeys()[0].Value)=="v","prefix range")
    must(it.Close()); must(db.Close())
}
''')


def test_range_masking(tmp_path):
    run_point_probe(tmp_path, COMMON + r'''
func rejectsMask(db *p.DB, typ p.IterKeyType) bool {
    var it *p.Iterator; var err error; refused:=false
    func(){ defer func(){if recover()!=nil {refused=true}}(); it,err=db.NewIter(&p.IterOptions{KeyTypes:typ,RangeKeyMasking:p.RangeKeyMasking{Suffix:[]byte("3")}}) }()
    if it!=nil { must(it.Close()) }; return refused || err!=nil
}
// A bounded observation at semantic positions accepts arbitrary subdivision.
func maskPosition(it *p.Iterator, points map[string]bool, want map[string]string, lo,hi string) {
    must(it.Error()); point,rng:=it.HasPointAndRange()
    require(point || rng,"empty position")
    if point { require(points[string(it.Key())],"unexpected or masked point"); require(string(it.Value())=="v"+string(it.Key()),"masked-view value") }
    if rng { a,z:=it.RangeBounds(); require(rangeCompare([]byte(lo),a)<=0 && rangeCompare(a,it.Key())<=0 && rangeCompare(it.Key(),z)<0 && rangeCompare(z,[]byte(hi))<=0,"mask range bounds")
      got:=map[string]string{}; for _,kv:=range it.RangeKeys(){ _,dup:=got[string(kv.Suffix)]; require(!dup,"duplicate mask suffix"); got[string(kv.Suffix)]=string(kv.Value) }; require(sameMappings(got,want),"mask mappings") }
}
func maskSamples(it *p.Iterator, keys []string, points map[string]bool, want map[string]string, lo,hi string) {
    require(it.First(),"missing first masked position"); maskPosition(it,points,want,lo,hi)
    require(it.Last(),"missing last masked position"); maskPosition(it,points,want,lo,hi)
    for _,key:=range keys {
      require(it.SeekGE([]byte(key)),"missing masked coverage"); require(string(it.Key())==key,"masked seek target"); maskPosition(it,points,want,lo,hi)
      pt,rg:=it.HasPointAndRange(); require(pt==points[key] && rg,"incorrect masking")
      if it.Next() { maskPosition(it,points,want,lo,hi); require(string(it.Key())!=key,"Next did not progress") }; must(it.Error())
      require(it.SeekGE([]byte(key)),"missing masked position")
      if it.Prev() { maskPosition(it,points,want,lo,hi); require(string(it.Key())!=key,"Prev did not progress") }; must(it.Error())
    }
}
func main() {
    cmp:=*p.DefaultComparer
    cmp.Split=func(k []byte) int { for i,b:=range k { if b==':' { return i+1 } }; return len(k) }
    suffixOrder:=func(a,b []byte) int { if len(a)==0 || len(b)==0 { return bytes.Compare(a,b) }; return -bytes.Compare(a,b) }
    cmp.CompareRangeSuffixes=suffixOrder; cmp.ComparePointSuffixes=suffixOrder; cmp.Compare=nil; cmp.Equal=nil
    cmp.ImmediateSuccessor=nextDelimitedPrefix
    db:=openRange(os.Args[1],&cmp)
    for _,k:=range []string{"a:","b:1","c:2","d:3","e:4"} { must(db.Set([]byte(k),[]byte("v"+k),p.Sync)) }
    setRange(db,"a:","f:","2","mask")
    for _,typ:=range []p.IterKeyType{p.IterKeyTypePointsOnly,p.IterKeyTypeRangesOnly} {
        require(rejectsMask(db,typ),"invalid masking accepted")
    }
    for _,tc:=range []struct{ threshold string; points map[string]bool }{
        {"3",map[string]bool{"a:":true,"c:2":true,"d:3":true,"e:4":true}},
        {"1",map[string]bool{"a:":true,"b:1":true,"c:2":true,"d:3":true,"e:4":true}},
    } {
        it,err:=db.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges,RangeKeyMasking:p.RangeKeyMasking{Suffix:[]byte(tc.threshold)}}); must(err)
        maskSamples(it,[]string{"a:","b:1","c:2","d:3","e:4"},tc.points,map[string]string{"2":"mask"},"a:","f:"); must(it.Close())
    }
    for _,k:=range []string{"a:","b:1","c:2","d:3","e:4"} { expectValue(db,k,"v"+k) }
    must(db.Close())
    cmp.CompareRangeSuffixes=bytes.Compare; cmp.ComparePointSuffixes=bytes.Compare
    db=openRange(os.Args[1]+"-default",&cmp)
    for _,k:=range []string{"a:1","b:2","c:3"} { must(db.Set([]byte(k),[]byte("v"+k),p.Sync)) }
    setRange(db,"a:","d:","2","mask")
    it,err:=db.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges,RangeKeyMasking:p.RangeKeyMasking{Suffix:[]byte{}}}); must(err)
    visible:=map[string]bool{"a:1":true,"b:2":true}
    maskSamples(it,[]string{"a:1","b:2","c:3"},visible,map[string]string{"2":"mask"},"a:","d:")
    expectValue(db,"c:3","vc:3"); must(it.Close())
    // The first covering suffix is below the threshold. A later suffix must
    // still mask, in both directions and during absolute positioning.
    setRange(db,"a:","d:","0","below-threshold")
    it,err=db.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges,RangeKeyMasking:p.RangeKeyMasking{Suffix:[]byte("1")}}); must(err)
    maskSamples(it,[]string{"a:1","b:2","c:3"},visible,map[string]string{"0":"below-threshold","2":"mask"},"a:","d:")
    require(it.SeekGE([]byte("c:3")),"seek lost covering range"); must(it.Error())
    point,rng:=it.HasPointAndRange(); require(!point && rng && string(it.Key())=="c:3","seek exposed masked point")
    require(it.SeekLT([]byte("d:")),"reverse seek lost visible point"); must(it.Error())
    maskPosition(it,visible,map[string]string{"0":"below-threshold","2":"mask"},"a:","d:")
    require("b:2"<=string(it.Key()) && string(it.Key())<"d:","reverse seek skipped visible point")
    // There is no byte string strictly between a key and that key plus zero.
    require(it.SeekLT([]byte("b:2\x00")),"reverse seek lost adjacent point"); point,_=it.HasPointAndRange(); require(point && string(it.Key())=="b:2","reverse seek skipped adjacent visible point")
    expectValue(db,"c:3","vc:3"); must(it.Close()); must(db.Close())
    cmp.ComparePointSuffixes=func(a,b []byte) int { if len(a)==0 || len(b)==0{return bytes.Compare(a,b)}; return bytes.Compare(a[:1],b[:1]) }
    cmp.CompareRangeSuffixes=bytes.Compare; cmp.Compare=nil; cmp.Equal=nil; cmp.AbbreviatedKey=func([]byte)uint64{return 0}
    db=openRange(os.Args[1]+"-refined",&cmp); must(db.Set([]byte("b:2B"),[]byte("vb:2B"),p.Sync)); setRange(db,"a:","d:","2A","mask")
    it,err=db.NewIter(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges,RangeKeyMasking:p.RangeKeyMasking{Suffix:[]byte("2A")}}); must(err)
    require(it.SeekGE([]byte("b:2B")),"refined range absent"); point,rng=it.HasPointAndRange(); require(!point && rng,"range refinement or threshold equality ignored")
    rangePosition(it,"b:2B","a:","d:",map[string]string{"2A":"mask"}); expectValue(db,"b:2B","vb:2B"); must(it.Close()); must(db.Close())
    // Complete bidirectional masked walks over a finite domain. The nonempty
    // suffixes are consecutive zero extensions; there are no intervening keys.
    for _,reverse:=range []bool{false,true} {
      c:=*p.DefaultComparer; c.Split=func(k []byte)int {if len(k)==0{return 0};return 1}; c.Compare=nil;c.Equal=nil;c.AbbreviatedKey=func([]byte)uint64{return 0}
      order:=func(a,b []byte)int {if len(a)==0 || len(b)==0{return bytes.Compare(a,b)}; if reverse{return -bytes.Compare(a,b)};return bytes.Compare(a,b)}
      c.ComparePointSuffixes=order;c.CompareRangeSuffixes=order
      db=openRange(fmt.Sprintf("%s-finite-%t",os.Args[1],reverse),&c)
      key:=func(n int)string{return "k"+string(make([]byte,n))}
      for n:=1;n<=5;n++ {must(db.Set([]byte(key(n)),[]byte("v"+key(n)),p.Sync))}
      setRange(db,"j","l",string(make([]byte,3)),"mask")
      lo,hi,threshold:=key(1),key(5),string(make([]byte,3)); want:=map[string]bool{key(1):true,key(2):true,key(3):true}
      if reverse {lo,hi,threshold=key(5),key(1),string(make([]byte,4));want=map[string]bool{key(5):true,key(4):true,key(3):true}}
      it,err=db.NewIter(&p.IterOptions{LowerBound:[]byte(lo),UpperBound:[]byte(hi),KeyTypes:p.IterKeyTypePointsAndRanges,RangeKeyMasking:p.RangeKeyMasking{Suffix:[]byte(threshold)}});must(err)
      for _,forward:=range []bool{true,false} {
        seen:=map[string]bool{}; positions:=map[string]bool{}; previous:=""; valid:=it.First();if !forward{valid=it.Last()}
        for valid { k:=string(it.Key());require(len(positions)<4 && !positions[k],"finite mask traversal did not progress");positions[k]=true
          if previous!="" { comparison:=order([]byte(previous[1:]),[]byte(k[1:]));require((forward && comparison<0)||(!forward && comparison>0),"finite masked traversal order") }; previous=k
          point,rng:=it.HasPointAndRange();require(rng,"finite range missing");a,z:=it.RangeBounds(); require(len(a)>0 && len(z)>0,"finite range bounds missing"); require(order([]byte(lo[1:]),a[1:])<=0 && order(z[1:],[]byte(hi[1:]))<=0,"finite bounds not clipped"); require(order(a[1:],[]byte(k[1:]))<=0 && order([]byte(k[1:]),z[1:])<0,"finite covering bounds")
          pairs:=it.RangeKeys();require(len(pairs)==1 && bytes.Equal(pairs[0].Suffix,make([]byte,3)) && string(pairs[0].Value)=="mask","finite mask mapping")
          if point { require(want[k] && !seen[k] && string(it.Value())=="v"+k,"finite masked point");seen[k]=true }
          if forward{valid=it.Next()}else{valid=it.Prev()}
        };must(it.Error());require(len(seen)==len(want),"finite masked points missing")
      };must(it.Close());must(db.Close())
    }

}
''')
