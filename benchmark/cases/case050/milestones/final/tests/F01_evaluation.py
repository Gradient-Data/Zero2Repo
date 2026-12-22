# feature: F01
import base64
import json
from decimal import Decimal
from fractions import Fraction

import pytest

from _helpers import assert_data_equal, build_cli, build_go_driver, run_process


DRIVER = r'''
package main
import (
 "encoding/json"
 "fmt"
 "math/big"
 "os"
 "velnoralang.invalid/go/velnora/velnoracontext"
 "velnoralang.invalid/go/velnora/errors"
)
func main() {
 c := velnoracontext.New()
 var v = c.CompileString(os.Args[2])
 if os.Args[1] == "bytesource" { v = c.CompileBytes([]byte(os.Args[2])) }
 out := map[string]any{}
 var err error
 switch os.Args[1] {
 case "string": out["value"], err = v.String()
 case "bytes": out["value"], err = v.Bytes()
 case "bool": out["value"], err = v.Bool()
 case "int": var n *big.Int; n, err = v.Int(nil); if err == nil { out["value"] = n.String() }
 case "number": var m big.Int; var e int; e, err = v.MantExp(&m); if err == nil { out["mantissa"] = m.String(); out["exponent"] = e }
 default: var b []byte; b, err = v.MarshalJSON(); if err == nil { out["value"] = json.RawMessage(b) }
 }
 if err != nil {
  out["error"] = true
  lines := []int{}
  for _, p := range errors.Positions(err) { lines = append(lines, p.Line()) }
  out["positions"] = lines
 }
 if err := json.NewEncoder(os.Stdout).Encode(out); err != nil { fmt.Fprintln(os.Stderr, err); os.Exit(1) }
}
'''


@pytest.fixture(scope="module")
def driver(tmp_path_factory):
    return build_go_driver(DRIVER, tmp_path_factory.mktemp("f01") / "driver")


def evaluate(driver, source, kind="json"):
    result = run_process([driver, kind, source])
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def value(driver, source, expected, kind="json"):
    result = evaluate(driver, source, kind)
    assert "error" not in result, result
    assert_data_equal(result["value"], expected)


def rejected(driver, source, kind="json", located=None):
    result = evaluate(driver, source, kind)
    assert result.get("error") is True, result
    if located is not None:
        # ``located`` is the one-based source line holding the malformed text.
        assert located in result["positions"], result


def test_source_values_and_syntax(driver):
    source = '{n: null, b: true, i: 42, d: 1.25, s: "text", list: [1, false], obj: {x: 3}}'
    expected = {"n": None, "b": True, "i": 42, "d": 1.25, "s": "text", "list": [1, False], "obj": {"x": 3}}
    value(driver, source, expected)
    value(driver, source, expected, "bytesource")
    value(driver, "'abc\\x00'", base64.b64encode(b"abc\0").decode(), "bytes")
    rejected(driver, '{a: [1,}', located=1)
    # The location follows the malformed text rather than a fixed first line.
    rejected(driver, 'a: 1\nb: 2\nc: [1,}\n', located=3)
    rejected(driver, 'a: 1\nb: 2\nc: [1,}\n', "bytesource", located=3)


def test_numeric_precision(driver):
    for integer in (2**255 + 123456789, 2**256 - 1, -(2**255), -(2**256) + 977):
        value(driver, str(integer), str(integer), "int")
    # Exact integer arithmetic at the promised width, not just exact literals.
    for expression, expected in [(f"{2**255 + 9} - {2**255}", 9), (f"{2**127} * {2**127}", 2**254),
                                 (f"{2**255} + {2**255 - 1}", 2**256 - 1)]:
        value(driver, expression, str(expected), "int")
    # Exact fractions judge the decoded value. A decimal or a 256-bit binary
    # significand both land within one unit in 2**255; 34 digits or a float do not.
    for source, expected in [
        ("1234567890123456789012345678901234567890123456789012345678901234567890123.25",
         Fraction(123456789012345678901234567890123456789012345678901234567890123456789012325, 100)),
        ("-1234567890123456789012345678901234567890123456789012345678901234567890123.75",
         Fraction(-123456789012345678901234567890123456789012345678901234567890123456789012375, 100)),
        # FP-01.02/03 apply the precision guarantee to arithmetic too.
        (f"{2**190}.25 - {2**190}", Fraction(1, 4)),
        (f"{2**190}.25 + 1.0", Fraction(2**190) + Fraction(5, 4)),
        ("0.5", Fraction(1, 2)),
        ("1e9800", Fraction(10) ** 9800), ("1e-9800", Fraction(10) ** -9800),
        ("-1.25e-9000", Fraction(-5, 4) * Fraction(10) ** -9000), ("3.5e400", Fraction(7, 2) * Fraction(10) ** 400),
    ]:
        result = evaluate(driver, source, "number")
        assert "error" not in result, result
        # Parse the full integer exactly without changing Python's global digit limit.
        mantissa = result["mantissa"]
        assert mantissa.removeprefix("-").isascii() and mantissa.removeprefix("-").isdigit()
        decoded = Fraction(Decimal(mantissa)) * Fraction(10) ** result["exponent"]
        assert abs(decoded - expected) <= abs(expected) * Fraction(1, 2**255), (source, result)


def test_scalar_operators(driver):
    for expression, expected in [("7+5", 12), ("7-5", 2), ("7*5", 35), ("7/2", 3.5), ("-3 + +5", 2),
                                 ("-7/2", -3.5), ("6/4", 1.5), ("1.5*2", 3), ("0.25+0.5", 0.75),
                                 # Every ordered operator, on both sides of each kind's boundary.
                                 ("2 < 3", True), ("3 < 2", False), ("2 < 2", False), ("2 <= 2", True),
                                 ("3 <= 2", False), ("3 > 2", True), ("2 > 3", False), ("2 > 2", False),
                                 ("2 >= 2", True), ("2 >= 3", False), ("2 < 2.5", True), ("2.5 < 2", False),
                                 ('"ant" < "bee"', True), ('"bee" < "ant"', False), ('"ab" < "abc"', True),
                                 ('"b" >= "abc"', True), ('"Z" < "a"', True),
                                 ("'ab' < 'ac'", True), ("'ac' < 'ab'", False), ("'ab' >= 'ab'", True),
                                 (r"'\xff' > 'a'", True), (r"'\x00' > 'a'", False),
                                 ('"alphabet" =~ "^alpha"', True), ('"alphabet" =~ "^beta"', False),
                                 ('"alphabet" !~ "^beta"', True), ('"alphabet" !~ "^alpha"', False),
                                 ("true && false", False), ("false && true", False), ("true && true", True), ("false && false", False),
                                 ("false || true", True), ("true || false", True), ("true || true", True), ("false || false", False), ("!true", False), ("!false", True)]:
        value(driver, expression, expected)
    for expression in ("1/0", "1.5/0", '1 + "x"', 'true && 1', '1 || true', '!1', '-"a"',
                       '"a" < 1', "'a' < \"a\"", 'true < false', 'null < 1',
                       '1 =~ "a"', '"a" =~ 1'):
        rejected(driver, expression)


def test_literal_interpretation(driver):
    value(driver, r'"a\n☺"', "a\n☺", "string")
    value(driver, r'"\t\"\\\U0001F600"', "\t\"\\\U0001f600", "string")
    # Raw delimiters: backslashes stay literal, the caller's hash count selects
    # the delimiter, and an escape spelled with that count still applies.
    value(driver, '#"a\\n"#', r"a\n", "string")
    value(driver, '##"x"#y\\#n"##', 'x"#y\\#n', "string")
    value(driver, '#"a\\#nb"#', "a\nb", "string")
    value(driver, "#'a\\n'#", base64.b64encode(rb"a\n").decode(), "bytes")
    value(driver, '"""\nline one\nline two\n"""', "line one\nline two", "string")
    value(driver, '#"""\nraw\\n one\nraw two\n"""#', "raw\\n one\nraw two", "string")
    value(driver, "\'\'\'\nby\\x00te\nline\n\'\'\'", base64.b64encode(b"by\x00te\nline").decode(), "bytes")
    value(driver, r"'a\x00\xff'", base64.b64encode(b"a\x00\xff").decode(), "bytes")
    for source in (r'"\q"', r'"\uD800"'):
        rejected(driver, source, "string", located=1)
    for source in (r"'\q'", r"'\xZZ'", r"'\uD800'"):
        rejected(driver, source, "bytes", located=1)


def test_concatenation_repetition_equality(driver):
    for expression, expected in [('"ab" + "cd"', "abcd"), ('"xy" * 3', "xyxyxy"), ('"xy" * 0', ""), ('"xy" * 1', "xy")]:
        value(driver, expression, expected, "string")
    value(driver, "'a' + 'b'", base64.b64encode(b"ab").decode(), "bytes")
    value(driver, "'ab' * 2", base64.b64encode(b"abab").decode(), "bytes")
    value(driver, '"a" * 1000000', "a" * 1000000, "string")
    value(driver, "'a' * 1000000", base64.b64encode(b"a" * 1000000).decode(), "bytes")
    rejected(driver, '"a" * 1000001', "string")
    rejected(driver, "'a' * 1000001", "bytes")
    rejected(driver, '"a" * -1', "string")
    rejected(driver, "'ab' * -1", "bytes")
    rejected(driver, '"a" * 1.5', "string")
    for expression, expected in [('1 == 1.0', True), ('1 == 1.5', False), ('1 == "1"', False),
                                 ('null == null', True), ('null == 1', False), ('null != 1', True),
                                 ('"a" == "a"', True), ('"a" == "b"', False), ("'a' == 'a'", True), ("'a' == \"a\"", False),
                                 ('1 != 2', True), ('1 != 1.0', False), ('[1] != [1]', False),
                                 ('[1, [2]] == [1.0, [2]]', True), ('[1, [2]] == [1, [3]]', False),
                                 ('[1, 2] == [1]', False), ('[1] == [1, 2]', False), ('[1, 2] == [1, 3]', False),
                                 ('[1, 2] == [2, 1]', False), ('[] == []', True),
                                 ('{a: 1, b: 2} == {b: 2, a: 1}', True), ('{a: 1} == {a: 2}', False),
                                 ('{a: 1} == {b: 1}', False), ('{a: 1} == {a: 1, b: 2}', False), ('{a: 1, b: 2} == {a: 1}', False),
                                 ('{a: {b: 1}} == {a: {b: 1.0}}', True), ('{a: {b: 1}} == {a: {b: 2}}', False),
                                 ('{a: 1, _h: 2} == {a: 1}', True), ('{a: 1, #d: 2} == {a: 1}', True),
                                 ('close({a: 1}) == {a: 1}', True), ('{a: 1} == close({a: 2})', False)]:
        value(driver, expression, expected, "bool")


def test_precedence_and_grouping(driver):
    for expression, expected in [("2 + 3 * 4", 14), ("(2 + 3) * 4", 20), ("20 - 6 - 3", 11),
                                 ("24 / 4 / 2", 3), ("-2 * 3 + 8", 2),
                                 ("1 + 2 * 3 == 7 && false || true", True),
                                 ("false && (true || true)", False), ("false && true || true", True),
                                 # Conjunction binds tighter than disjunction, in either written order.
                                 ("true || false && false", True), ("(true || false) && false", False),
                                 ("!false && false", False), ("!(false && false)", True),
                                 ("10 - 2 * 3", 4), ("2 * 3 - 10 / 5", 4), ("24 / (4 / 2)", 12), ("5 - (2 - 1)", 4),
                                 ("-(2 + 3)", -5), ("- 2 + 3", 1), ('"a" + "b" =~ "^ab$"', True),
                                 ("1 < 2 && 2 < 3", True), ("1 + 2 == 3 || false", True),
                                 # Boolean operators bind tighter than unification, and it tighter than alternatives.
                                 ("(true || false) & true", True), ("true & false || true", True),
                                 ("1 | 2 & 3", 1), ("3 & 3 | 4 & 5", 3)]:
        value(driver, expression, expected)
    rejected(driver, "true || false & false")


def test_expression_selection(tmp_path):
    cli = build_cli(tmp_path / "velnora")
    source = tmp_path / "input.velnora"
    source.write_text('a: 5\nb: {c: 9}\n', encoding="utf-8")
    for expressions, expected in [(["a + 2"], [7]), (["a", "b.c"], [5, 9]), (["b.c", "a", "a * 3"], [9, 5, 15])]:
        args = [str(cli), "export", "--out", "json", str(source)]
        for expression in expressions:
            args.extend(["-e", expression])
        result = run_process(args)
        assert result.returncode == 0, result.stderr
        decoder = json.JSONDecoder()
        text = result.stdout.decode()
        values = []
        while text.strip():
            parsed, end = decoder.raw_decode(text.lstrip())
            values.append(parsed)
            text = text.lstrip()[end:]
        assert values == expected
    for expression in ("missing", "a.x", "b.c.d"):
        result = run_process([cli, "export", str(source), "-e", expression])
        assert result.returncode > 0
        assert result.stderr
