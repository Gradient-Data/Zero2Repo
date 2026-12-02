# feature: F05
import json

from _helpers import run_command


DEPENDENCY_DRIVER = r'''package main
import (
 "context"
 "encoding/json"
 "errors"
 "os"
 "github.com/velqora/velqora"
)
type request struct { Source string; Vars map[string]string; Balances velqora.Balances; Meta velqora.AccountsMetadata; Fail string }
type store struct { velqora.StaticStore; Fail string }
func (s store) GetBalances(c context.Context, q velqora.BalanceQuery) (velqora.Balances,error) {
 if s.Fail == "balance" { return nil, errors.New("query failed") }; return s.StaticStore.GetBalances(c,q)
}
func (s store) GetAccountsMetadata(c context.Context, q velqora.MetadataQuery) (velqora.AccountsMetadata,error) {
 if s.Fail == "meta" { return nil, errors.New("query failed") }; return s.StaticStore.GetAccountsMetadata(c,q)
}
func main() {
 var cases []request
 if err:=json.NewDecoder(os.Stdin).Decode(&cases); err!=nil { panic(err) }
 out:=make([]any,0,len(cases))
 for _,c:=range cases {
  d,err:=velqora.Parse(c.Source).ResolveDependencies(context.Background(),c.Vars,store{velqora.StaticStore{Balances:c.Balances,Meta:c.Meta},c.Fail})
  if err!=nil { out=append(out,map[string]any{"error":true}); continue }
  ar:=[]velqora.AccountDependency{}; aw:=[]velqora.AccountDependency{}; mr:=[]velqora.MetaDependency{}; mw:=[]velqora.MetaDependency{}; tw:=[]string{}
  for x:=range d.AccountsReads { ar=append(ar,x) }; for x:=range d.AccountsWrites { aw=append(aw,x) }
  for x:=range d.MetaReads { mr=append(mr,x) }; for x:=range d.MetaWrites { mw=append(mw,x) }; for x:=range d.TxMetaWrites { tw=append(tw,x) }
  out=append(out,map[string]any{"reads":ar,"writes":aw,"meta_reads":mr,"meta_writes":mw,"tx_writes":tw})
 }
 if err:=json.NewEncoder(os.Stdout).Encode(out); err!=nil { panic(err) }
}'''


def resolve_cases(tmp_path, cases):
    path = tmp_path / 'dependencies.go'
    path.write_text(DEPENDENCY_DRIVER, encoding='utf-8')
    result = run_command(['go', 'run', str(path)], input=json.dumps(cases), timeout=120)
    assert result.returncode == 0, result.stderr
    rows = json.loads(result.stdout)
    assert len(rows) == len(cases)
    return rows


def dependency_set(row, field, keys):
    values = [tuple(item[key] for key in keys) for item in row[field]]
    assert len(values) == len(set(values))
    return set(values)
