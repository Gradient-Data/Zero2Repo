# feature: F02
"""Acceptance observations through the public one-shot analysis interface.

Expected trees describe source syntax and child roles, not parser algorithms.
Each planned entry remains one collected function. Similar syntactic members
are checked in loops so enumerated coverage does not inflate scoring cases.
"""
from F01_helpers import f01_assert_tokens
from F02_helpers import (
    f02_probe, f02_child, f02_children, f02_expr_tree, f02_significant_tokens,
    f02_node as N, f02_assert_tree,
)


def test_analysis_owns_source_filename_tokens_and_empty_tree(f02_probe):
    """F02.T01 / FP-02.01."""
    source = "let kept: Int = 27\nvar changed = 6"
    result = f02_probe(source, mode="owned")
    assert result["source"] == source
    assert result["filename"] == "sources/owned-input.swift"
    assert result["length"] == len(source)
    f01_assert_tokens(f02_significant_tokens(result["tokens"], source), source, [
        ("KEYWORD", "let"), ("IDENTIFIER", "kept"), ("PUNCT", ":"),
        ("IDENTIFIER", "Int"), ("OPERATOR", "="), ("INTEGER_LIT", "27"),
        ("KEYWORD", "var"), ("IDENTIFIER", "changed"), ("OPERATOR", "="),
        ("INTEGER_LIT", "6"),
    ])
    f02_assert_tree(result["root"], N("SOURCE_FILE",
        N("LET_DECL", N("TYPE_IDENT", token="Int"), N("INTEGER_LITERAL", value=27), name="kept"),
        N("VAR_DECL", N("INTEGER_LITERAL", value=6), name="changed")))
    empty = f02_probe("", mode="owned")
    assert (empty["source"], empty["length"], empty["filename"]) == ("", 0, "sources/owned-input.swift")
    f02_assert_tree(empty["root"], N("SOURCE_FILE"))
    f01_assert_tokens(empty["tokens"], "", [])


def test_terminated_and_counted_sources_preserve_exact_bytes(f02_probe):
    """F02.T02 / FP-02.02; no syntax promise is imposed after embedded NUL."""
    prefix = "let counted = 31"
    expected = N("SOURCE_FILE", N("LET_DECL", N("INTEGER_LITERAL", value=31), name="counted"))
    tokens = [("KEYWORD", "let"), ("IDENTIFIER", "counted"), ("OPERATOR", "="), ("INTEGER_LIT", "31")]
    # Exact-size storage has no terminator; a longer allocation separately proves
    # that the supplied length, rather than the available suffix, is honored.
    for source, length in [(prefix, None), (prefix + "\nlet beyond = 92", len(prefix))]:
        counted = f02_probe(source, mode="bytes", length=length)
        assert (counted["source"], counted["length"]) == (prefix, len(prefix))
        f02_assert_tree(counted["root"], expected)
        f01_assert_tokens(f02_significant_tokens(counted["tokens"], prefix), prefix, tokens)
    embedded = prefix.encode() + b"\0\nlet beyond = 92"
    terminated = f02_probe(embedded)
    assert (terminated["source"], terminated["length"]) == (prefix, len(prefix))
    f02_assert_tree(terminated["root"], expected)
    f01_assert_tokens(f02_significant_tokens(terminated["tokens"], prefix), prefix, tokens)
    counted = f02_probe(embedded, mode="bytes")
    assert counted["source"].encode("latin1") == embedded
    assert counted["length"] == len(embedded)


def test_missing_source_and_excessive_explicit_length_are_refused(f02_probe):
    """F02.T03 / FP-02.01; NULL is the public refusal carrier."""
    for mode in ("text", "bytes"):
        baseline = f02_probe("let alive = 19", mode=mode)
        f02_assert_tree(baseline["root"], N("SOURCE_FILE",
            N("LET_DECL", N("INTEGER_LITERAL", value=19), name="alive")))
    # The documented pre-read length guard needs no multi-gigabyte allocation.
    assert f02_probe("", mode="refusal") == {
        "missing_text": 1, "missing_bytes": 1, "oversize": 1,
    }


def test_declarations_nested_signatures_attributes_and_modifiers(f02_probe):
    """F02.T04 / FP-02.03."""
    source = '''import Foundation
public final class Holder {
  var stored: Int = 8
  init(seed: Int) { stored = seed }
  deinit { cleanup() }
  subscript(index: Int) -> Int { return index }
}
struct Parcel<T> where T: Equatable { let item: T }
enum Direction { case north, south }
protocol Printable { func render(value: Int) -> String }
actor Worker { func start() {} }
extension Holder { func extra() {} }
typealias Count = Int
@available(*, deprecated)
public func choose<T: Equatable>(_ first: T, other second: T) -> T where T: Hashable { return first }
struct Settings { public static var count: Int = 14 }
'''
    root = f02_probe(source)["root"]
    f02_assert_tree(f02_child(root, "AST_IMPORT_DECL"), N("IMPORT_DECL", token="Foundation"))
    holder = f02_child(root, "AST_CLASS_DECL", "Holder")
    assert holder["public"] == 1 and holder["final"] == 1
    body = f02_child(holder, "AST_BLOCK")
    f02_assert_tree(f02_child(body, "AST_VAR_DECL", "stored"),
        N("VAR_DECL", N("TYPE_IDENT", token="Int"), N("INTEGER_LITERAL", value=8), name="stored"))
    f02_assert_tree(f02_child(body, "AST_INIT_DECL"), N("INIT_DECL",
        N("PARAM", N("TYPE_IDENT", token="Int"), name="seed", label="seed"),
        N("BLOCK", N("EXPR_STMT", N("ASSIGN_EXPR", N("IDENT_EXPR", token="stored"),
            N("IDENT_EXPR", token="seed"), op="=")))))
    f02_assert_tree(f02_child(body, "AST_DEINIT_DECL"), N("DEINIT_DECL",
        N("BLOCK", N("EXPR_STMT", N("CALL_EXPR", N("IDENT_EXPR", token="cleanup"))))))
    # The baseline exposes the subscript signature; its declaration parser
    # deliberately skips the accessor body. No unpromised body is inferred.
    subscript = f02_child(body, "AST_SUBSCRIPT_DECL")
    f02_assert_tree(f02_child(subscript, "AST_PARAM"),
        N("PARAM", N("TYPE_IDENT", token="Int"), name="index", label="index"))
    f02_assert_tree(f02_child(subscript, "AST_TYPE_IDENT"), N("TYPE_IDENT", token="Int"))
    parcel = f02_child(root, "AST_STRUCT_DECL", "Parcel")
    f02_assert_tree(f02_child(parcel, "AST_GENERIC_PARAM"), N("GENERIC_PARAM", token="T"))
    f02_assert_tree(f02_child(parcel, "AST_WHERE_CLAUSE"), N("WHERE_CLAUSE",
        N("BINARY_EXPR", N("TYPE_IDENT", token="T"), N("TYPE_IDENT", token="Equatable"), token=":")))
    f02_assert_tree(f02_child(parcel, "AST_BLOCK"), N("BLOCK",
        N("LET_DECL", N("TYPE_IDENT", token="T"), name="item")))
    direction = f02_child(root, "AST_ENUM_DECL", "Direction")
    f02_assert_tree(f02_child(direction, "AST_BLOCK"), N("BLOCK", N("ENUM_CASE_DECL",
        N("ENUM_ELEMENT_DECL", name="north"), N("ENUM_ELEMENT_DECL", name="south"))))
    printable = f02_child(root, "AST_PROTOCOL_DECL", "Printable")
    f02_assert_tree(printable, N("PROTOCOL_DECL", N("PROTOCOL_REQ",
        N("PARAM", N("TYPE_IDENT", token="Int"), name="value", label="value"),
        N("TYPE_IDENT", token="String"), token="render"), name="Printable"))
    for kind, name, method in [("AST_ACTOR_DECL", "Worker", "start"),
                               ("AST_EXTENSION_DECL", "Holder", "extra")]:
        declaration = f02_child(root, kind, name)
        f02_assert_tree(f02_child(declaration, "AST_BLOCK"),
            N("BLOCK", N("FUNC_DECL", N("BLOCK"), name=method)))
    f02_assert_tree(f02_child(root, "AST_TYPEALIAS_DECL", "Count"),
        N("TYPEALIAS_DECL", N("TYPE_IDENT", token="Int"), name="Count"))
    function = f02_child(root, "AST_FUNC_DECL", "choose")
    assert function["public"] == 1
    f02_assert_tree(f02_child(function, "AST_GENERIC_PARAM"), N("GENERIC_PARAM",
        N("CONFORMANCE", N("TYPE_IDENT", token="Equatable")), token="T"))
    first, second = f02_children(function, "AST_PARAM")
    f02_assert_tree(first, N("PARAM", N("TYPE_IDENT", token="T"), name="first"))
    assert "label" not in first  # Public zero argument-label sentinel.
    f02_assert_tree(second, N("PARAM", N("TYPE_IDENT", token="T"), name="second", label="other"))
    f02_assert_tree(f02_child(function, "AST_TYPE_IDENT"), N("TYPE_IDENT", token="T"))
    f02_assert_tree(f02_child(function, "AST_WHERE_CLAUSE"), N("WHERE_CLAUSE",
        N("BINARY_EXPR", N("TYPE_IDENT", token="T"), N("TYPE_IDENT", token="Hashable"), token=":")))
    # The Contract gives an attribute node no child roles: only its kind and spelling are read.
    assert f02_child(function, "AST_ATTRIBUTE")["token"] == "available"
    f02_assert_tree(f02_child(function, "AST_BLOCK"),
        N("BLOCK", N("RETURN_STMT", N("IDENT_EXPR", token="first"))))
    settings = f02_child(root, "AST_STRUCT_DECL", "Settings")
    count = f02_child(f02_child(settings, "AST_BLOCK"), "AST_VAR_DECL", "count")
    assert count["public"] == 1 and count["static"] == 1
    assert holder["static"] == 0 and settings["final"] == 0
    for modifier, source, kind, name in [
        ('open', 'open class Access {}', 'AST_CLASS_DECL', 'Access'),
        ('override', 'override func action() {}', 'AST_FUNC_DECL', 'action'),
        ('lazy', 'lazy var stored = 1', 'AST_VAR_DECL', 'stored'),
        ('mutating', 'mutating func action() {}', 'AST_FUNC_DECL', 'action'),
        *[(m, f'{m} struct Access {{}}', 'AST_STRUCT_DECL', 'Access')
          for m in ('private', 'fileprivate', 'internal', 'package')],
    ]:
        node = f02_child(f02_probe(source)['root'], kind, name)
        assert node[modifier] == 1, node
        plain = f02_child(f02_probe(source[len(modifier) + 1:])['root'], kind, name)
        assert plain[modifier] == 0, plain
    source = ('@first @second func combine<T, U>(_ left: T, _ right: U) -> T '
              'where T: Equatable, U: Hashable { return left }')
    node = f02_child(f02_probe(source)['root'], 'AST_FUNC_DECL', 'combine')
    assert [n['token'] for n in f02_children(node, 'AST_GENERIC_PARAM')] == ['T', 'U']
    assert [n['token'] for n in f02_children(node, 'AST_ATTRIBUTE')] == ['first', 'second']
    f02_assert_tree(f02_child(node, 'AST_WHERE_CLAUSE'), N('WHERE_CLAUSE',
        N('BINARY_EXPR', N('TYPE_IDENT', token='T'), N('TYPE_IDENT', token='Equatable'), token=':'),
        N('BINARY_EXPR', N('TYPE_IDENT', token='U'), N('TYPE_IDENT', token='Hashable'), token=':')))



def test_stored_computed_and_observed_property_bodies(f02_probe):
    """F02.T05 / FP-02.03."""
    source = '''struct Meter {
var stored: Int = 4
let fixed: Int = 9
var short: Int { return 13 }
var computed: Int { get { return 21 } set { stored = newValue } }
var observed: Int = 3 { willSet(incoming) { sink(incoming) } didSet(previous) { sink(previous) } }
}'''
    body = f02_child(f02_child(f02_probe(source)["root"], "AST_STRUCT_DECL", "Meter"), "AST_BLOCK")
    props = {n["name"]: n for n in body["children"]}
    for name, kind, value in [("stored", "VAR_DECL", 4), ("fixed", "LET_DECL", 9)]:
        p = props[name]
        f02_assert_tree(p, N(kind, N("TYPE_IDENT", token="Int"), N("INTEGER_LITERAL", value=value), name=name))
        assert [p[k] for k in ("computed", "getter", "setter", "will_set", "did_set")] == [0, 0, 0, 0, 0]
    for name, value, setter in [("short", 13, 0), ("computed", 21, 1)]:
        p = props[name]
        assert [p[k] for k in ("computed", "getter", "setter", "will_set", "did_set")] == [1, 1, setter, 0, 0]
        f02_assert_tree(p["getter_body"], N("BLOCK", N("RETURN_STMT", N("INTEGER_LITERAL", value=value))))
    f02_assert_tree(props["computed"]["setter_body"], N("BLOCK", N("EXPR_STMT",
        N("ASSIGN_EXPR", N("IDENT_EXPR", token="stored"), N("IDENT_EXPR", token="newValue"), op="="))))
    p = props["observed"]
    assert [p[k] for k in ("computed", "getter", "setter", "will_set", "did_set")] == [0, 0, 0, 1, 1]
    f02_assert_tree(f02_child(p, "AST_INTEGER_LITERAL"), N("INTEGER_LITERAL", value=3))
    for field, parameter in [("will_set_body", "incoming"), ("did_set_body", "previous")]:
        f02_assert_tree(p[field], N("BLOCK", N("EXPR_STMT",
            N("CALL_EXPR", N("IDENT_EXPR", token="sink"), N("IDENT_EXPR", token=parameter)))))


def test_expression_families_preserve_payload_and_operand_roles(f02_probe):
    """F02.T06 / FP-02.04."""
    cases = [
        ("37", N("INTEGER_LITERAL", value=37)),
        ("2.75", N("FLOAT_LITERAL", value=2.75)),
        ('"hello"', N("STRING_LITERAL", token='"hello"')),
        ("true", N("BOOL_LITERAL", value=1)), ("false", N("BOOL_LITERAL", value=0)),
        ("nil", N("NIL_LITERAL")), ("subject", N("IDENT_EXPR", token="subject")),
        ("(11, subject)", N("TUPLE_EXPR", N("INTEGER_LITERAL", value=11), N("IDENT_EXPR", token="subject"))),
        ("[12, 23]", N("ARRAY_LITERAL", N("INTEGER_LITERAL", value=12), N("INTEGER_LITERAL", value=23))),
        ('["west": 31, "east": 42]', N("DICT_LITERAL", N("STRING_LITERAL", token='"west"'),
            N("INTEGER_LITERAL", value=31), N("STRING_LITERAL", token='"east"'), N("INTEGER_LITERAL", value=42))),
        ("-subject", N("UNARY_EXPR", N("IDENT_EXPR", token="subject"), op="-")),
        ("ready ? left : right", N("TERNARY_EXPR", N("IDENT_EXPR", token="ready"),
            N("IDENT_EXPR", token="left"), N("IDENT_EXPR", token="right"))),
        ("subject as Int", N("CAST_EXPR", N("IDENT_EXPR", token="subject"), N("TYPE_IDENT", token="Int"), op="as")),
        ("service.compute(value: 7, 8)", N("CALL_EXPR",
            N("MEMBER_EXPR", N("IDENT_EXPR", token="service"), name="compute"),
            N("INTEGER_LITERAL", value=7, label="value"), N("INTEGER_LITERAL", value=8))),
        ("entries[3, 4]", N("SUBSCRIPT_EXPR", N("IDENT_EXPR", token="entries"), N("INTEGER_LITERAL", value=3),
            N("INTEGER_LITERAL", value=4))),
        ("person?.name", N("MEMBER_EXPR", N("OPTIONAL_CHAIN", N("IDENT_EXPR", token="person")), name="name")),
        ("maybe!", N("FORCE_UNWRAP", N("IDENT_EXPR", token="maybe"))),
        ("{ [weak owner, saved = original] (n: Int) -> Int in return n + 1 }", N("CLOSURE_EXPR",
            N("CLOSURE_CAPTURE", token="owner", weak_capture=1),
            N("CLOSURE_CAPTURE", N("IDENT_EXPR", token="original"), token="saved", weak_capture=0),
            N("PARAM", N("TYPE_IDENT", token="Int"), name="n"), N("TYPE_IDENT", token="Int"),
            N("RETURN_STMT", N("BINARY_EXPR", N("IDENT_EXPR", token="n"), N("INTEGER_LITERAL", value=1), op="+")))),
        ("transform(5) { n, m in return n * m }", N("CALL_EXPR", N("IDENT_EXPR", token="transform"),
            N("INTEGER_LITERAL", value=5), N("CLOSURE_EXPR", N("PARAM", name="n"), N("PARAM", name="m"),
                N("RETURN_STMT", N("BINARY_EXPR", N("IDENT_EXPR", token="n"), N("IDENT_EXPR", token="m"), op="*"))))),
        (r"\Person.name", N("KEY_PATH_EXPR", N("TYPE_IDENT", token="Person"), name="name")),
        ("try fetch()", N("TRY_EXPR", N("CALL_EXPR", N("IDENT_EXPR", token="fetch")))),
        ("await load()", N("AWAIT_EXPR", N("CALL_EXPR", N("IDENT_EXPR", token="load")))),
    ]
    for expression, expected in cases:
        root = f02_probe("let result = " + expression)["root"]
        f02_assert_tree(root, N("SOURCE_FILE", N("LET_DECL", expected, name="result")))
    root = f02_probe("subject = replacement")["root"]
    f02_assert_tree(root, N("SOURCE_FILE", N("EXPR_STMT", N("ASSIGN_EXPR",
        N("IDENT_EXPR", token="subject"), N("IDENT_EXPR", token="replacement"), op="="))))
    for op in ('!', '~', '+'):
        root = f02_probe('let result = ' + op + 'subject')['root']
        f02_assert_tree(root, N('SOURCE_FILE', N('LET_DECL',
            N('UNARY_EXPR', N('IDENT_EXPR', token='subject'), op=op), name='result')))
    for op in ('+=', '-=', '*=', '/=', '%='):
        root = f02_probe('subject ' + op + ' replacement')['root']
        f02_assert_tree(root, N('SOURCE_FILE', N('EXPR_STMT', N('ASSIGN_EXPR',
            N('IDENT_EXPR', token='subject'), N('IDENT_EXPR', token='replacement'), op=op))))



def test_operator_precedence_associativity_and_parentheses(f02_probe):
    """F02.T07 / FP-02.04; independently supplied grouping expectations."""
    B = lambda op, left, right: ("AST_BINARY_EXPR", op, left, right)
    A = lambda left, right: ("AST_ASSIGN_EXPR", "=", left, right)
    P = lambda inner: ("AST_PAREN_EXPR", inner)
    cases = [
        ("2 + 3 * 5", B("+", 2, B("*", 3, 5))),
        ("20 - 12 / 3", B("-", 20, B("/", 12, 3))),
        ("11 + 17 % 5", B("+", 11, B("%", 17, 5))),
        ("20 - 8 + 3", B("+", B("-", 20, 8), 3)),
        ("48 / 6 * 2 % 5", B("%", B("*", B("/", 48, 6), 2), 5)),
        ("flag = a || b && c < d + e * f",
         A("flag", B("||", "a", B("&&", "b", B("<", "c", B("+", "d", B("*", "e", "f"))))))),
        ("a < b && c", B("&&", B("<", "a", "b"), "c")),
        ("a && b || c", B("||", B("&&", "a", "b"), "c")),
        ("a = b = c", A("a", A("b", "c"))),
        ("(2 + 3) * 5", B("*", P(B("+", 2, 3)), 5)),
        ("20 - (8 - 3)", B("-", 20, P(B("-", 8, 3)))),
        ("(a ?? b) + c", B("+", P(B("??", "a", "b")), "c")),
    ]
    for expression, expected in cases:
        root = f02_probe(expression)["root"]
        statement = f02_child(root, "AST_EXPR_STMT")
        assert len(statement["children"]) == 1
        assert f02_expr_tree(statement["children"][0]) == expected


def test_statement_conditions_bodies_and_branch_relationships(f02_probe):
    """F02.T08 / FP-02.05."""
    source = '''func exercise() {
if ready { return 11 } else { return 22 }
guard valid else { throw problem }
for element in items { visit(element); continue }
while active { break }
repeat { tick() } while pending
switch choice { case 1: fallthrough
case 2: return 33
default: return 44 }
do { try work() } catch { recover(error) }
defer { cleanup() }
}'''
    block = f02_child(f02_child(f02_probe(source)["root"], "AST_FUNC_DECL", "exercise"), "AST_BLOCK")
    f02_assert_tree(block, N("BLOCK",
        N("IF_STMT", N("IDENT_EXPR", token="ready"),
            N("BLOCK", N("RETURN_STMT", N("INTEGER_LITERAL", value=11))),
            N("BLOCK", N("RETURN_STMT", N("INTEGER_LITERAL", value=22)))),
        N("GUARD_STMT", N("IDENT_EXPR", token="valid"), N("BLOCK", N("THROW_STMT", N("IDENT_EXPR", token="problem")))),
        N("FOR_STMT", N("PARAM", name="element"), N("IDENT_EXPR", token="items"),
            N("BLOCK", N("EXPR_STMT", N("CALL_EXPR", N("IDENT_EXPR", token="visit"), N("IDENT_EXPR", token="element"))), N("CONTINUE_STMT"))),
        N("WHILE_STMT", N("IDENT_EXPR", token="active"), N("BLOCK", N("BREAK_STMT"))),
        N("REPEAT_STMT", N("BLOCK", N("EXPR_STMT", N("CALL_EXPR", N("IDENT_EXPR", token="tick")))), N("IDENT_EXPR", token="pending")),
        N("SWITCH_STMT", N("IDENT_EXPR", token="choice"),
            N("CASE_CLAUSE", N("INTEGER_LITERAL", value=1), N("FALLTHROUGH_STMT"), default=0),
            N("CASE_CLAUSE", N("INTEGER_LITERAL", value=2), N("RETURN_STMT", N("INTEGER_LITERAL", value=33)), default=0),
            N("CASE_CLAUSE", N("RETURN_STMT", N("INTEGER_LITERAL", value=44)), default=1)),
        N("DO_STMT", N("BLOCK", N("EXPR_STMT", N("TRY_EXPR", N("CALL_EXPR", N("IDENT_EXPR", token="work"))))),
            N("CATCH_CLAUSE", N("BLOCK", N("EXPR_STMT", N("CALL_EXPR", N("IDENT_EXPR", token="recover"), N("IDENT_EXPR", token="error")))))),
        N("DEFER_STMT", N("BLOCK", N("EXPR_STMT", N("CALL_EXPR", N("IDENT_EXPR", token="cleanup")))))))
    source = """func varied() {
if ready, valid { return 1 } else if alternate { return 2 } else { return 3 }
guard ready, valid else { return }
while ready, valid { break }
if let value = optional { use(value) }
for element in items where element > 0 { visit(element) }
switch choice { case 1, 2 where selected: return 4
default: break }
do { work() } catch let issue where severe { recover(issue) }
}"""
    block = f02_child(f02_child(f02_probe(source)['root'], 'AST_FUNC_DECL', 'varied'), 'AST_BLOCK')
    conditional, guard, loop, binding, sequence, switch, caught = block['children']
    f02_assert_tree(conditional, N('IF_STMT', N('IDENT_EXPR', token='ready'),
        N('IDENT_EXPR', token='valid'), N('BLOCK', N('RETURN_STMT', N('INTEGER_LITERAL', value=1))),
        N('IF_STMT', N('IDENT_EXPR', token='alternate'),
          N('BLOCK', N('RETURN_STMT', N('INTEGER_LITERAL', value=2))),
          N('BLOCK', N('RETURN_STMT', N('INTEGER_LITERAL', value=3))))))
    f02_assert_tree(guard, N('GUARD_STMT', N('IDENT_EXPR', token='ready'),
        N('IDENT_EXPR', token='valid'), N('BLOCK', N('RETURN_STMT'))))
    f02_assert_tree(loop, N('WHILE_STMT', N('IDENT_EXPR', token='ready'),
        N('IDENT_EXPR', token='valid'), N('BLOCK', N('BREAK_STMT'))))
    f02_assert_tree(f02_child(binding, 'AST_OPTIONAL_BINDING'), N('OPTIONAL_BINDING',
        N('IDENT_EXPR', token='optional'), name='value'))
    f02_assert_tree(sequence, N('FOR_STMT', N('PARAM', name='element'),
        N('IDENT_EXPR', token='items'), N('BINARY_EXPR', N('IDENT_EXPR', token='element'),
            N('INTEGER_LITERAL', value=0), op='>'),
        N('BLOCK', N('EXPR_STMT', N('CALL_EXPR', N('IDENT_EXPR', token='visit'),
                                   N('IDENT_EXPR', token='element'))))))
    clause = f02_children(switch, 'AST_CASE_CLAUSE')[0]
    f02_assert_tree(clause, N('CASE_CLAUSE', N('INTEGER_LITERAL', value=1),
        N('INTEGER_LITERAL', value=2),
        N('RETURN_STMT', N('INTEGER_LITERAL', value=4)), default=0))
    assert clause['has_guard'] == 1
    f02_assert_tree(clause['where_expr'], N('IDENT_EXPR', token='selected'))
    f02_assert_tree(f02_child(caught, 'AST_CATCH_CLAUSE'), N('CATCH_CLAUSE',
        N('PATTERN_VALUE_BINDING', name='issue'), N('IDENT_EXPR', token='severe'),
        N('BLOCK', N('EXPR_STMT', N('CALL_EXPR',
          N('IDENT_EXPR', token='recover'), N('IDENT_EXPR', token='issue'))))))



def test_pattern_kinds_nested_bindings_and_optional_distinction(f02_probe):
    """F02.T09 / FP-02.05."""
    source = '''switch value {
case .pair(let payload, _): use(payload)
case (let head, _): use(head)
case is String: mark()
case let casted as Int: use(casted)
case let (optional?, plain, (nested, _)): use(optional)
default: break
}'''
    switch = f02_child(f02_probe(source)["root"], "AST_SWITCH_STMT")
    f02_assert_tree(switch["children"][0], N("IDENT_EXPR", token="value"))
    clauses = f02_children(switch, "AST_CASE_CLAUSE")
    assert len(clauses) == 6
    patterns = [
        N("PATTERN_ENUM", N("PATTERN_VALUE_BINDING", name="payload"), N("PATTERN_WILDCARD"), name="pair"),
        N("PATTERN_TUPLE", N("PATTERN_VALUE_BINDING", name="head"), N("PATTERN_WILDCARD")),
        N("PATTERN_TYPE", N("TYPE_IDENT", token="String")),
        N("PATTERN_TUPLE", N("PATTERN_VALUE_BINDING", name="casted"), N("PATTERN_TYPE", N("TYPE_IDENT", token="Int"))),
        N("PATTERN_TUPLE", N("PATTERN_VALUE_BINDING", name="optional", optional_binding=1),
            N("PATTERN_VALUE_BINDING", name="plain", optional_binding=0),
            N("PATTERN_TUPLE", N("PATTERN_VALUE_BINDING", name="nested", optional_binding=0), N("PATTERN_WILDCARD"))),
    ]
    for clause, pattern in zip(clauses, patterns):
        assert clause["default"] == 0
        f02_assert_tree(clause["children"][0], pattern)
    f02_assert_tree(clauses[-1], N("CASE_CLAUSE", N("BREAK_STMT"), default=1))


def test_custom_operator_grouping_relative_to_addition(f02_probe):
    """F02.T10 / FP-02.06; arms differ only in the precedence relationship."""
    for relation, expected in [
        ("higherThan", ("AST_BINARY_EXPR", "+", 7, ("AST_BINARY_EXPR", "<+>", 11, 13))),
        ("lowerThan", ("AST_BINARY_EXPR", "<+>", ("AST_BINARY_EXPR", "+", 7, 11), 13)),
    ]:
        source = ("precedencegroup CustomGroup { " + relation + ": AdditionPrecedence }\n"
                  "infix operator <+> : CustomGroup\nlet answer = 7 + 11 <+> 13")
        declaration = f02_child(f02_probe(source)["root"], "AST_LET_DECL", "answer")
        assert len(declaration["children"]) == 1
        assert f02_expr_tree(declaration["children"][0]) == expected
    source = ('precedencegroup Above { higherThan: AdditionPrecedence }\n'
              'precedencegroup Below { lowerThan: AdditionPrecedence }\n'
              'infix operator <+> : Above\ninfix operator <-> : Below\n'
              'let high = 7 + 11 <+> 13\nlet low = 7 + 11 <-> 13')
    root = f02_probe(source)['root']
    for name, expected in [
        ('high', ('AST_BINARY_EXPR', '+', 7, ('AST_BINARY_EXPR', '<+>', 11, 13))),
        ('low', ('AST_BINARY_EXPR', '<->', ('AST_BINARY_EXPR', '+', 7, 11), 13)),
    ]:
        assert f02_expr_tree(f02_child(root, 'AST_LET_DECL', name)['children'][0]) == expected



def test_bare_expressions_tokens_and_owner_lifetime(f02_probe):
    """F02.T11 / FP-02.07; every tree is read after all requests complete."""
    expressions = ("7 + 8 * 9", "account.name", "(41, 52)", "2 * 3 + 4")
    expected = [
        N("BINARY_EXPR", N("INTEGER_LITERAL", value=7), N("BINARY_EXPR",
            N("INTEGER_LITERAL", value=8), N("INTEGER_LITERAL", value=9), op="*"), op="+"),
        N("MEMBER_EXPR", N("IDENT_EXPR", token="account"), name="name"),
        N("TUPLE_EXPR", N("INTEGER_LITERAL", value=41), N("INTEGER_LITERAL", value=52)),
        N("BINARY_EXPR", N("BINARY_EXPR", N("INTEGER_LITERAL", value=2), N("INTEGER_LITERAL", value=3), op="*"),
            N("INTEGER_LITERAL", value=4), op="+"),
    ]
    token_lists = [
        [("INTEGER_LIT", "7"), ("OPERATOR", "+"), ("INTEGER_LIT", "8"), ("OPERATOR", "*"), ("INTEGER_LIT", "9")],
        [("IDENTIFIER", "account"), ({"OPERATOR", "PUNCT"}, "."), ("IDENTIFIER", "name")],
        [("PUNCT", "("), ("INTEGER_LIT", "41"), ("PUNCT", ","), ("INTEGER_LIT", "52"), ("PUNCT", ")")],
        [("INTEGER_LIT", "2"), ("OPERATOR", "*"), ("INTEGER_LIT", "3"), ("OPERATOR", "+"), ("INTEGER_LIT", "4")],
    ]
    result = f02_probe("let anchor = 4", mode="expressions", expressions=expressions)
    assert len(result["expressions"]) == len(expressions)
    for actual, expression, tree, tokens in zip(result["expressions"], expressions, expected, token_lists):
        f02_assert_tree(actual["root"], tree)
        f01_assert_tokens([t for t in actual["tokens"] if t["type"] not in
                           ("TOK_WHITESPACE", "TOK_NEWLINE", "TOK_COMMENT")], expression, tokens)
    assert result["without_tokens"] == 43
    assert result["missing_owner"] == 1
    assert result["missing_expression"] == 1
