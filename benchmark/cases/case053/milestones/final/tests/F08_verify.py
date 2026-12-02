# feature: F08
from _helpers import run_command


DRIVER = r'''package main
import (
 "context"
 "errors"
 "fmt"
 "math/big"
 "strconv"
 "github.com/velqora/velqora"
)
func must(ok bool, msg string) { if !ok { panic(msg) } }
type store struct{}
func (store) GetBalance(context.Context,string,string,string,string)(*big.Int,error) { return big.NewInt(0),nil }
func (store) GetMetadata(context.Context,string,string,string)(string,bool,error) { return "",false,nil }
func main() {
 enc,p,e:=velqora.Compile(`vars { number $n string $s } set_tx_meta("number", $n) set_tx_meta("string", $s)`); must(e==nil,fmt.Sprint(e))
 v,e:=enc.Encode(map[string]string{"n":"42","s":"hello"}); must(e==nil,fmt.Sprint(e))
 missingInts:=v; missingInts.IntsPool=nil
 missingStrings:=v; missingStrings.StringsPool=nil
 for _,bad:=range []*velqora.Vars{nil,&velqora.Vars{}} {
  _,e:=velqora.VerifyCompiledProgramWithVars(p,bad); must(e!=nil,"missing variables accepted")
 }
 info,e:=velqora.VerifyCompiledProgramWithVars(p,&v); must(e==nil,fmt.Sprint(e))
 must(info.CheckVars(&v),"required entries rejected")
 changed,e:=enc.Encode(map[string]string{"n":"-9","s":"different"}); must(e==nil,fmt.Sprint(e))
 must(info.CheckVars(&changed),"different values rejected")
 larger:=v; larger.IntsPool=append(append([]big.Int{},v.IntsPool...),*big.NewInt(3)); larger.StringsPool=append(append([]string{},v.StringsPool...),"extra")
 must(info.CheckVars(&larger),"larger collections rejected")
 largerInfo,e:=velqora.VerifyCompiledProgramWithVars(p,&larger); must(e==nil,fmt.Sprint(e))
 must(largerInfo.CheckVars(&v),"required entries rejected after verifying larger collection")
 // A declared type does not prescribe which bound entries its encoding uses.
 // Partial collections must either be refused or execute the independently
 // expected values in full; acceptance alone is never evidence of coverage.
 for _,partial:=range []*velqora.Vars{&missingInts,&missingStrings} {
  accepted:=info.CheckVars(partial)
  _,err:=velqora.VerifyCompiledProgramWithVars(p,partial)
  must(accepted==(err==nil),"verification and compatibility disagree")
  if accepted {
   result,err:=velqora.ExecVm(context.Background(),velqora.NewVm(p),partial,store{})
   must(err==nil,fmt.Sprint(err))
   must(len(result.Metadata)==2 && result.Metadata["number"]=="42" && result.Metadata["string"]=="hello",fmt.Sprint(result.Metadata))
  }
 }
 must(!info.CheckVars(nil),"nil variables accepted")
 for _,src:=range []string{
  `vars { number $a number $b number $c } set_tx_meta("a", $a) set_tx_meta("b", $b) set_tx_meta("c", $c)`,
  `vars { string $a string $b string $c } set_tx_meta("a", $a) set_tx_meta("b", $b) set_tx_meta("c", $c)`,
 } {
  encoder,program,e:=velqora.Compile(src); must(e==nil,fmt.Sprint(e))
  vars,e:=encoder.Encode(map[string]string{"a":"11","b":"22","c":"33"}); must(e==nil,fmt.Sprint(e))
  coverage,e:=velqora.VerifyCompiledProgramWithVars(program,&vars); must(e==nil,fmt.Sprint(e))
  // Encoders may include unreferenced entries. For every shortened collection,
  // acceptance must still allow the complete independently expected execution.
  // No instruction layout or placement of the last required entry is assumed.
  // Small encodings retain exhaustive coverage. For larger encodings the
  // required-entry rule is monotone in each prefix length, so find each
  // boundary independently without a product-controlled Cartesian workload.
  probe:=func(ni,ns int) bool {
   short:=vars; short.IntsPool=short.IntsPool[:ni]; short.StringsPool=short.StringsPool[:ns]
   accepted:=coverage.CheckVars(&short)
   _,err:=velqora.VerifyCompiledProgramWithVars(program,&short)
   must(accepted==(err==nil),"verification and compatibility disagree")
   if accepted {
    result,err:=velqora.ExecVm(context.Background(),velqora.NewVm(program),&short,store{})
    must(err==nil,fmt.Sprint(err))
    must(len(result.Metadata)==3 && result.Metadata["a"]=="11" && result.Metadata["b"]=="22" && result.Metadata["c"]=="33",fmt.Sprint(result.Metadata))
   }
   return accepted
  }
  ni,ns:=len(vars.IntsPool),len(vars.StringsPool)
  const budget=256
  if ni<budget && ns<budget && (ni+1)<=budget/(ns+1) {
   for i:=0;i<=ni;i++ { for j:=0;j<=ns;j++ {probe(i,j)} }
  } else {
   boundary:=func(size int, test func(int) bool) int {
    must(test(size),"full collection rejected")
    if test(0) { return 0 }
    lo,hi:=0,size
    for steps:=0;hi-lo>1 && steps<strconv.IntSize;steps++ {
     mid:=lo+(hi-lo)/2
     if test(mid) {hi=mid} else {lo=mid}
    }
    must(hi-lo==1,"coverage search did not converge")
    must(!test(lo) && test(hi),"coverage boundary is inconsistent")
    return hi
   }
   minI:=boundary(ni,func(i int)bool{return probe(i,ns)})
   minS:=boundary(ns,func(j int)bool{return probe(ni,j)})
   must(probe(minI,minS),"joint required entries rejected")
   if minI>0 {must(!probe(minI-1,minS),"missing integer entry accepted")}
   if minS>0 {must(!probe(minI,minS-1),"missing text entry accepted")}
   if minI<ni {must(probe(minI+1,minS),"extra integer entry rejected")}
   if minS<ns {must(probe(minI,minS+1),"extra text entry rejected")}
  }
 }
 _,emptyProgram,e:=velqora.Compile(`set_tx_meta("a", "b")`); must(e==nil,fmt.Sprint(e)); empty,e:=velqora.VerifyCompiledProgramWithVars(emptyProgram,nil); must(e==nil,fmt.Sprint(e)); must(empty.CheckVars(nil),"unneeded variables required")
 sendEnc,sendProgram,e:=velqora.Compile(`send [USD 5] (source = @alice destination = @bob)`); must(e==nil,fmt.Sprint(e))
 sendVars,e:=sendEnc.Encode(nil); must(e==nil,fmt.Sprint(e)); _,e=velqora.VerifyCompiledProgramWithVars(sendProgram,&sendVars); must(e==nil,fmt.Sprint(e))
 _,e=velqora.ExecVm(context.Background(),velqora.NewVm(sendProgram),&sendVars,store{}); var funds velqora.VmMissingFundsError
 must(errors.As(e,&funds),fmt.Sprintf("expected insufficient funds: %T %v",e,e))
}
'''


def test_variable_coverage_and_compatibility(tmp_path):
    path = tmp_path / 'verify.go'
    path.write_text(DRIVER, encoding='utf-8')
    result = run_command(['go', 'run', str(path)], timeout=120)
    assert result.returncode == 0, result.stderr
