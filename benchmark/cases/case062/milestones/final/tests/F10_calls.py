# feature: F10
"""Call and member result typing through public source analysis."""
from F05_helpers import f05_clean, f05_decl, f05_initializer
from F10_helpers import f10_probe, f10_call


def test_concrete_overloads_results_exact_matches_and_labels(f10_probe):
    declarations = [
        'func select(_ value: Double) -> Bool { return true }\n',
        'func select(_ value: Int) -> String { return "integer" }\n',
        'func route(left value: Int) -> Double { return 1.5 }\n',
        'func route(right value: Int) -> Bool { return false }\n',
        'func plain() -> Int { return 17 }\n',
    ]
    calls = '''let integerResult = select(12)
let floatingResult = select(2.5)
let leftResult = route(left: 8)
let rightResult = route(right: 8)
let plainResult = plain()
'''
    # Reversing declarations makes a fixed first/last choice observable.
    for ordered in (declarations, list(reversed(declarations))):
        source = ''.join(ordered) + calls
        root = f05_clean(f10_probe(source))
        for name, expected, signature in [
            ('integerResult', ['STRING'], 'func select(_ value: Int)'),
            ('floatingResult', ['BOOL'], 'func select(_ value: Double)'),
            ('leftResult', ['DOUBLE'], 'func route(left value: Int)'),
            ('rightResult', ['BOOL'], 'func route(right value: Int)'),
            ('plainResult', ['INT'], 'func plain()'),
        ]:
            f10_call(root, source, name, expected, signature)


def test_ambiguous_and_excluded_overload_calls(f10_probe):
    declarations = '''func choose(_ value: Float) -> String { return "single" }
func choose(_ value: Double) -> Bool { return true }
'''
    clean = declarations + 'let result = choose(1.5)\n'
    root = f05_clean(f10_probe(clean))
    f10_call(root, clean, 'result', ['BOOL'], 'func choose(_ value: Double)')
    # The baseline exposes only free-text diagnostics, not the planned D.code.
    # Reporting and location do not establish the human-readable category.
    call_messages = {}
    for argument, no_match in [('7', False), ('true', True), ('', True), ('1.5, 2.5', True)]:
        source = declarations + f'let result = choose({argument})\n'
        observed = f10_probe(source)
        errors = observed['errors']
        assert errors, observed
        call_line = source.count('\n')
        assert any(d['line'] == call_line and d['message'] for d in errors), errors
        call_messages[argument] = {d['message'] for d in errors if d['line'] == call_line}
        declaration = f05_decl(observed['root'], 'result')
        calls = [n for n in declaration['children'] if n['kind'] == 'call_expr']
        assert len(calls) == 1, declaration
        if no_match:
            assert calls[0]['type'] is None, calls[0]
        # Ambiguity may retain a recovery type; do not constrain it.
    # Ambiguity and "no overload matches" are different diagnoses of calls to
    # the same function, so one shared message cannot identify both. Only
    # inequality is checked; the wording itself is the implementation's.
    for argument in ('true', '', '1.5, 2.5'):
        assert call_messages['7'] != call_messages[argument], call_messages
    for declarations, good, bad, expected in [
        # Explicit argument labels are part of the match: an unlabelled call
        # matches neither labelled overload.
        ('func route(left value: Int) -> Bool { return true }\n'
         'func route(right value: Int) -> String { return "ok" }\n',
         'route(left: 3)', 'route(3)', ['BOOL']),
        ('func pair(_ first: Int, _ second: Int) -> Bool { return true }\n'
         'func pair(_ first: Int, _ second: Double) -> String { return "ok" }\n',
         'pair(2, 3)', 'pair(2, "bad")', ['BOOL']),
        ('func sequence(_ values: String...) -> Bool { return true }\n'
         'func sequence(_ values: Int...) -> String { return "ok" }\n',
         'sequence("one", "two")', 'sequence("one", true)', ['BOOL']),
    ]:
        root = f05_clean(f10_probe(declarations + 'let result = ' + good))
        f05_initializer(root, 'result', expected)
        observed = f10_probe(declarations + 'let result = ' + bad)
        assert observed['errors']
        assert any(e['message'] and e['line'] == 3 for e in observed['errors'])
        call = next(n for n in f05_decl(observed['root'], 'result')['children'] if n['kind'] == 'call_expr')
        assert call['kind'] == 'call_expr' and call['type'] is None




def test_trailing_defaults_variadics_and_default_preference(f10_probe):
    source = '''func defaults(_ value: Int, suffix: String = "x", enabled: Bool = true) -> Double { return 2.5 }
func spread(_ values: String...) -> Bool { return true }
func mixed(_ head: Int, _ tail: String...) -> String { return "mixed" }
func fewer(_ value: Int, extra: Int = 2, final: Bool = true) -> Bool { return true }
func fewer(_ value: Int, extra: Int = 2) -> String { return "short" }
let allDefaults = defaults(1)
let oneDefault = defaults(1, suffix: "q")
let noDefaults = defaults(1, suffix: "q", enabled: false)
let emptyTail = spread()
let longTail = spread("one", "two", "three")
let fixedOnly = mixed(5)
let fixedAndTail = mixed(5, "a", "b")
let preferred = fewer(4)
'''
    root = f05_clean(f10_probe(source))
    for name in ('allDefaults', 'oneDefault', 'noDefaults'):
        f10_call(root, source, name, ['DOUBLE'], 'func defaults(')
    for name in ('emptyTail', 'longTail'):
        f10_call(root, source, name, ['BOOL'], 'func spread(')
    for name in ('fixedOnly', 'fixedAndTail'):
        f10_call(root, source, name, ['STRING'], 'func mixed(')
    f10_call(root, source, 'preferred', ['STRING'], 'func fewer(_ value: Int, extra: Int = 2)')


def test_native_inherited_extension_and_same_name_members(f10_probe):
    # Direct native properties and methods preserve their distinct result types.
    source = '''class Device {
 var enabled: Bool
 func title() -> String { return "device" }
}
struct Reading {
 var amount: Double
 func count() -> Int { return 9 }
}
enum Signal {
 case on
 var code: Int { return 1 }
 func label() -> String { return "signal" }
}
func inspect(device: Device, reading: Reading, signal: Signal) {
 let classProperty = device.enabled
 let classMethod = device.title()
 let structProperty = reading.amount
 let structMethod = reading.count()
 let enumProperty = signal.code
 let enumMethod = signal.label()
}
'''
    root = f05_clean(f10_probe(source))
    for name, kind in [
        ('classProperty', 'BOOL'), ('classMethod', 'STRING'),
        ('structProperty', 'DOUBLE'), ('structMethod', 'INT'),
        ('enumProperty', 'INT'), ('enumMethod', 'STRING'),
    ]:
        f05_initializer(root, name, [kind])


def test_vocabulary_member_results_chains_and_property_precedence(f10_probe):
    vocabulary = '''arovocab 2
module Drawing 5
C Surface
\tp layer: Layer
\tp maybeLayer: Layer?
\tf makeLayer() -> Layer
\tf findLayer() -> Layer?
\tf reset()
\tf shared() -> Layer
\tf apply(handler: (Int) -> Bool) -> Layer
\tp indexed: Layer_2
\tp size: Int
\tf label() -> String
\tp shared: Rect
C Layer
\tp layer: Rect
\tp bounds: Rect
\tf measure() -> Rect
S Rect
C Layer_2
S Other
\tp exclusive: Rect
'''
    source = '''import Drawing
func inspect(surface: Surface, layer: Layer) {
 let property = surface.layer
 let optionalProperty = surface.maybeLayer
 let method = surface.makeLayer()
 let optionalMethod = surface.findLayer()
 let propertyChain = surface.layer.bounds
 let methodChain = surface.makeLayer().bounds
 let chainedCall = surface.layer.measure()
 let noValue = surface.reset()
 let sharedProperty = surface.shared
 let sharedCall = surface.shared()
 let indexed = surface.indexed
 let size = surface.size
 let label = surface.label()
 let ownLayer = layer.layer
 let applied = surface.apply(handler: { (value: Int) -> Bool in return true })
 let absent = surface.exclusive
}
'''
    root = f05_clean(f10_probe(source, vocabulary))
    for name, expected in [
        ('property', ['NAMED', 'Layer']),
        ('optionalProperty', ['OPTIONAL', ['NAMED', 'Layer']]),
        ('method', ['NAMED', 'Layer']),
        ('optionalMethod', ['OPTIONAL', ['NAMED', 'Layer']]),
        ('propertyChain', ['NAMED', 'Rect']), ('methodChain', ['NAMED', 'Rect']),
        ('chainedCall', ['NAMED', 'Rect']), ('noValue', ['VOID']),
        ('sharedProperty', ['NAMED', 'Rect']), ('sharedCall', ['NAMED', 'Layer']),
        ('indexed', ['NAMED', 'Layer_2']), ('size', ['INT']), ('label', ['STRING']),
        ('ownLayer', ['NAMED', 'Rect']), ('applied', ['NAMED', 'Layer']),
    ]:
        f05_initializer(root, name, expected)
    assert f05_decl(root, 'absent')['children'][-1]['type'] is None



def test_subscripts_unwrap_and_collection_queries(f10_probe):
    source = '''func inspect(array: [String], dictionary: [String: Double], set: Set<Bool>, text: String, maybe: Bool?) {
 let arrayElement = array[0]
 let dictionaryValue = dictionary["key"]
 let unwrapped = maybe!
 let dictionaryUnwrapped = dictionary["key"]!
 let arrayCount = array.count
 let arrayEmpty = array.isEmpty
 let dictionaryCount = dictionary.count
 let dictionaryEmpty = dictionary.isEmpty
 let setCount = set.count
 let setEmpty = set.isEmpty
 let textCount = text.count
 let textEmpty = text.isEmpty
}
'''
    root = f05_clean(f10_probe(source))
    for name, expected in [
        ('arrayElement', ['STRING']), ('dictionaryValue', ['OPTIONAL', ['DOUBLE']]),
        ('unwrapped', ['BOOL']), ('dictionaryUnwrapped', ['DOUBLE']),
    ]:
        f05_initializer(root, name, expected)
    for receiver in ('array', 'dictionary', 'set', 'text'):
        f05_initializer(root, receiver + 'Count', ['INT'])
        f05_initializer(root, receiver + 'Empty', ['BOOL'])
    source = 'func nested(value: Optional<Bool?>) { let result = value! }'
    root = f05_clean(f10_probe(source))
    f05_initializer(root, 'result', ['OPTIONAL', ['BOOL']])



def test_enumerated_collection_and_string_operations(f10_probe):
    source = '''func inspect(array: [Double], dictionary: [String: Bool], set: Set<Int>, text: String) {
 let first = array.first
 let last = array.last
 let sorted = array.sorted()
 let reversed = array.reversed()
 let keys = dictionary.keys
 let values = dictionary.values
 let arrayContains = array.contains(1.5)
 let setContains = set.contains(2)
 let textContains = text.contains("a")
 let prefix = text.hasPrefix("ab")
 let suffix = text.hasSuffix("yz")
 let subset = set.isSubset(of: set)
 let superset = set.isSuperset(of: set)
 let disjoint = set.isDisjoint(with: set)
 let upper = text.uppercased()
 let lower = text.lowercased()
}
'''
    root = f05_clean(f10_probe(source))
    for name in ('first', 'last'):
        f05_initializer(root, name, ['OPTIONAL', ['DOUBLE']])
    for name in ('sorted', 'reversed'):
        f05_initializer(root, name, ['ARRAY', ['DOUBLE']])
    f05_initializer(root, 'keys', ['ARRAY', ['STRING']])
    f05_initializer(root, 'values', ['ARRAY', ['BOOL']])
    for name in ('arrayContains', 'setContains', 'textContains', 'prefix', 'suffix',
                 'subset', 'superset', 'disjoint'):
        f05_initializer(root, name, ['BOOL'])
    for name in ('upper', 'lower'):
        f05_initializer(root, name, ['STRING'])
    root = f05_clean(f10_probe('func nested(array: [String?]) { let head = array.first; let tail = array.last }'))
    for name in ('head', 'tail'):
        f05_initializer(root, name, ['OPTIONAL', ['OPTIONAL', ['STRING']]])



def test_struct_and_class_construction_with_trailing_defaults(f10_probe):
    source = '''struct Parcel {
 init(code: Int, title: String = "untitled", ready: Bool = true) {}
}
class Cabinet {
 init(title: String, weight: Double = 1.5) {}
}
let parcelFull = Parcel(code: 2, title: "book", ready: false)
let parcelOne = Parcel(code: 3, title: "letter")
let parcelTwo = Parcel(code: 4)
let cabinetFull = Cabinet(title: "oak", weight: 2.5)
let cabinetDefault = Cabinet(title: "elm")
'''
    root = f05_clean(f10_probe(source))
    for name in ('parcelFull', 'parcelOne', 'parcelTwo'):
        call = f05_initializer(root, name, ['NAMED', 'Parcel'])
        assert call['kind'] == 'call_expr'
    for name in ('cabinetFull', 'cabinetDefault'):
        call = f05_initializer(root, name, ['NAMED', 'Cabinet'])
        assert call['kind'] == 'call_expr'
