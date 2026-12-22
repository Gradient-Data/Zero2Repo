# feature: F02
import json
import random
from fractions import Fraction

from _helpers import run_command


DRIVER = r'''package main
import (
 "context"
 "encoding/json"
 "errors"
 "os"
 "math/big"
 "strings"
 "github.com/velqora/velqora"
)
type request struct { Source string; Vars map[string]string; Balances velqora.Balances; Meta velqora.AccountsMetadata; Flags []string; FailMeta bool }
type store struct { velqora.StaticStore; fail bool }
var cause = errors.New("test ledger failure")
func is[T error](err error) bool { var target T; return errors.As(err, &target) }
func kind(err error) string {
 switch {
 case is[velqora.InvalidAccountName](err): return "InvalidAccountName"
 case is[velqora.InvalidAsset](err): return "InvalidAsset"
 case is[velqora.MissingVariableErr](err): return "MissingVariableErr"
 case is[velqora.BadPortionParsingErr](err): return "BadPortionParsingErr"
 case is[velqora.NegativeBalanceError](err): return "NegativeBalanceError"
 case is[velqora.MetadataNotFound](err): return "MetadataNotFound"
 case is[velqora.InvalidNumberLiteral](err): return "InvalidNumberLiteral"
 case is[velqora.QueryMetadataError](err): return "QueryMetadataError"
 case is[velqora.InvalidNestedMeta](err): return "InvalidNestedMeta"
 case is[velqora.ExperimentalFeature](err): return "ExperimentalFeature"
 case is[velqora.InvalidFeature](err): return "InvalidFeature"
 case is[velqora.InvalidScope](err): return "InvalidScope"
 case is[velqora.CannotCastToString](err): return "CannotCastToString"
 case is[velqora.CannotCastScopedAccountToString](err): return "CannotCastScopedAccountToString"
 case is[velqora.UnboundFunctionErr](err): return "UnboundFunctionErr"
 case is[velqora.BadArityErr](err): return "BadArityErr"
 case is[velqora.TypeError](err): return "TypeError"
 default: return "other"
 }
}
func (s store) GetAccountsMetadata(ctx context.Context, q velqora.MetadataQuery) (velqora.AccountsMetadata,error) {
 if s.fail { return nil, cause }; return s.StaticStore.GetAccountsMetadata(ctx,q)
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
 var cases []request
 if err := json.NewDecoder(os.Stdin).Decode(&cases); err != nil { panic(err) }
 out := make([]any,0,len(cases))
 for _, c := range cases {
  flags := map[string]struct{}{}; for _, f := range c.Flags { flags[f]=struct{}{} }
  result, err := velqora.Parse(c.Source).RunWithFeatureFlags(context.Background(),c.Vars,store{velqora.StaticStore{Balances:c.Balances,Meta:c.Meta},c.FailMeta},flags)
  if err != nil { out=append(out,map[string]any{"error":kind(err),"cause":errors.Is(err,cause)}); continue }
  row:=map[string]any{"result":result}
  if !strings.Contains(c.Source,"with scaling through") {
   encoder,program,e:=velqora.CompileWithFeatureFlags(c.Source,flags); if e!=nil { panic(e) }
   vars,e:=encoder.Encode(c.Vars); if e!=nil { panic(e) }
   program,e=velqora.DecodeCompiledProgram(program.Encode()); if e!=nil { panic(e) }
   vars,e=velqora.DecodeVars(vars.Encode()); if e!=nil { panic(e) }
   compiled,e:=velqora.ExecVm(context.Background(),velqora.NewVm(program),&vars,compiledStore{velqora.StaticStore{Balances:c.Balances,Meta:c.Meta}}); if e!=nil { panic(e) }
   row["compiled"]=compiled
  }
  out=append(out,row)
 }
 if err := json.NewEncoder(os.Stdout).Encode(out); err != nil { panic(err) }
}'''


def execute_values(tmp_path, cases):
    driver = tmp_path / 'values.go'
    driver.write_text(DRIVER, encoding='utf-8')
    proc = run_command(['go', 'run', str(driver)], input=json.dumps(cases), timeout=120)
    assert proc.returncode == 0, proc.stderr
    rows = json.loads(proc.stdout)
    assert len(rows) == len(cases)
    for case, row in zip(cases, rows):
        if 'compiled' in row:
            assert row['compiled']['postings'] == row['result']['postings'], case
            assert (row['compiled']['txMeta'] or {}) == (row['result']['txMeta'] or {}), case
    return rows


def test_bindings_and_validation(tmp_path):
    source = '''vars { account $a asset $b string $s number $n portion $p monetary $m number $d = $n + 2 }
set_tx_meta("a", $a) set_tx_meta("b", $b) set_tx_meta("s", $s)
set_tx_meta("n", $n) set_tx_meta("p", $p) set_tx_meta("m", $m) set_tx_meta("d", $d)'''
    values = {'a': 'user_1:sub-2', 'b': 'USD/2', 's': ' \thello \"world\"\\path\n雪 ', 'n': '17', 'p': '1/2', 'm': 'EUR 23', 'd': '999'}
    cases = [{'Source': source, 'Vars': values}]
    cases += [{'Source': 'vars { account $a }', 'Vars': {'a': v}} for v in ('a::b', 'a.b')]
    cases += [{'Source': 'vars { asset $a }', 'Vars': {'a': v}} for v in ('usd', 'ABCDEFGHIJKLMNOPQR', 'USD/1234567')]
    cases += [{'Source': 'vars { number $n }', 'Vars': {}}, {'Source': 'vars { portion $p }', 'Vars': {'p': '3/2'}}]
    results = execute_values(tmp_path, cases)
    assert results[0]['result']['txMeta'] == {'a': 'user_1:sub-2', 'b': 'USD/2', 's': ' \thello \"world\"\\path\n雪 ', 'n': '17', 'p': '1/2', 'm': 'EUR 23', 'd': '19'}
    assert [r['error'] for r in results[1:]] == ['InvalidAccountName'] * 2 + ['InvalidAsset'] * 3 + ['MissingVariableErr', 'BadPortionParsingErr']
    boundary_source = 'vars { account $a asset $b } set_tx_meta("a", $a) set_tx_meta("b", $b)'
    boundary = {'a': 'A_9-z:child', 'b': 'ABCDEFGHIJKLMNOPQ/123456'}
    extra = [{'Source': boundary_source, 'Vars': boundary},
             {'Source': 'vars { number $n }', 'Vars': {'n': '1.5'}},
             {'Source': 'vars { monetary $m }', 'Vars': {'m': 'invalid'}},
             {'Source': 'vars { portion $p }', 'Vars': {'p': '1/0'}},
             {'Source': 'vars { unknown $x }', 'Vars': {'x': 'value'}},
             {'Source': 'set_tx_meta("x", $undeclared)'}]
    portions = 'vars { portion $whole portion $none number $neg } set_tx_meta("whole", $whole) set_tx_meta("none", $none) set_tx_meta("neg", $neg)'
    extra += [{'Source': portions, 'Vars': {'whole': '100%', 'none': '0/5', 'neg': '-123456789012345678901234567890'}},
              {'Source': 'vars { portion $p }', 'Vars': {'p': '101%'}},
              {'Source': 'vars { portion $p }', 'Vars': {'p': '-1/2'}}]
    rows = execute_values(tmp_path, extra)
    assert rows[6]['result']['txMeta'] == {'whole': '1/1', 'none': '0/1', 'neg': '-123456789012345678901234567890'}
    assert [r.get('error') for r in rows[7:]] == ['BadPortionParsingErr'] * 2
    assert rows[0]['result']['txMeta'] == boundary
    assert rows[1]['error'] == 'InvalidNumberLiteral'
    assert rows[3]['error'] == 'BadPortionParsingErr'
    assert all('error' in r for r in (rows[2], *rows[4:6]))


def test_arithmetic(tmp_path):
    cases = [{'Source': '''vars { number $x = 100000000000000000000 + 9 - 3 portion $p = 1 / 3
      number $grouped = 20 - (4 + 3) number $left = 20 - 4 - 3 number $negative = -(4 + 3)
      portion $ratio = (1 + 1) / 4 number $tight = -4 + 3
      monetary $money = [USD 20] - ([USD 4] + [USD 3]) }
      set_tx_meta("x", $x) set_tx_meta("p", $p) set_tx_meta("grouped", $grouped)
      set_tx_meta("left", $left) set_tx_meta("ratio", $ratio) set_tx_meta("negative", $negative) set_tx_meta("money", $money) set_tx_meta("tight", $tight)'''}]
    # Without parentheses division binds first, so a number is added to a portion.
    cases += [{'Source': s} for s in ('vars { number $x = 1 + "a" }', 'vars { portion $x = 1 + 1 / 4 }',
                                      'vars { monetary $x = [USD 1] + [EUR 1] }', 'vars { portion $x = 1 / 0 }')]
    results = execute_values(tmp_path, cases)
    assert results[0]['result']['txMeta'] == {'x': '100000000000000000006', 'p': '1/3', 'grouped': '13', 'left': '13', 'ratio': '1/2', 'negative': '-7', 'money': 'USD 13', 'tight': '-1'}
    assert [r.get('error') for r in results[1:3]] == ['TypeError'] * 2, results
    assert all('error' in result for result in results[3:])
    rng = random.SystemRandom()
    cases, expected = [], []
    for _ in range(12):
        a, b, c = (rng.randrange(-10**35, 10**35) for _ in range(3))
        numerator, denominator = rng.randrange(1, 200), rng.randrange(201, 900)
        cases.append({'Source': 'vars { number $a number $b number $c portion $p = -$a / $b } '
                      'set_tx_meta("n", $a - ($b + $c)) set_tx_meta("m", [USD $a] + [USD $b]) '
                      'set_tx_meta("p", $p)',
                      'Vars': {'a': str(numerator), 'b': str(denominator), 'c': str(c)}})
        ratio = Fraction(-numerator, denominator)
        expected.append({'n': str(numerator - denominator - c), 'm': f'USD {numerator + denominator}',
                         'p': f'{ratio.numerator}/{ratio.denominator}'})
        # A second expression exercises huge values rather than just huge bindings.
        cases.append({'Source': 'vars { number $a number $b number $c } '
                      'set_tx_meta("n", -($a - $b) + $c) set_tx_meta("m", [EUR $a] - [EUR $b]) '
                      'set_tx_meta("negm", -([EUR $a] - [EUR $b]))',
                      'Vars': {'a': str(a), 'b': str(b), 'c': str(c)}})
        expected.append({'n': str(-(a-b)+c), 'm': f'EUR {a-b}', 'negm': f'EUR {b-a}'})
    assert [r['result']['txMeta'] for r in execute_values(tmp_path, cases)] == expected


def test_balance_reads(tmp_path):
    source = '''#![feature("experimental-mid-script-function-call")]
vars { monetary $initial = balance(@a, USD) monetary $missing = balance(@z, USD) }
send [USD 3] ( source = @a destination = @b )
set_tx_meta("initial", $initial) set_tx_meta("missing", $missing) set_tx_meta("after", balance(@a, USD))
save [USD 2] from @a
set_tx_meta("after_save", balance(@a, USD))'''
    rows = [{'Account': 'a', 'Asset': 'USD', 'Amount': 10}]
    results = execute_values(tmp_path, [{'Source': source, 'Balances': rows}, {'Source': 'vars { monetary $x = balance(@a, USD) }', 'Balances': [{'Account': 'a', 'Asset': 'USD', 'Amount': -1}]}])
    assert results[0]['result']['txMeta'] == {'initial': 'USD 10', 'missing': 'USD 0', 'after': 'USD 7', 'after_save': 'USD 5'}
    assert results[1]['error'] == 'NegativeBalanceError'


def test_metadata_reads(tmp_path):
    source = 'vars { number $n = meta(@a, "k") } set_tx_meta("n", $n)'
    results = execute_values(tmp_path, [
        {'Source': source, 'Meta': [{'Account': 'a', 'Key': 'k', 'Value': '42'}]},
        {'Source': source}, {'Source': source, 'Meta': [{'Account': 'a', 'Key': 'k', 'Value': 'no'}]},
        {'Source': source, 'FailMeta': True},
        {'Source': 'vars { number $n = 1 + meta(@a, "k") }', 'Flags': ['experimental-mid-script-function-call']},
    ])
    assert results[0]['result']['txMeta'] == {'n': '42'}
    assert [r['error'] for r in results[1:]] == ['MetadataNotFound', 'InvalidNumberLiteral', 'QueryMetadataError', 'InvalidNestedMeta']
    assert results[3]['cause']
    typed = [('account', 'user:child', 'user:child', '!'),
             ('asset', 'EUR/2', 'EUR/2', 'bad'),
             ('string', 'hello world', 'hello world', None),
             ('portion', '25%', '1/4', '3/2'),
             ('monetary', 'USD 17', 'USD 17', 'bad')]
    cases = []
    for typ, value, _, invalid in typed:
        src = f'vars {{ {typ} $v = meta(@a, "k") }} set_tx_meta("v", $v)'
        cases.append({'Source': src, 'Meta': [{'Account': 'a', 'Key': 'k', 'Value': value}]})
        if invalid is not None:
            cases.append({'Source': src, 'Meta': [{'Account': 'a', 'Key': 'k', 'Value': invalid}]})
    rows = iter(execute_values(tmp_path, cases))
    for _, _, expected, invalid in typed:
        assert next(rows)['result']['txMeta'] == {'v': expected}
        if invalid is not None:
            assert 'error' in next(rows)


def test_feature_selections(tmp_path):
    source = 'vars { number $n = get_amount([USD 23]) } set_tx_meta("n", $n)'
    results = execute_values(tmp_path, [{'Source': source}, {'Source': source, 'Flags': ['experimental-get-amount-function']}, {'Source': '#![feature("unknown-feature")]'}])
    assert results[0]['error'] == 'ExperimentalFeature'
    assert results[1]['result']['txMeta'] == {'n': '23'}
    assert results[2]['error'] == 'InvalidFeature'
    combined = '''#![feature("experimental-get-asset-function")]
vars { asset $asset = get_asset([EUR 23]) monetary $debt = overdraft(@a, EUR) }
set_tx_meta("asset", $asset) set_tx_meta("debt", $debt)'''
    flags = ['experimental-overdraft-function']
    rows = execute_values(tmp_path, [
        {'Source': combined, 'Flags': flags, 'Balances': [{'Account': 'a', 'Asset': 'EUR', 'Amount': -9}]},
        {'Source': combined, 'Flags': flags, 'Balances': [{'Account': 'a', 'Asset': 'EUR', 'Amount': 4}]},
        {'Source': combined},
        {'Source': 'set_tx_meta("n", get_amount([USD 23]))', 'Flags': ['experimental-get-amount-function']},
        {'Source': 'set_tx_meta("n", get_amount([USD 23]))', 'Flags': ['experimental-mid-script-function-call']},
        {'Source': 'set_tx_meta("n", get_amount([USD 23]))', 'Flags': ['experimental-get-amount-function', 'experimental-mid-script-function-call']},
    ])
    assert rows[0]['result']['txMeta'] == {'asset': 'EUR', 'debt': 'EUR 9'}
    assert rows[1]['result']['txMeta'] == {'asset': 'EUR', 'debt': 'EUR 0'}
    assert [row['error'] for row in rows[2:5]] == ['ExperimentalFeature'] * 3
    assert rows[5]['result']['txMeta'] == {'n': '23'}
    # Each gated construct needs its own selection: every other selection does not enable it.
    selections = ['experimental-get-amount-function', 'experimental-get-asset-function',
                  'experimental-overdraft-function', 'experimental-scoped-function',
                  'experimental-account-interpolation', 'experimental-mid-script-function-call',
                  'experimental-oneof', 'experimental-asset-colors', 'experimental-asset-scaling']
    gated = [
        ('experimental-get-amount-function', 'vars { number $v = get_amount([USD 23]) } set_tx_meta("v", $v)', {'v': '23'}),
        ('experimental-get-asset-function', 'vars { asset $v = get_asset([EUR 2]) } set_tx_meta("v", $v)', {'v': 'EUR'}),
        ('experimental-overdraft-function', 'vars { monetary $v = overdraft(@a, USD) } set_tx_meta("v", $v)', {'v': 'USD 0'}),
        ('experimental-scoped-function', 'vars { account $v = scoped(@a, "s") } set_tx_meta("v", "scoped")', {'v': 'scoped'}),
        ('experimental-account-interpolation', 'vars { number $n = 4 } set_tx_meta("v", @user:$n)', {'v': 'user:4'}),
        ('experimental-mid-script-function-call', 'set_tx_meta("v", balance(@a, USD))', {'v': 'USD 0'}),
        ('experimental-oneof', 'send [USD 1] (source = oneof { @world } destination = @b) set_tx_meta("v", "chosen")', {'v': 'chosen'}),
        ('experimental-asset-scaling', 'send [USD 2] (source = @world destination = @a) send [USD 1] (source = @a with scaling through @swap destination = @b) set_tx_meta("v", "scaled")', {'v': 'scaled'}),
        ('experimental-asset-colors', 'send [USD 1] (source = @world \\ "RED" destination = @b) set_tx_meta("v", "colored")', {'v': 'colored'}),
    ]
    checks = []
    for own, src, _ in gated:
        checks.append({'Source': src})
        checks.append({'Source': src, 'Flags': [f for f in selections if f != own]})
        checks.append({'Source': src, 'Flags': [own]})
    gate_rows = iter(execute_values(tmp_path, checks))
    for own, _, expected in gated:
        assert next(gate_rows).get('error') == 'ExperimentalFeature', f'{own} enabled by default'
        assert next(gate_rows).get('error') == 'ExperimentalFeature', own
        assert next(gate_rows).get('result', {}).get('txMeta') == expected, own


def test_scopes_and_interpolation(tmp_path):
    flags = ['experimental-scoped-function', 'experimental-account-interpolation']
    cases = [
        {'Source': 'vars { account $a = scoped(@alice, "bad!") }', 'Flags': flags},
        {'Source': 'vars { monetary $m } set_tx_meta("k", @acc:$m)', 'Vars': {'m': 'USD 1'}, 'Flags': flags},
        {'Source': 'vars { account $a = scoped(@alice, "s") } set_tx_meta("k", @acc:$a)', 'Flags': flags},
        {'Source': 'vars { number $n = unknown_fn(1) }'},
        {'Source': 'vars { monetary $m = balance(@alice) }'}, {'Source': 'set_tx_meta(@a, "x")'},
        {'Source': 'vars { number $n = 42 } set_tx_meta("k", @user:$n)', 'Flags': flags},
    ]
    results = execute_values(tmp_path, cases)
    assert [r['error'] for r in results[:-1]] == ['InvalidScope', 'CannotCastToString', 'CannotCastScopedAccountToString', 'UnboundFunctionErr', 'BadArityErr', 'TypeError']
    assert results[-1]['result']['txMeta'] == {'k': 'user:42'}
    interpolated = execute_values(tmp_path, [
        {'Source': 'vars { string $s = "child_9" } set_tx_meta("k", @user:$s)', 'Flags': flags},
        {'Source': 'vars { string $s = "bad!" } set_tx_meta("k", @user:$s)', 'Flags': flags},
    ])
    assert interpolated[0]['result']['txMeta'] == {'k': 'user:child_9'}
    assert interpolated[1]['error'] == 'InvalidAccountName'
    source = '''vars {
 account $one = scoped(@alice, "one")
 account $two = scoped($one, "two_9")
 account $plain = scoped($two, "")
 monetary $a = balance($one, USD) monetary $b = balance($two, USD) monetary $c = balance($plain, USD)
 string $m = meta($two, "key")
 }
 set_tx_meta("a", $a) set_tx_meta("b", $b) set_tx_meta("c", $c) set_tx_meta("m", $m)
 set_tx_meta("account", @prefix:$plain)'''
    row, = execute_values(tmp_path, [{'Source': source, 'Flags': flags,
        'Balances': [{'Account': 'alice', 'Scope': 'one', 'Asset': 'USD', 'Amount': 3},
                     {'Account': 'alice', 'Scope': 'two_9', 'Asset': 'USD', 'Amount': 7},
                     {'Account': 'alice', 'Asset': 'USD', 'Amount': 11}],
        'Meta': [{'Account': 'alice', 'Scope': 'two_9', 'Key': 'key', 'Value': 'scoped'}]}])
    assert row['result']['txMeta'] == {'a': 'USD 3', 'b': 'USD 7', 'c': 'USD 11', 'm': 'scoped', 'account': 'prefix:alice'}
