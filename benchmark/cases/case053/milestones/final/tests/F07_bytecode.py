# feature: F07
from _helpers import run_command


DRIVER = r'''package main
import (
 "context"
 "encoding/binary"
 "errors"
 "fmt"
 "math/big"
 "os"
 "github.com/velqora/velqora"
)
func must(ok bool, msg string) { if !ok { panic(msg) } }
func is[T error](e error) bool { var target T; return errors.As(e, &target) }
type store struct{ balance int64 }
func (s store) GetBalance(context.Context, string, string, string, string) (*big.Int,error) { return big.NewInt(s.balance),nil }
func (store) GetMetadata(context.Context, string, string, string) (string,bool,error) { return "",false,nil }
type errorStore struct { balance int64; meta string; fail bool; missing bool }
func (s errorStore) GetBalance(context.Context, string, string, string, string) (*big.Int,error) { if s.fail { return nil,errors.New("ledger unavailable") }; return big.NewInt(s.balance),nil }
func (s errorStore) GetMetadata(context.Context, string, string, string) (string,bool,error) { if s.fail { return "",false,errors.New("ledger unavailable") }; if s.missing { return "",false,nil }; return s.meta,true,nil }
func main() {
 switch os.Args[1] {
 case "compile":
  _, _, e := velqora.Compile(`send [USD 5] (source = @a destination = @b)`); must(e == nil, fmt.Sprint(e))
  _, _, e = velqora.CompileWithFeatureFlags(`vars { account $s = scoped(@b, "s") }`,map[string]struct{}{ "experimental-scoped-function": {} }); must(e == nil,fmt.Sprint(e))
  cases := []struct{src string; flags map[string]struct{}; check func(error) bool}{
   {`send $m (source = @a destination = @b)`, nil, func(e error) bool { var x velqora.CompilerTypeError; if !errors.As(e,&x) { return false }; _,ok:=x.Kind.(velqora.TypecheckUnboundVariable); return ok }},
   {`vars { number $a number $a }`, nil, func(e error) bool { var x velqora.CompilerTypeError; if !errors.As(e,&x) { return false }; _,ok:=x.Kind.(velqora.TypecheckDuplicateVariable); return ok }},
   {`vars { number $n } send $n (source = @a destination = @b)`, nil, func(e error) bool { var x velqora.CompilerTypeError; if !errors.As(e,&x) { return false }; _,ok:=x.Kind.(velqora.TypecheckTypeMismatch); return ok }},
   {`set_tx_meta("k", meta(@acc, "k"))`, map[string]struct{}{ "experimental-mid-script-function-call": {} }, is[velqora.CompilerInvalidMetaPosition]},
   {`#![feature("nope")]`, nil, is[velqora.CompilerInvalidFeature]},
   {`vars { account $s = scoped(@b, "s") }`, nil, is[velqora.CompilerExperimentalFeature]},
   {`send [EUR/2 100] (source = @a with scaling through @swap destination = @b)`, map[string]struct{}{ "experimental-asset-scaling": {} }, is[velqora.CompilerFeatureNotImplemented]},
  }
  for _, c := range cases { _, _, err := velqora.CompileWithFeatureFlags(c.src,c.flags); must(err != nil && c.check(err),fmt.Sprintf("%s: %T %v",c.src,err,err)) }
  _, _, e = velqora.Compile(`send [`); must(e != nil,"malformed source accepted")
 case "execute":
  enc,p,e := velqora.Compile(`vars { account $src monetary $amount monetary $initial = balance($src, USD) } send $amount (source = $src destination = @sink) set_tx_meta("initial", $initial) set_tx_meta("note", "paid") set_account_meta($src, "status", "sent")`); must(e == nil,fmt.Sprint(e))
  _,e = enc.Encode(map[string]string{}); must(is[velqora.CompilerMissingVariable](e),fmt.Sprint(e))
  _,e = enc.Encode(map[string]string{"src":"alice", "amount":"bad"}); must(is[velqora.CompilerInvalidVariableValue](e),fmt.Sprint(e))
  p,e = velqora.DecodeCompiledProgram(p.Encode()); must(e == nil,fmt.Sprint(e))
  machine := velqora.NewVm(p)
  for _, c := range []struct{src,amount,initial,n string; balance int64}{{"alice","USD 7","USD 100","7",100},{"world","USD 18446744073709551623","USD 25","18446744073709551623",25}} {
   v,e := enc.Encode(map[string]string{"src":c.src,"amount":c.amount}); must(e == nil,fmt.Sprint(e))
   v,e = velqora.DecodeVars(v.Encode()); must(e == nil,fmt.Sprint(e))
   result,e := velqora.ExecVm(context.Background(),machine,&v,store{c.balance}); must(e == nil,fmt.Sprint(e))
   must(len(result.Postings)==1 && result.Postings[0].Source==c.src && result.Postings[0].Destination=="sink" && result.Postings[0].Asset=="USD" && result.Postings[0].Amount.String()==c.n,fmt.Sprint(result))
   must(result.Metadata["note"]=="paid",fmt.Sprint(result.Metadata))
   must(result.Metadata["initial"]==c.initial,fmt.Sprint(result.Metadata))
   must(len(result.AccountsMetadata)==1 && result.AccountsMetadata[0].Account==c.src && result.AccountsMetadata[0].Key=="status" && result.AccountsMetadata[0].Value=="sent",fmt.Sprint(result.AccountsMetadata))
  }
  _,fixed,e:=velqora.Compile(`set_tx_meta("fixed", 42)`); must(e==nil,fmt.Sprint(e))
  fixed,e=velqora.DecodeCompiledProgram(fixed.Encode()); must(e==nil,fmt.Sprint(e))
  result,e:=velqora.ExecVm(context.Background(),velqora.NewVm(fixed),nil,store{}); must(e==nil,fmt.Sprint(e))
  must(len(result.Postings)==0 && len(result.AccountsMetadata)==0 && len(result.Metadata)==1 && result.Metadata["fixed"]=="42",fmt.Sprint(result))
 case "failures":
  for _,c:= range []struct{src string; check func(error) bool}{
   {`send [USD 101] (source = @alice destination = @sink)`,is[velqora.VmMissingFundsError]},
   {`send [USD -1] (source = @alice destination = @sink)`,is[velqora.VmNegativeAmountError]},
  } {
   enc,p,e:=velqora.Compile(c.src); must(e==nil,fmt.Sprint(e)); v,e:=enc.Encode(nil); must(e==nil,fmt.Sprint(e))
   _,e=velqora.ExecVm(context.Background(),velqora.NewVm(p),&v,store{100}); must(e!=nil && c.check(e),fmt.Sprintf("%T %v",e,e))
  }
  for _,c:= range []struct{src string; vars map[string]string; ledger errorStore; check func(error) bool}{
   {`vars { monetary $b = balance(@alice, USD) } set_tx_meta("b", $b)`,nil,errorStore{balance:-1},is[velqora.VmNegativeBalanceError]},
   {`vars { monetary $cap } send [USD 1] (source = max $cap from @alice destination = @sink)`,map[string]string{"cap":"EUR 2"},errorStore{balance:100},is[velqora.VmAssetMismatchError]},
   {`vars { portion $p } send [USD 4] (source = @alice destination = { $p to @a $p to @b })`,map[string]string{"p":"3/4"},errorStore{balance:100},is[velqora.VmInvalidAllotmentSum]},
   {`vars { number $n = meta(@alice, "n") } set_tx_meta("n", $n)`,nil,errorStore{meta:"not-a-number"},is[velqora.VmBadMetaValueError]},
   {`vars { monetary $m = meta(@alice, "m") } set_tx_meta("m", $m)`,nil,errorStore{meta:"bad"},is[velqora.VmBadMetaValueError]},
   {`vars { portion $p = meta(@alice, "p") } set_tx_meta("p", $p)`,nil,errorStore{meta:"3/2"},is[velqora.VmBadMetaValueError]},
   {`vars { number $n = meta(@alice, "n") } set_tx_meta("n", $n)`,nil,errorStore{missing:true},is[velqora.VmMetadataNotFoundError]},
   {`vars { number $n } send [USD 2] (source = @alice destination = { $n/2 to @a remaining to @b })`,map[string]string{"n":"-1"},errorStore{balance:100},is[velqora.VmNegativePortionError]},
   {`send [USD 1] (source = @alice destination = @sink)`,nil,errorStore{fail:true},is[velqora.VmStoreError]},
   {`vars { number $n = meta(@alice, "n") } set_tx_meta("n", $n)`,nil,errorStore{fail:true},is[velqora.VmStoreError]},
  } {
   enc,p,e:=velqora.Compile(c.src); must(e==nil,fmt.Sprintf("%s: %v",c.src,e)); v,e:=enc.Encode(c.vars); must(e==nil,fmt.Sprint(e))
   _,e=velqora.ExecVm(context.Background(),velqora.NewVm(p),&v,c.ledger); must(e!=nil && c.check(e),fmt.Sprintf("%s: %T %v",c.src,e,e))
  }
  for _,c:=range []struct{typ,raw,want string}{
   {"account","user:child","user:child"}, {"asset","EUR/2","EUR/2"},
   {"string","kept text","kept text"}, {"number","-123456789012345678901234567890","-123456789012345678901234567890"},
   {"portion","25%","1/4"}, {"monetary","USD 123456789012345678901234567890","USD 123456789012345678901234567890"},
  } {
   src:=fmt.Sprintf(`vars { %s $v = meta(@alice, "value") } set_tx_meta("v", $v)`,c.typ)
   enc,p,e:=velqora.Compile(src); must(e==nil,fmt.Sprint(e)); v,e:=enc.Encode(nil); must(e==nil,fmt.Sprint(e))
   result,e:=velqora.ExecVm(context.Background(),velqora.NewVm(p),&v,errorStore{meta:c.raw}); must(e==nil,fmt.Sprint(e))
   must(result.Metadata["v"]==c.want,fmt.Sprint(result.Metadata))
  }
 case "version":
  for _,c := range []struct{a,b velqora.BytecodeVersion; ok bool}{
   {velqora.BytecodeVersion{Major:0,Minor:2},velqora.BytecodeVersion{Major:0,Minor:2},true},
   {velqora.BytecodeVersion{Major:0,Minor:2},velqora.BytecodeVersion{Major:0,Minor:1},false},
   {velqora.BytecodeVersion{Major:0,Minor:2},velqora.BytecodeVersion{Major:0,Minor:3},false},
   {velqora.BytecodeVersion{Major:1,Minor:2},velqora.BytecodeVersion{Major:1,Minor:2},true},
   {velqora.BytecodeVersion{Major:1,Minor:2},velqora.BytecodeVersion{Major:1,Minor:1},true},
   {velqora.BytecodeVersion{Major:1,Minor:2},velqora.BytecodeVersion{Major:1,Minor:3},false},
   {velqora.BytecodeVersion{Major:1,Minor:2},velqora.BytecodeVersion{Major:2,Minor:2},false},
  } { must(c.a.CanRead(c.b)==c.ok,fmt.Sprint(c)) }
  enc,p,e := velqora.Compile(`vars { number $n string $s } send [USD $n] (source = @world destination = @sink) set_tx_meta("s", $s)`); must(e==nil,fmt.Sprint(e))
  v,e:=enc.Encode(map[string]string{"n":"7","s":"text"}); must(e==nil,fmt.Sprint(e))
  envelopes:=[][]byte{p.Encode(),v.Encode()}
  for i,b := range envelopes {
   peek:=velqora.PeekCompiledProgramVersion; decode:=func(b []byte) error { _,e:=velqora.DecodeCompiledProgram(b); return e }
   if i==1 { peek=velqora.PeekVarsVersion; decode=func(b []byte) error { _,e:=velqora.DecodeVars(b); return e } }
   magic:=[]string{"NUMB","NVAR"}[i]
   must(len(b)>10 && string(b[:4])==magic,"incorrect persistent envelope magic")
   must(binary.LittleEndian.Uint16(b[4:6])==velqora.CurrentBytecodeVersion.Major && binary.LittleEndian.Uint16(b[6:8])==velqora.CurrentBytecodeVersion.Minor,"incorrect encoded version fields")
   _,e=peek(b[:9]); must(e!=nil,"incomplete prefix accepted")
   got,e:=peek(b); must(e==nil && got==velqora.CurrentBytecodeVersion,fmt.Sprint(e)); must(decode(b)==nil,"valid decoding failed")
   _,e=peek(nil); must(e!=nil,"missing prefix accepted")
   must(len(b)>10,"missing encoded payload")
   got,e=peek(b[:10]); must(e==nil && got==velqora.CurrentBytecodeVersion,fmt.Sprintf("header-only inspection: %v %v",got,e))
   e=decode(b[:10]); must(e!=nil && !is[velqora.UnsupportedBytecodeVersionError](e),fmt.Sprintf("truncated payload: %T %v",e,e))
   // Inspection depends only on the envelope kind and version, even for a damaged body.
   for n:=1;n<9;n++ {
    _,e=peek(b[:n]); must(e!=nil,fmt.Sprintf("%s accepted a %d-byte prefix",magic,n))
   }
   wrongKind:=envelopes[1-i]
   _,e=peek(wrongKind); must(e!=nil,fmt.Sprintf("%s reader accepted a different envelope kind",magic))
   must(decode(wrongKind)!=nil,fmt.Sprintf("%s decoder accepted a different envelope kind",magic))
   for _,offset:=range []int{8,9} {
    prefix:=append([]byte(nil),b[:10]...)
    prefix[offset]^=0xff
    got,e=peek(prefix)
    must(e==nil && got==velqora.CurrentBytecodeVersion,fmt.Sprintf("%s metadata at %d changed version inspection: %v %v",magic,offset,got,e))
   }
   for _,n:=range []int{11,10+(len(b)-10)/2,len(b)-1} {
    if n>=len(b) || n<=10 { continue }
    got,e=peek(b[:n])
    must(e==nil && got==velqora.CurrentBytecodeVersion,fmt.Sprintf("%s partial payload at %d: %v %v",magic,n,got,e))
   }
   // The persistent interchange header has public version fields; payload stays opaque.
   candidates:=[]velqora.BytecodeVersion{{Major:velqora.CurrentBytecodeVersion.Major+1,Minor:0}}
   if velqora.CurrentBytecodeVersion.Minor<65535 { candidates=append(candidates,velqora.BytecodeVersion{Major:velqora.CurrentBytecodeVersion.Major,Minor:velqora.CurrentBytecodeVersion.Minor+1}) }
   for _,version:=range candidates {
    foreign:=append([]byte(nil),b...)
    binary.LittleEndian.PutUint16(foreign[4:6],version.Major)
    binary.LittleEndian.PutUint16(foreign[6:8],version.Minor)
    got,e:=peek(foreign); must(e==nil && got==version,fmt.Sprintf("peek %v: %v %v",version,got,e))
    got,e=peek(foreign[:10]); must(e==nil && got==version,fmt.Sprintf("foreign header %v: %v %v",version,got,e))
    e=decode(foreign); must(is[velqora.UnsupportedBytecodeVersionError](e),fmt.Sprintf("version %v: %T %v",version,e,e))
   }
   bad:=append([]byte(nil),b...); bad[0]^=0xff
   _,e=peek(bad); must(e!=nil,"malformed prefix accepted")
   must(decode(bad)!=nil,"malformed encoding accepted")
  }
 }
}'''


def run_driver(tmp_path, mode):
    path = tmp_path / 'bytecode.go'
    path.write_text(DRIVER, encoding='utf-8')
    result = run_command(['go', 'run', str(path), mode], timeout=120)
    assert result.returncode == 0, result.stderr


def test_compile_diagnostics(tmp_path):
    run_driver(tmp_path, 'compile')


def test_encoded_execution_is_independent(tmp_path):
    run_driver(tmp_path, 'execute')


def test_versions_and_decoding(tmp_path):
    run_driver(tmp_path, 'version')


def test_compiled_execution_failures(tmp_path):
    run_driver(tmp_path, 'failures')
