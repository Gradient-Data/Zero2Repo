# feature: F03
"""Public execution driver and structured transaction observations."""
import json

from _helpers import run_command


TRANSFER_DRIVER = r'''package main
import (
 "context"
 "encoding/json"
 "errors"
 "fmt"
 "os"
 "math/big"
 "strings"
 "github.com/velqora/velqora"
)
type transferRequest struct { Source string; Vars map[string]string; Balances velqora.Balances; Meta velqora.AccountsMetadata; Flags []string }
func transferIs[T error](err error) bool { var target T; return errors.As(err, &target) }
func transferKind(err error) string {
 switch {
 case transferIs[velqora.MissingFundsErr](err): return "MissingFundsErr"
 case transferIs[velqora.NegativeAmountErr](err): return "NegativeAmountErr"
 case transferIs[velqora.MismatchedCurrencyError](err): return "MismatchedCurrencyError"
 case transferIs[velqora.InvalidAllotmentInSendAll](err): return "InvalidAllotmentInSendAll"
 case transferIs[velqora.InvalidUnboundedInSendAll](err): return "InvalidUnboundedInSendAll"
 case transferIs[velqora.InvalidAllotmentSum](err): return "InvalidAllotmentSum"
 case transferIs[velqora.NegativePortion](err): return "NegativePortion"
 case transferIs[velqora.InvalidRemainingAllotment](err): return "InvalidRemainingAllotment"
 case transferIs[velqora.InvalidColor](err): return "InvalidColor"
 case transferIs[velqora.InvalidUnboundedAddressInScalingAddress](err): return "InvalidUnboundedAddressInScalingAddress"
 case transferIs[velqora.TypeError](err): return "TypeError"
 default: panic(fmt.Sprintf("unclassified execution failure: %T: %v", err, err))
 }
}
type compiledStore struct { velqora.StaticStore }
func (s compiledStore) GetBalance(ctx context.Context, account, scope, asset, color string) (*big.Int,error) {
 for _,b:=range s.Balances { if b.Account==account && b.Scope==scope && b.Asset==asset && b.Color==color { return b.Amount,nil } }
 return big.NewInt(0),nil
}
func (s compiledStore) GetMetadata(ctx context.Context, account, scope, key string) (string,bool,error) {
 for _,m:=range s.Meta { if m.Account==account && m.Scope==scope && m.Key==key { return m.Value,true,nil } }
 return "",false,nil
}
func main() {
 var cases []transferRequest
 if err := json.NewDecoder(os.Stdin).Decode(&cases); err != nil { panic(err) }
 out := make([]any,0,len(cases))
 for _, c := range cases {
  flags := map[string]struct{}{}; for _, f := range c.Flags { flags[f]=struct{}{} }
  store := velqora.StaticStore{Balances:c.Balances, Meta:c.Meta}
  before, err := json.Marshal(store); if err != nil { panic(err) }
  result, failure := velqora.Parse(c.Source).RunWithFeatureFlags(context.Background(),c.Vars,store,flags)
  after, err := json.Marshal(store); if err != nil { panic(err) }
  row := map[string]any{"result":result, "before":json.RawMessage(before), "after":json.RawMessage(after)}
  if failure != nil { row["error"]=transferKind(failure) }
  if failure == nil && len(c.Flags)==0 {
   plain,e:=velqora.Parse(c.Source).Run(context.Background(),c.Vars,store); if e!=nil { panic(e) }
   row["plain"]=plain
  }
  if failure == nil && !strings.Contains(c.Source,"with scaling through") {
   encoder,program,e:=velqora.CompileWithFeatureFlags(c.Source,flags); if e!=nil { panic(e) }
   vars,e:=encoder.Encode(c.Vars); if e!=nil { panic(e) }
   program,e=velqora.DecodeCompiledProgram(program.Encode()); if e!=nil { panic(e) }
   vars,e=velqora.DecodeVars(vars.Encode()); if e!=nil { panic(e) }
   compiled,e:=velqora.ExecVm(context.Background(),velqora.NewVm(program),&vars,compiledStore{store}); if e!=nil { panic(e) }
   row["compiled"]=compiled
  }
  after,err=json.Marshal(store); if err!=nil { panic(err) }; row["after"]=json.RawMessage(after)
  out=append(out,row)
 }
 if err := json.NewEncoder(os.Stdout).Encode(out); err != nil { panic(err) }
}'''


def execute_transfers(tmp_path, cases, *, driver_source=TRANSFER_DRIVER):
    driver = tmp_path / 'transfers.go'
    driver.write_text(driver_source, encoding='utf-8')
    proc = run_command(['go', 'run', str(driver)], input=json.dumps(cases), timeout=120)
    assert proc.returncode == 0, proc.stderr
    rows = json.loads(proc.stdout)
    assert len(rows) == len(cases)
    for row in rows:
        assert row['before'] == row['after'], 'execution modified caller ledger state'
        for engine in ('compiled', 'plain'):
            if engine not in row:
                continue
            assert row[engine]['postings'] == row['result']['postings'], row
            assert (row[engine]['txMeta'] or {}) == (row['result']['txMeta'] or {}), row
            key = lambda r: (r['account'], r.get('scope', ''), r['key'], r['value'])
            assert sorted(row[engine]['accountsMeta'] or [], key=key) == sorted(row['result']['accountsMeta'] or [], key=key), row
    return rows


def transfer_case(source, balances=(), flags=(), **extra):
    return dict(Source=source, Balances=list(balances), Flags=list(flags), **extra)


def balance_row(account, amount, asset='USD', **identity):
    return dict(account=account, asset=asset, amount=amount, **identity)


def posting_row(source, destination, amount, asset='USD', **identity):
    return dict(source=source, destination=destination, asset=asset, amount=amount, **identity)


def send_source(source, amount='11', destination='@sink', asset='USD'):
    return f'send [{asset} {amount}] ( source = {source} destination = {destination} )'


def assert_transfer(row, postings, metadata=None):
    assert 'error' not in row, row
    assert row['result']['postings'] == postings, row
    if metadata is not None:
        assert row['result']['txMeta'] == metadata, row
    assert row['after'] == row['before'], 'execution modified caller ledger state'


def assert_transfer_failure(row, kind):
    assert row.get('error') == kind, row
    # Run returns the zero result on failure, even after earlier successful sends.
    assert all(not row['result'][field] for field in ('postings', 'txMeta', 'accountsMeta')), row
    assert row['after'] == row['before'], 'failed execution modified caller ledger state'
