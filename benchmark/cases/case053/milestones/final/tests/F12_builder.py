# feature: F12
import json
import re

from _helpers import run_command
from F03_helpers import balance_row, execute_transfers, posting_row


DRIVER = r'''package main
import (
 "context"
 "encoding/json"
 "errors"
 "fmt"
 "math/big"
 "os"
 "github.com/velqora/velqora"
 b "github.com/velqora/velqora/builder"
)
func n(v int64) b.Expression[b.ExprTypeNumber] { return b.ExprNumberBigInt(big.NewInt(v)) }
func money(v int64) b.Expression[b.ExprTypeMonetary] { return b.ExprMonetary(b.UnsafeAsset("USD"), n(v)) }
func invalid(s string) (bad bool) {
 defer func(){ if recover()!=nil { bad=true } }()
 b.BuildProgramWithFeatureFlags([]string{"experimental-oneof",s}, b.StmtSetTxMeta("x", n(1)))
 return
}
func main() {
 a := b.NewAccountVar(); c := b.NewAccountVar(); amount := b.NewNumberVar(); text := b.NewStringVar(); asset := b.NewAssetVar()
 large := new(big.Int).Lsh(big.NewInt(1),100)
 vars, env, src := b.BuildProgram(
  b.StmtSend(b.ExprMonetary(b.UnsafeAsset("USD"), b.ExprNumberBigInt(new(big.Int).Add(large,big.NewInt(17)))), b.SrcAccount(b.World()), b.DestAccount(b.ExprVar(&a))),
  b.StmtSend(b.ExprMonetary(b.ExprVar(&asset), b.ExprVar(&amount)), b.SrcAccount(b.ExprVar(&a)), b.DestAccount(b.ExprVar(&c))),
  b.StmtSetTxMeta("text", b.ExprVar(&text)),
 )
 aName, aVal := env.FillAccount(&a,"alice"); cName, cVal := env.FillAccount(&c,"bob")
 amountName, amountVal := env.FillNumber(&amount,new(big.Int).Add(large,big.NewInt(7))); textName, textVal := env.FillString(&text,"quote \" slash \\ newline\nend")
 assetName, assetVal := env.FillAsset(&asset,"USD")
 for k,v := range map[string]string{aName:aVal,cName:cVal,amountName:amountVal,textName:textVal,assetName:assetVal} { vars[k]=v }
 firstVars, _, first := b.BuildProgram(
  b.StmtSend(money(20), b.SrcAccount(b.World()), b.DestAccount(b.ExprAccount("alice"))),
  b.StmtSendAll(b.ExprAsset("USD"), b.SrcAccount(b.ExprAccount("alice")), b.DestAccount(b.ExprAccount("bob"))),
  b.StmtSetAccountMeta(b.ExprAccount("bob"), "note", b.ExprString("done")),
 )
 saveVars, _, saved := b.BuildProgram(
  b.StmtSave(money(3), b.ExprAccount("alice")),
  b.StmtSendAll(b.ExprAsset("USD"), b.SrcAccount(b.ExprAccount("alice")), b.DestAccount(b.ExprAccount("bob"))),
 )
 nestedVars, _, nested := b.BuildProgram(
  b.StmtSend(money(5), b.SrcInorder(
   b.SrcCapped(money(2), b.SrcAccount(b.ExprAccount("alice"))),
   b.SrcInorder(b.SrcAccountOverdraft(b.ExprAccount("carol"), b.BoundedOverdraft(money(2)))),
  ), b.DestAccount(b.ExprAccount("bob"))),
 )
 portionVars, _, portions := b.BuildProgram(
  b.StmtSend(money(9), b.SrcAccount(b.World()), b.DestAllotmentWithRemaining(
   []b.AllotmentClause[b.KeptOrDest]{{Portion:b.ExprPortion(b.NewPortion(big.NewInt(1),big.NewInt(3))), Payload:b.To(b.DestAccount(b.ExprAccount("bob")))}}, b.Kept(),
  )),
 )
 saveAllVars, _, savedAll := b.BuildProgram(
  b.StmtSend(money(10), b.SrcAccount(b.World()), b.DestAccount(b.ExprAccount("alice"))),
  b.StmtSaveAll(b.ExprAsset("USD"), b.ExprAccount("alice")),
  b.StmtSendAll(b.ExprAsset("USD"), b.SrcAccount(b.ExprAccount("alice")), b.DestAccount(b.ExprAccount("bob"))),
 )
 choiceVars, _, choice := b.BuildProgramWithFeatureFlags([]string{"experimental-oneof","experimental-get-amount-function"},
  b.StmtSend(money(5), b.SrcInorder(b.SrcCapped(money(2), b.SrcAccount(b.ExprAccount("alice"))),
   b.SrcOneof(b.SrcAccount(b.ExprAccount("carol")), b.SrcAccountOverdraft(b.ExprAccount("dan"), b.UnboundedOverdraft()))),
   b.DestAccount(b.ExprAccount("bob"))),
 )
 allottedVars, _, allotted := b.BuildProgram(
  b.StmtSend(money(9), b.SrcAllotmentWithRemaining(
   []b.AllotmentClause[b.Source]{{Portion:b.ExprPortion(b.NewPortion(big.NewInt(1),big.NewInt(3))), Payload:b.SrcAccount(b.ExprAccount("alice"))}},
   b.SrcAccount(b.ExprAccount("carol"))), b.DestAccount(b.ExprAccount("bob"))),
 )
 destVars, _, destinations := b.BuildProgramWithFeatureFlags([]string{"experimental-oneof"},
  b.StmtSend(money(5), b.SrcAccount(b.World()), b.DestInorder(
   []b.DestInorderClause{{Max:money(2), Dest:b.To(b.DestAccount(b.ExprAccount("bob")))}},
   b.To(b.DestOneof([]b.DestInorderClause{{Max:money(2), Dest:b.To(b.DestAccount(b.ExprAccount("carol")))}}, b.To(b.DestAccount(b.ExprAccount("dan"))))),
  )),
 )
 exprVars, _, expr := b.BuildProgram(
  b.StmtSetTxMeta("number", b.ExprAdd(b.ExprNumberBigInt(large), b.ExprNumberVar(new(big.Int).Neg(new(big.Int).Lsh(big.NewInt(1),80))))),
  b.StmtSetTxMeta("money", b.ExprMonetarySub(money(19), money(6))),
  b.StmtSetTxMeta("portion", b.ExprPortionDiv(b.ExprNumberVar(big.NewInt(2)), n(5))),
  b.StmtSetTxMeta("inline", b.ExprStringLit("plain text")),
  b.StmtSetTxMeta("account", b.UnsafeAccount("alice")),
  b.StmtSetTxMeta("asset", b.UnsafeAsset("USD")),
 )
 subVars, _, sub := b.BuildProgram(
  b.StmtSetTxMeta("number", b.ExprSub(b.NewNumberVarFromMeta(b.ExprAccount("calculation"), "sum"), n(4))),
 )
 flaggedVars, _, flagged := b.BuildProgramWithFeatureFlags([]string{"experimental-oneof","unknown-feature"}, b.StmtSetTxMeta("x",n(1)))
 delegate := b.NewAccountVarFromMeta(b.ExprAccount("config"), "delegate")
 derivedBalance := b.NewMonetaryVarFromBalance(delegate, b.ExprAsset("USD"))
 chainedVars, _, chained := b.BuildProgram(
  b.StmtSetTxMeta("funds", derivedBalance),
  b.StmtSetTxMeta("delegate", delegate),
  b.StmtSetTxMeta("again", derivedBalance),
 )
 derivedVars, _, derived := b.BuildProgramWithFeatureFlags([]string{"experimental-oneof"},
  b.StmtSetTxMeta("initial", b.NewMonetaryVarFromBalance(b.ExprAccount("alice"), b.ExprAsset("USD"))),
  b.StmtSetTxMeta("label", b.NewStringVarFromMeta(b.ExprAccount("config"), "label")),
  b.StmtSend(money(3), b.SrcOneof(b.SrcAccount(b.ExprAccount("alice")), b.SrcAccount(b.World())), b.DestAccount(b.ExprAccount("bob"))),
 )
 parsedFlagged:=velqora.Parse(flagged)
 if len(parsedFlagged.GetParsingErrors())!=0 {panic("unknown selection generated malformed source")}
 _, unknownErr := parsedFlagged.Run(context.Background(), flaggedVars, velqora.StaticStore{})
 var unknownFeature velqora.InvalidFeature
 unknownClassified:=errors.As(unknownErr,&unknownFeature)
 out := map[string]any{"first":map[string]any{"Source":first,"Vars":firstVars}, "saved":map[string]any{"Source":saved,"Vars":saveVars}, "nested":map[string]any{"Source":nested,"Vars":nestedVars}, "portions":map[string]any{"Source":portions,"Vars":portionVars}, "savedAll":map[string]any{"Source":savedAll,"Vars":saveAllVars}, "choice":map[string]any{"Source":choice,"Vars":choiceVars}, "allotted":map[string]any{"Source":allotted,"Vars":allottedVars}, "destinations":map[string]any{"Source":destinations,"Vars":destVars}, "external":map[string]any{"Source":src,"Vars":vars}, "expr":map[string]any{"Source":expr,"Vars":exprVars}, "subtraction":map[string]any{"Source":sub,"Vars":subVars}, "derived":map[string]any{"Source":derived,"Vars":derivedVars}, "chained":map[string]any{"Source":chained,"Vars":chainedVars}, "names":[]string{aName,cName,amountName,textName,assetName}, "invalid":[]bool{invalid(""),invalid("Upper"),invalid("two_words"),invalid("a1")}, "unknown":unknownClassified}
 if err:=json.NewEncoder(os.Stdout).Encode(out); err!=nil { panic(fmt.Sprint(err)) }
}'''


def build_cases(tmp_path):
    path = tmp_path / 'builder_driver.go'
    path.write_text(DRIVER, encoding='utf-8')
    proc = run_command(['go', 'run', str(path)], timeout=120)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_constructed_statements_execute_in_order(tmp_path):
    cases = build_cases(tmp_path)
    row = execute_transfers(tmp_path, [cases['first']])[0]
    assert 'error' not in row, row
    assert row['result']['postings'] == [posting_row('world', 'alice', 20), posting_row('alice', 'bob', 20)]
    assert row['result']['accountsMeta'] == [{'account': 'bob', 'key': 'note', 'value': 'done'}]
    saved = dict(cases['saved'], Balances=[balance_row('alice', 10)])
    nested = dict(cases['nested'], Balances=[balance_row('alice', 8), balance_row('carol', 1)])
    saved_row, nested_row, portion_row = execute_transfers(tmp_path, [saved, nested, cases['portions']])
    assert 'error' not in saved_row, saved_row
    assert saved_row['result']['postings'] == [posting_row('alice', 'bob', 7)]
    assert 'error' not in nested_row, nested_row
    assert nested_row['result']['postings'] == [posting_row('alice', 'bob', 2), posting_row('carol', 'bob', 3)]
    assert 'error' not in portion_row, portion_row
    assert portion_row['result']['postings'] == [posting_row('world', 'bob', 3)]
    choice = dict(cases['choice'], Balances=[balance_row('alice', 8), balance_row('carol', 1)])
    allotted = dict(cases['allotted'], Balances=[balance_row('alice', 3), balance_row('carol', 6)])
    save_all_row, choice_row, allotted_row = execute_transfers(tmp_path, [cases['savedAll'], choice, allotted])
    assert 'error' not in save_all_row, save_all_row
    assert save_all_row['result']['postings'] == [posting_row('world', 'alice', 10)]
    assert 'error' not in choice_row, choice_row
    assert choice_row['result']['postings'] == [posting_row('alice', 'bob', 2), posting_row('dan', 'bob', 3)]
    assert 'error' not in allotted_row, allotted_row
    assert allotted_row['result']['postings'] == [posting_row('alice', 'bob', 3), posting_row('carol', 'bob', 6)]
    dest_row, = execute_transfers(tmp_path, [cases['destinations']])
    assert 'error' not in dest_row, dest_row
    assert dest_row['result']['postings'] == [posting_row('world', 'bob', 2), posting_row('world', 'dan', 3)]


def test_external_bindings_and_feature_selection(tmp_path):
    cases = build_cases(tmp_path)
    assert len(set(cases['names'])) == 5
    assert all(cases['names'])
    assert all(cases['invalid'])
    assert cases['unknown']
    declaration = re.search(r'#!\s*\[\s*feature\s*\(([^)]*)\)\s*\]', cases['choice']['Source'])
    assert declaration, cases['choice']['Source']
    selections = json.loads('[' + declaration[1] + ']')
    assert {'experimental-oneof', 'experimental-get-amount-function'} <= set(selections)
    choice = dict(cases['choice'], Balances=[balance_row('alice', 8), balance_row('carol', 1)])
    choice_row, = execute_transfers(tmp_path, [choice])
    assert 'error' not in choice_row, choice_row
    assert choice_row['result']['postings'] == [posting_row('alice', 'bob', 2), posting_row('dan', 'bob', 3)]
    row = execute_transfers(tmp_path, [cases['external']])[0]
    assert 'error' not in row, row
    assert row['result']['postings'] == [posting_row('world', 'alice', (1 << 100) + 17), posting_row('alice', 'bob', (1 << 100) + 7)]
    assert row['result']['txMeta'] == {'text': 'quote " slash \\ newline\nend'}
    derived = dict(cases['derived'], Balances=[balance_row('alice', 8)], Meta=[{'account': 'config', 'key': 'label', 'value': 'ready'}])
    row, = execute_transfers(tmp_path, [derived])
    assert 'error' not in row, row
    assert row['result']['txMeta'] == {'initial': 'USD 8', 'label': 'ready'}
    assert row['result']['postings'] == [posting_row('alice', 'bob', 3)]
    chained = dict(cases['chained'], Balances=[balance_row('treasury', 29)],
                   Meta=[{'account': 'config', 'key': 'delegate', 'value': 'treasury'}])
    row, = execute_transfers(tmp_path, [chained])
    assert row['result']['txMeta'] == {'delegate': 'treasury', 'funds': 'USD 29', 'again': 'USD 29'}
    # Repeated references must produce one declaration, observed through the public parser.
    external = cases['external']
    external['Vars'][cases['names'][0]] = 'different'
    row, = execute_transfers(tmp_path, [external])
    assert row['result']['postings'] == [posting_row('world', 'different', (1 << 100) + 17), posting_row('different', 'bob', (1 << 100) + 7)]


def test_constructed_expressions_and_inline_values(tmp_path):
    cases = build_cases(tmp_path)
    row = execute_transfers(tmp_path, [cases['expr']])[0]
    assert 'error' not in row, row
    expected_sum = (1 << 100) - (1 << 80)
    assert row['result']['txMeta'] == {'number': str(expected_sum), 'money': 'USD 13', 'portion': '2/5', 'inline': 'plain text', 'account': 'alice', 'asset': 'USD'}
    subtraction = dict(cases['subtraction'], Meta=[{
        'account': 'calculation', 'key': 'sum', 'value': str(expected_sum)}])
    number_row, = execute_transfers(tmp_path, [subtraction])
    assert 'error' not in number_row, number_row
    assert number_row['result']['txMeta'] == {'number': str(expected_sum - 4)}



def test_metadata_derived_value_types(tmp_path):
    driver = r'''package main
import (
 "encoding/json"
 "os"
 b "github.com/velqora/velqora/builder"
)
func main() {
 account := b.ExprAccount("settings")
 vars, _, source := b.BuildProgram(
  b.StmtSetTxMeta("number", b.NewNumberVarFromMeta(account, "number")),
  b.StmtSetTxMeta("asset", b.NewAssetVarFromMeta(account, "asset")),
  b.StmtSetTxMeta("portion", b.NewPortionVarFromMeta(account, "portion")),
  b.StmtSetTxMeta("monetary", b.NewMonetaryVarFromMeta(account, "monetary")),
 )
 if err:=json.NewEncoder(os.Stdout).Encode(map[string]any{"Source":source,"Vars":vars}); err!=nil { panic(err) }
}'''
    path = tmp_path / 'metadata_builder.go'
    path.write_text(driver, encoding='utf-8')
    built = run_command(['go', 'run', str(path)], timeout=120)
    assert built.returncode == 0, built.stderr
    program = json.loads(built.stdout)
    values = [
        {'number': '-123456789012345678901234567890', 'asset': 'GBP/2',
         'portion': '40%', 'monetary': 'CAD/3 123456789012345678901234567890'},
        {'number': '37', 'asset': 'CAD/3', 'portion': '2/6', 'monetary': 'GBP/2 -19'},
    ]
    cases = [dict(program, Meta=[{'account': 'settings', 'key': key, 'value': value}
                                for key, value in entries.items()]) for entries in values]
    for row, entries, portion in zip(execute_transfers(tmp_path, cases), values, ('2/5', '1/3')):
        assert 'error' not in row, row
        assert row['result']['txMeta'] == {**entries, 'portion': portion}
        assert row['result']['postings'] == []
