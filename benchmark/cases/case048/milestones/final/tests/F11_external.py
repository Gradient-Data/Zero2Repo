# feature: F11
from F06_sstable import run_probe


COMMON = r'''
func ext(opts *p.IterOptions, groups ...[]string) *p.Iterator {
 files:=make([][]objstorage.ReadableFile,len(groups))
 for i,g:=range groups { for _,path:=range g { f,e:=vfs.Default.Open(path); must(e); files[i]=append(files[i],f) } }
 o:=&p.Options{}; o.EnsureDefaults()
 it,e:=p.NewExternalIter(o,opts,files); must(e); return it
}
func point(it *p.Iterator, key,value string) {
 check(it.SeekGE(b(key)) && string(it.Key())==key && string(it.Value())==value,"point "+key); must(it.Error())
}
func missing(it *p.Iterator, key string) {
 ok:=it.SeekGE(b(key)); must(it.Error()); check(!ok || string(it.Key())!=key,"unexpected point "+key)
}
func ranges(it *p.Iterator, key string, want map[string]string) {
 check(it.SeekGE(b(key)) && string(it.Key())==key,"range position "+key); must(it.Error())
 point,has:=it.HasPointAndRange(); check(!point&&has,"range-only flags");a,z:=it.RangeBounds();check(string(a)<=key && key<string(z),"external range bounds")
 got:=map[string]string{}; for _,v:=range it.RangeKeys() { suffix:=string(v.Suffix);_,dup:=got[suffix];check(!dup,"duplicate external suffix");got[suffix]=string(v.Value) }
 check(len(got)==len(want),fmt.Sprintf("range keys %v",got)); for k,v:=range want { x,ok:=got[k];check(ok&&x==v,"range value") }
}
'''


def test_external_merge_precedence(tmp_path):
    run_probe(tmp_path, COMMON + r'''
func main() {
 base:=os.Args[1]; old:=base+"-old"; newer:=base+"-new"; later:=base+"-later"; oldest:=base+"-oldest"
 w:=writer(oldest,s.TableFormatVelmorav2)
 must(w.Set(b("b"),b("root"))); must(w.Set(b("f"),b("ancestor"))); must(w.Close())
 w=writer(old,s.TableFormatVelmorav2)
 must(w.Set(b("a"),b("old"))); must(w.Merge(b("b"),b("+base"))); must(w.Set(b("c"),b("gone"))); must(w.Set(b("d"),b("covered"))); must(w.Set(b("e"),b("old-e")))
 must(w.RangeKeySet(b("a"),b("z"),b("x"),b("old"))); must(w.RangeKeySet(b("a"),b("z"),b("y"),b("old-y"))); must(w.RangeKeySet(b("a"),b("z"),b("z"),b("old-z"))); must(w.Close())
 w=writer(newer,s.TableFormatVelmorav2)
 must(w.Set(b("a"),b("new"))); must(w.Merge(b("b"),b("+merge"))); must(w.Delete(b("c"))); must(w.Set(b("e"),b("same-table"))); must(w.DeleteRange(b("d"),b("f")))
 must(w.RangeKeySet(b("a"),b("z"),b("x"),b("first"))); must(w.RangeKeyUnset(b("a"),b("z"),b("y"))); must(w.RangeKeyDelete(b("a"),b("z"))); must(w.Close())
 w=writer(later,s.TableFormatVelmorav2); must(w.Set(b("h"),b("second-file"))); must(w.RangeKeySet(b("a"),b("z"),b("x"),b("second"))); must(w.Close())
 it:=ext(nil,[]string{newer,later},[]string{old},[]string{oldest})
 point(it,"a","new"); point(it,"b","root+base+merge"); missing(it,"c"); missing(it,"d"); point(it,"e","same-table"); point(it,"f","ancestor"); point(it,"h","second-file")
 want:=[]struct{key,value string}{{"a","new"},{"b","root+base+merge"},{"e","same-table"},{"f","ancestor"},{"h","second-file"}}
 for _,forward:=range []bool{true,false}{valid:=it.First();if !forward{valid=it.Last()};for i:=0;i<len(want);i++{index:=i;if !forward{index=len(want)-1-i};check(valid&&string(it.Key())==want[index].key&&string(it.Value())==want[index].value,"external merged walk");if forward{valid=it.Next()}else{valid=it.Prev()}};check(!valid,"external merged walk exhaustion");must(it.Error())};must(it.Close())
 it=ext(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly},[]string{newer,later},[]string{old})
 ranges(it,"b",map[string]string{"x":"first"}); must(it.Close())
 w=writer(newer+"-unset",s.TableFormatVelmorav2); must(w.RangeKeyUnset(b("a"),b("z"),b("y"))); must(w.Close())
 it=ext(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly},[]string{newer+"-unset"},[]string{old}); ranges(it,"b",map[string]string{"x":"old","z":"old-z"}); must(it.Close())
}
''')


def test_external_iteration_options(tmp_path):
    run_probe(tmp_path, COMMON + r'''
type nonemptyProperty struct{}
func (nonemptyProperty) Name() string { return "caller-nonempty-property" }
func (nonemptyProperty) Intersects(prop []byte) (bool,error) { return len(prop)>0,nil }
func (f nonemptyProperty) SyntheticSuffixIntersects(prop, suffix []byte) (bool,error) { return f.Intersects(prop) }
func main() {
 path:=os.Args[1]; w:=writer(path,s.TableFormatVelmorav2)
 for _,k:=range []string{"a:1","a:3","a:5","b:1"} { must(w.Set(b(k),b("v"+k))) }
 must(w.RangeKeySet(b("a:"),b("c:"),b("s"),b("range"))); must(w.Close())
 it:=ext(&p.IterOptions{LowerBound:b("a:3"),UpperBound:b("b:1")},[]string{path})
 check(it.First() && string(it.Key())=="a:3","bounded first"); check(it.Next() && string(it.Key())=="a:5","bounded next"); check(!it.Next(),"upper bound"); must(it.Error())
 check(it.Last() && string(it.Key())=="a:5","bounded last"); check(it.Prev() && string(it.Key())=="a:3","bounded prev"); check(!it.Prev(),"lower bound"); must(it.Error())
 check(it.SeekGE(b("a:4")) && string(it.Key())=="a:5","seek ge"); check(it.SeekLT(b("a:5")) && string(it.Key())=="a:3","seek lt"); must(it.Close())
 cmp:=*p.DefaultComparer; cmp.Split=func(k []byte) int { for i,c:=range k { if c==':' { return i+1 } }; return len(k) }
 o:=&p.Options{Comparer:&cmp}; o.EnsureDefaults(); f,e:=vfs.Default.Open(path); must(e)
 it,e=p.NewExternalIter(o,nil,[][]objstorage.ReadableFile{{f}}); must(e)
 check(it.SeekPrefixGE(b("a:2")) && string(it.Key())=="a:3","prefix seek"); check(it.Next() && string(it.Key())=="a:5","prefix next"); check(!it.Next(),"prefix end"); must(it.Error()); must(it.Close())
 it=ext(&p.IterOptions{KeyTypes:p.IterKeyTypeRangesOnly},[]string{path}); ranges(it,"a:3",map[string]string{"s":"range"}); hasPoint,_:=it.HasPointAndRange(); check(!hasPoint,"range only"); must(it.Close())
 it=ext(&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges},[]string{path}); point(it,"a:3","va:3"); hasPoint,hasRange:=it.HasPointAndRange(); check(hasPoint && hasRange,"combined keys"); must(it.Close())
 // Retain masking across distinct prefixes; finite traversal below checks movement.
 crossPrefixMask:=path+"-mask";w=writer(crossPrefixMask,s.TableFormatVelmorav2)
 for _,k:=range []string{"a:1","b:2","c:3"}{must(w.Set(b(k),b("v"+k)))};must(w.RangeKeySet(b("a:"),b("d:"),b("2"),b("mask")));must(w.Close())
 f,e=vfs.Default.Open(crossPrefixMask);must(e);it,e=p.NewExternalIter(o,&p.IterOptions{KeyTypes:p.IterKeyTypePointsAndRanges,RangeKeyMasking:p.RangeKeyMasking{Suffix:[]byte{}}},[][]objstorage.ReadableFile{{f}});must(e)
 for _,k:=range []string{"a:1","b:2","c:3"}{check(it.SeekGE(b(k))&&string(it.Key())==k,"external mask seek");must(it.Error());point,has:=it.HasPointAndRange();check(has&&point==(k!="c:3"),"external mask across prefixes");if point{check(string(it.Value())=="v"+k,"external mask value")}}
 must(it.Close())
 // Consecutive zero extensions make the entire bounded key domain finite;
 // fragmentation remains free, and a repeated position fails promptly.
 mask:=path+"-finite-mask";c:=*p.DefaultComparer;c.Split=func(k []byte)int{if len(k)==0{return 0};return 1};c.Compare=nil;c.Equal=nil;c.AbbreviatedKey=func([]byte)uint64{return 0};mo:=&p.Options{Comparer:&c};mo.EnsureDefaults()
 key:=func(n int)string{return "k"+string(make([]byte,n))};f,e=vfs.Default.Create(mask,vfs.WriteCategoryUnspecified);must(e)
 w=s.NewWriter(objstorageprovider.NewFileWritable(syncBeforeCloseFile{f}),s.WriterOptions{TableFormat:s.TableFormatVelmorav2,Comparer:mo.Comparer})
 for n:=1;n<=3;n++{must(w.Set(b(key(n)),b("v"+key(n))))};must(w.RangeKeySet(b("a"),b("z"),make([]byte,2),b("mask")));must(w.Close())
 f,e=vfs.Default.Open(mask);must(e);it,e=p.NewExternalIter(mo,&p.IterOptions{LowerBound:b(key(0)),UpperBound:b(key(4)),KeyTypes:p.IterKeyTypePointsAndRanges,RangeKeyMasking:p.RangeKeyMasking{Suffix:[]byte{}}},[][]objstorage.ReadableFile{{f}});must(e)
 seen:=map[string]bool{};positions:=map[string]bool{};previous:=""
 for ok:=it.First();ok;ok=it.Next(){k:=string(it.Key());check(len(positions)<4&&!positions[k]&&(previous==""||previous<k),"external mask traversal progress");positions[k]=true;previous=k
  check(key(0)<=k&&k<key(4),"external mask bounds");point,has:=it.HasPointAndRange();check(has,"external mask missing range");a,z:=it.RangeBounds();check(key(0)<=string(a)&&string(a)<=k&&k<string(z)&&string(z)<=key(4),"external mask clipped bounds");pairs:=it.RangeKeys();check(len(pairs)==1&&bytes.Equal(pairs[0].Suffix,make([]byte,2))&&string(pairs[0].Value)=="mask","external mask mapping")
  if point{check((k==key(1)||k==key(2))&&!seen[k]&&string(it.Value())=="v"+k,"external masked point");seen[k]=true}
 };must(it.Error());check(len(seen)==2&&seen[key(1)]&&seen[key(2)],"external masked points");must(it.Close())

 // Each refusal uses the same readable table that an accepted configuration iterates.
 for _,opt:=range []*p.IterOptions{{PointKeyFilters:[]p.BlockPropertyFilter{nonemptyProperty{}}},{RangeKeyFilters:[]p.BlockPropertyFilter{nonemptyProperty{}}},{OnlyReadGuaranteedDurable:true},{}} {
  o:=&p.Options{}; o.EnsureDefaults(); f,e:=vfs.Default.Open(path); must(e)
  it,e:=p.NewExternalIter(o,opt,[][]objstorage.ReadableFile{{f}})
  if opt.PointKeyFilters==nil && opt.RangeKeyFilters==nil && !opt.OnlyReadGuaranteedDurable { must(e); check(it.First() && string(it.Key())=="a:1","accepted configuration"); must(it.Close()); continue }
  check(e!=nil,"unsupported option accepted"); if it!=nil { must(it.Close()) }
 }
}
''')
