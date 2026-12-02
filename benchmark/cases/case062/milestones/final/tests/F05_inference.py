# feature: F05
"""Acceptance observations through public single-source analysis entries."""
from F02_helpers import f02_child, f02_children
from F05_helpers import (
    f05_probe, f05_clean, f05_decl, f05_initializer, f05_type_meaning,
)


def test_forward_references_and_scoped_names(f05_probe):
    # Ordinary declarations in this input do not shadow enclosing names.
    # Optional-binding shadowing is covered separately below.
    source = '''let first: Later
let second: Another
let classValue: FutureClass
let enumValue: FutureEnum
let actorValue: FutureActor
let fromCall = later()
let otherCall = another()
struct Later {}
struct Another {}
class FutureClass {}
enum FutureEnum {}
actor FutureActor {}
func later() -> String { return "ready" }
func another() -> Bool { return false }
func one(value: String) {
 let parameterRead = value
 let local = 12
 if true {
  let nestedLocal = false
  let innerRead = nestedLocal
  let outerRead = local
 }
 let afterRead = local
}
func two(value: Double) { let secondParameterRead = value }
func arms(code: Int) {
 switch code {
 case 0:
  let cell = 7
  let integerRead = cell
 default:
  let cell = "text"
  let stringRead = cell
 }
}
'''
    root = f05_clean(f05_probe(source))
    for variable, typename in [('first', 'Later'), ('second', 'Another'), ('classValue', 'FutureClass'),
                               ('enumValue', 'FutureEnum'), ('actorValue', 'FutureActor')]:
        declaration = f05_decl(root, variable)
        assert declaration['type'] == ['NAMED', typename]
        assert f02_child(declaration, 'type_ident')['type'] == ['NAMED', typename]
    for variable, function, expected in [
        ('fromCall', 'later', ['STRING']), ('otherCall', 'another', ['BOOL']),
    ]:
        call = f05_initializer(root, variable, expected)
        assert call['kind'] == 'call_expr'
        if call['callee'] is not None:
            assert call['callee'] == {'kind': 'func_decl', 'token': function}
    for name, expected in [
        ('parameterRead', ['STRING']), ('secondParameterRead', ['DOUBLE']),
        ('innerRead', ['BOOL']), ('outerRead', ['INT']), ('afterRead', ['INT']),
        ('integerRead', ['INT']), ('stringRead', ['STRING']),
    ]:
        reference = f05_initializer(root, name, expected)
        assert reference['kind'] == 'unresolved_decl_ref_expr'


def test_literals_and_contextual_collection_types(f05_probe):
    source = '''let integer = 23
let text = "hello"
let truth = true
let decimal = 2.75
let single: Float = 1.5
let double: Double = 4.25
let inferredArray = [1.25, 2.5]
let singleArray: [Float] = [1.25, 2.5]
let doubleArray: [Double] = [1.25, 2.5]
let inferredDict = ["one": 1.25, "two": 2.5]
let singleDict: [String: Float] = ["one": 1.25, "two": 2.5]
let doubleDict: [String: Double] = ["one": 1.25, "two": 2.5]
let integers = [2, 4]
let flags = ["on": true, "off": false]
let numericKeys = [3: "three", 8: "eight"]
let referenceArray = [single, single]
let referenceDict = [text: single]
let callArray = [makeFlag(), makeFlag()]
let nestedArray = [[1, 2], [3, 4]]
func makeFlag() -> Bool { return true }
'''
    root = f05_clean(f05_probe(source))
    for name, kind, scalar in [
        ('integer', 'integer_literal_expr', 'INT'),
        ('text', 'string_literal_expr', 'STRING'),
        ('truth', 'boolean_literal_expr', 'BOOL'),
        ('decimal', 'float_literal_expr', 'DOUBLE'),
        ('single', 'float_literal_expr', 'FLOAT'),
        ('double', 'float_literal_expr', 'DOUBLE'),
    ]:
        literal = f05_initializer(root, name, [scalar])
        assert literal['kind'] == kind
    for name, element in [
        ('inferredArray', 'DOUBLE'), ('singleArray', 'FLOAT'),
        ('doubleArray', 'DOUBLE'), ('integers', 'INT'),
        ('referenceArray', 'FLOAT'), ('callArray', 'BOOL'),
    ]:
        array = f05_initializer(root, name, ['ARRAY', [element]])
        assert array['kind'] == 'array_expr'
        assert len(array['children']) == 2
        assert [child['type'] for child in array['children']] == [[element], [element]]
    for name, value in [
        ('inferredDict', 'DOUBLE'), ('singleDict', 'FLOAT'),
        ('doubleDict', 'DOUBLE'), ('flags', 'BOOL'),
    ]:
        dictionary = f05_initializer(root, name, ['DICT', ['STRING'], [value]])
        assert dictionary['kind'] == 'dictionary_expr'
        # The public dictionary child roles alternate key and value per entry.
        children = dictionary['children']
        assert len(children) == 4
        for key_node, value_node in zip(children[::2], children[1::2]):
            assert key_node['type'] == ['STRING']
            assert value_node['type'] == [value]

    dictionary = f05_initializer(root, 'referenceDict', ['DICT', ['STRING'], ['FLOAT']])
    assert [child['type'] for child in dictionary['children']] == [['STRING'], ['FLOAT']]
    # Component types determine the collection type at every nesting level.
    nested = f05_initializer(root, 'nestedArray', ['ARRAY', ['ARRAY', ['INT']]])
    assert [child['type'] for child in nested['children']] == [['ARRAY', ['INT']]] * 2
    dictionary = f05_initializer(root, 'numericKeys', ['DICT', ['INT'], ['STRING']])
    assert [child['type'] for child in dictionary['children']] == [
        ['INT'], ['STRING'], ['INT'], ['STRING']]


def test_recursive_annotations_and_aliases(f05_probe):
    source = '''var forwardAlias: Index
struct Parcel<First, Second> {}
struct Payload {}
typealias Index = UInt32
typealias List = [Index?]
var optional: Payload?
var array: [Index?]
var unique: Set<String>
var mapping: [String: [Int?]]
var tuple: (Int, String, Bool)
var callback: (String, Int) -> Bool
var generic: Parcel<String, Int>
var alias: List
'''
    root = f05_clean(f05_probe(source))
    expected = {
        'forwardAlias': ['UINT32'],
        'optional': ['OPTIONAL', ['NAMED', 'Payload']],
        'array': ['ARRAY', ['OPTIONAL', ['UINT32']]],
        'unique': ['SET', ['STRING']],
        'mapping': ['DICT', ['STRING'], ['ARRAY', ['OPTIONAL', ['INT']]]],
        'tuple': ['TUPLE', [['INT'], ['STRING'], ['BOOL']]],
        'callback': ['FUNC', [['STRING'], ['INT']], ['BOOL']],
        'generic': ['GENERIC_INST', ['NAMED', 'Parcel'], [['STRING'], ['INT']]],
        'alias': ['ARRAY', ['OPTIONAL', ['UINT32']]],
    }
    for name, meaning in expected.items():
        declaration = f05_decl(root, name)
        assert f05_type_meaning(declaration['type']) == meaning, name
        assert len(declaration['children']) == 1, declaration
        annotation = declaration['children'][0]
        assert f05_type_meaning(annotation['type']) == meaning, name
    for name, meaning in [('Index', ['UINT32']), ('List', expected['alias'])]:
        alias = f05_decl(root, name, 'typealias_decl')
        assert f05_type_meaning(alias['type']) == meaning
        assert f05_type_meaning(alias['children'][0]['type']) == meaning


def test_generic_nested_and_extension_member_types(f05_probe):
    source = '''struct Holder<Element> {
 struct Token {}
 typealias Count = UInt32
 var element: Element
 var token: Token
 var count: Count
}
extension Holder {
 func items(_ value: Items) -> Items { return value }
 func cursor(_ value: Cursor) -> Cursor { return value }
 func countValue(_ value: Count) -> Count { return value }
}
extension Holder { typealias Items = [Element] }
extension Holder { struct Cursor {} }
extension Holder {
 func cursorAgain(_ value: Cursor) -> Cursor { return value }
 func itemsAgain(_ value: Items) -> Items { return value }
}
'''
    root = f05_clean(f05_probe(source))
    parameter = ['GENERIC_PARAM', 'Element']
    for name, expected in [
        ('element', parameter), ('token', ['NAMED', 'Token']), ('count', ['UINT32']),
    ]:
        member = f05_decl(root, name)
        assert f05_type_meaning(member['type']) == expected
        assert f05_type_meaning(f02_child(member, 'type_ident')['type']) == expected
    for name, expected in [
        ('items', ['ARRAY', parameter]), ('itemsAgain', ['ARRAY', parameter]),
        ('cursor', ['NAMED', 'Cursor']), ('cursorAgain', ['NAMED', 'Cursor']),
        ('countValue', ['UINT32']),
    ]:
        function = f05_decl(root, name, 'func_decl')
        argument = f02_child(function, 'parameter', 'value')
        assert f05_type_meaning(argument['type']) == expected, name
        assert f05_type_meaning(f02_child(argument, 'type_ident')['type']) == expected
        result_annotation = f02_child(function, 'type_ident')
        assert f05_type_meaning(result_annotation['type']) == expected, name
        assert function['type'][0] == 'FUNC'
        assert f05_type_meaning(function['type'][2]) == expected, name
        body = f02_child(function, 'brace_stmt')
        returned = f02_child(f02_child(body, 'return_stmt'), 'unresolved_decl_ref_expr')
        assert f05_type_meaning(returned['type']) == expected, name


def test_expression_and_optional_binding_types(f05_probe):
    source = '''let a = 8
let b = 3
let sum = a + b
let difference = a - b
let product = a * b
let quotient = a / b
let remainder = a % b
let singleA: Float = 1.5
let singleB: Float = 2.5
let singleProduct = singleA * singleB
let doubleA = 3.25
let doubleB = 1.25
let doubleSum = doubleA + doubleB
var unsignedA: UInt32
var unsignedB: UInt32
let unsignedDifference = unsignedA - unsignedB
let equal = a == b
let unequal = a != b
let less = a < b
let greater = a > b
let atMost = a <= b
let atLeast = a >= b
let conjunction = true && false
let disjunction = false || true
func cast(value: Any) {
 let convertedString = value as? String
 let convertedInt = value as? Int
}
func conditional(value: Int?) {
 if let value = value {
  let branchRead = value
 } else {
  let elseRead = value
 }
 let afterBranch = value
 if var mutable = value {
  let mutableRead = mutable
 }
}
func guarding(value: String?) {
 guard let value = value else { return }
 let guardRead = value
}
'''
    root = f05_clean(f05_probe(source))
    for name, scalar in [
        ('sum', 'INT'), ('difference', 'INT'), ('product', 'INT'),
        ('quotient', 'INT'), ('remainder', 'INT'), ('singleProduct', 'FLOAT'),
        ('doubleSum', 'DOUBLE'), ('unsignedDifference', 'UINT32'),
    ]:
        expression = f05_initializer(root, name, [scalar])
        assert expression['kind'] == 'binary_expr'
        assert [child['type'] for child in expression['children']] == [[scalar], [scalar]]
    for name in ('equal', 'unequal', 'less', 'greater', 'atMost', 'atLeast',
                 'conjunction', 'disjunction'):
        assert f05_initializer(root, name, ['BOOL'])['kind'] == 'binary_expr'
    for name, scalar in [('convertedString', 'STRING'), ('convertedInt', 'INT')]:
        cast = f05_initializer(root, name, ['OPTIONAL', [scalar]])
        assert cast['kind'] == 'cast_expr'
        assert f02_child(cast, 'type_ident')['type'] == [scalar]
    for name, expected in [
        ('branchRead', ['INT']), ('afterBranch', ['OPTIONAL', ['INT']]),
        ('guardRead', ['STRING']), ('elseRead', ['OPTIONAL', ['INT']]),
        ('mutableRead', ['INT']),
    ]:
        assert f05_initializer(root, name, expected)['kind'] == 'unresolved_decl_ref_expr'
    for name, statement_kind, scalar in [
        ('conditional', 'if_stmt', 'INT'), ('guarding', 'guard_stmt', 'STRING'),
    ]:
        function = f05_decl(root, name, 'func_decl')
        assert f02_child(function, 'parameter', 'value')['type'] == ['OPTIONAL', [scalar]]
        statement = f02_children(f02_child(function, 'brace_stmt'), statement_kind)[0]
        binding = f02_child(statement, 'optional_binding_cond')
        assert binding['type'] == [scalar]
        assert f02_child(binding, 'unresolved_decl_ref_expr')['type'] == ['OPTIONAL', [scalar]]

    source = """func fetch() -> Optional<Int?> { return nil }
func nested(value: Optional<String?>) {
 if let extracted = fetch() { let callRead = extracted }
 guard let kept = value else { return }
 let nestedRead = kept
}
"""
    root = f05_clean(f05_probe(source))
    f05_initializer(root, 'callRead', ['OPTIONAL', ['INT']])
    f05_initializer(root, 'nestedRead', ['OPTIONAL', ['STRING']])


def test_external_names_and_independent_missing_references(f05_probe):
    source = 'var first: RemoteOne\nvar second: RemoteTwo\nvar third: RemoteOne\n'
    # Each arm starts a new analysis and differs only in the supplied names.
    annotations = [('first', 'RemoteOne'), ('second', 'RemoteTwo'), ('third', 'RemoteOne')]
    starts = []
    offset = 0
    for line, (variable, typename) in zip(source.splitlines(keepends=True), annotations):
        start = offset + line.index(': ') + 2
        starts.append((start, start + len(typename)))
        offset += len(line)
    for supplied in [('RemoteOne', 'RemoteTwo'), (), ('RemoteOne',), ('RemoteTwo',)]:
        observed = f05_probe(source, external=supplied)
        root = observed['root']
        assert root is not None
        missing = {}
        for index, ((variable, typename), span) in enumerate(zip(annotations, starts)):
            if typename in supplied:
                declaration = f05_decl(root, variable)
                assert declaration['type'] == ['NAMED', typename]
                assert f02_child(declaration, 'type_ident')['type'] == ['NAMED', typename]
            else:
                line_start = source.rfind('\n', 0, span[0]) + 1
                missing[span] = (index + 1, span[0] - line_start + 1)
        # Do not interpret recovery types or parse free-text diagnostic prose.
        # Reporting and source attribution do not establish message meaning.
        from F08_helpers import f08_assert_diagnostics
        expected = [('use.swift', (line, col, start, end))
                    for (start, end), (line, col) in missing.items()]
        f08_assert_diagnostics(observed['errors'], expected, 'single')
        if not missing:
            assert observed['errors'] == []
            uses = source + 'let readFirst = RemoteOne()\nlet readSecond = RemoteTwo()\n'
            resolved = f05_clean(f05_probe(uses, external=supplied))
            f05_initializer(resolved, 'readFirst', ['NAMED', 'RemoteOne'])
            f05_initializer(resolved, 'readSecond', ['NAMED', 'RemoteTwo'])
