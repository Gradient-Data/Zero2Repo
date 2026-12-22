# feature: F04
"""Acceptance checks for public type inspection, substitution and relationships."""
from F04_helpers import (
    F04_SCALARS, F04Types, f04_cstr, f04_description_tokens, f04_probe,
)


def test_scalar_descriptions(f04_probe):
    types = F04Types()
    calls = []
    for kind in F04_SCALARS:
        ref = types.add([kind])
        calls.append(f'description({ref}); number(type_kind_of({ref})==TY_{kind});')
    observed = f04_probe(types.source() + '\n' + '\n'.join(calls))
    expected = []
    for name in F04_SCALARS.values():
        expected += [name, 1]
    assert observed == expected


def test_compound_descriptions(f04_probe):
    # Expected shell grammar was verified against the reference; spacing is free.
    cases = [
        (['NAMED', 'Parcel'], 'Parcel'),
        (['GENERIC_PARAM', 'Element', 4], 'Element'),
        (['OPTIONAL', ['ARRAY', ['STRING']]], '[String]?'),
        (['SET', ['INT16']], 'Set<Int16>'),
        (['DICT', ['STRING'], ['OPTIONAL', ['UINT8']]], '[String: UInt8?]'),
        (['TUPLE', [['left', ['INT']], [None, ['BOOL']], ['right', ['STRING']]]],
         '(left: Int, Bool, right: String)'),
        (['TUPLE', []], '()'),
        (['GENERIC_INST', ['NAMED', 'Pair'], [['STRING'], ['INT']]], 'Pair<String, Int>'),
        (['ASSOC_REF', 'Source', 'Item'], 'Source.Item'),
        (['METATYPE', ['NAMED', 'Parcel']], 'Parcel.Type'),
        (['METATYPE', ['INT']], 'Int.Type'),
        (['METATYPE', ['ARRAY', ['STRING']]], '[String].Type'),
        (['PROTOCOL_COMPOSITION', [['NAMED', 'Readable'], ['NAMED', 'Writable']]],
         'Readable & Writable'),
    ]
    # Each effect can occur independently; a formatter must retain both bits.
    for asynchronous, throwing, effects in [(0, 0, ''), (1, 0, 'async'),
                                             (0, 1, 'throws'), (1, 1, 'async throws')]:
        cases.append((['FUNC', [['INT'], ['STRING']], ['BOOL'], asynchronous, throwing],
                      f'(Int, String) {effects} -> Bool'))
    cases.append((['FUNC', [], ['VOID'], 0, 0], '() -> Void'))
    types = F04Types()
    calls = []
    for spec, _ in cases:
        ref = types.add(spec)
        calls.append(f'description({ref}); number(type_kind_of({ref})==TY_{spec[0]});')
    observed = f04_probe(types.source() + '\n' + '\n'.join(calls))
    assert len(observed) == 2 * len(cases)
    assert observed[1::2] == [1] * len(cases)
    for actual, (_, expected) in zip(observed[::2], cases):
        assert f04_description_tokens(actual) == f04_description_tokens(expected), (actual, expected)


def test_structural_equality(f04_probe):
    integer, string, boolean = ['INT'], ['STRING'], ['BOOL']
    named = lambda name: ['NAMED', name]
    param = lambda name, index: ['GENERIC_PARAM', name, index]
    cases = [(None, None, [1, 1]), (None, integer, [0, 0]), (integer, None, [0, 0])]
    # Separate aggregates ensure that equality of objects is not pointer equality.
    equal = [[k] for k in F04_SCALARS] + [
        named('Parcel'), param('T', 2), ['ASSOC_REF', 'T', 'Item'],
        ['DICT', string, integer], ['TUPLE', [['a', integer], [None, string]]],
        ['FUNC', [integer, string], boolean, 1, 1],
        ['GENERIC_INST', named('Pair'), [integer, string]],
        ['PROTOCOL_COMPOSITION', [named('P'), named('Q')]],
    ]
    equal += [[k, integer] for k in ('OPTIONAL', 'ARRAY', 'SET')]
    cases += [(value, value, [1, 1]) for value in equal]
    cases += [(named('Parcel'), named('Crate'), [0, 0]),
              (param('T', 2), param('U', 2), [0, 0]),
              (param('T', 2), param('T', 7), [1, 0]),
              (['ARRAY', param('T', 2)], ['ARRAY', param('T', 7)], [1, 0]),
              (['TUPLE', [['left', integer], [None, string]]],
               ['TUPLE', [['renamed', integer], ['label', string]]], [1, 1])]
    wrappers = [
        lambda p: ['GENERIC_INST', named('Pair'), [integer, p]],
        lambda p: ['FUNC', [integer, p], boolean, 0, 0],
        lambda p: ['FUNC', [integer], p, 0, 0],
        lambda p: ['DICT', p, integer], lambda p: ['DICT', integer, p],
        lambda p: ['TUPLE', [[None, integer], [None, p]]],
        # Deep comparison applies through every container, not only arrays.
        lambda p: ['OPTIONAL', p], lambda p: ['SET', p],
        lambda p: ['PROTOCOL_COMPOSITION', [named('P'), p]],
    ]
    cases += [(wrap(param('T', 2)), wrap(param('T', 7)), [1, 0]) for wrap in wrappers]
    unequal = [
        (['TUPLE', [[None, integer], [None, string]]],
         ['TUPLE', [[None, integer], [None, boolean]]]),
        (['FUNC', [integer, string], boolean, 0, 0],
         ['FUNC', [integer, boolean], boolean, 0, 0]),
        (['DICT', string, integer], ['DICT', boolean, integer]),
        (['DICT', string, integer], ['DICT', string, boolean]),
        (['DICT', string, integer], ['DICT', integer, string]),
        (['TUPLE', [[None, integer], [None, string]]],
         ['TUPLE', [[None, string], [None, integer]]]),
        (['TUPLE', [[None, integer]]], ['TUPLE', [[None, integer], [None, string]]]),
        (['ASSOC_REF', 'T', 'Item'], ['ASSOC_REF', 'U', 'Item']),
        (['ASSOC_REF', 'T', 'Item'], ['ASSOC_REF', 'T', 'Key']),
    ]
    unequal += [([k, integer], [k, string]) for k in ('OPTIONAL', 'ARRAY', 'SET')]
    base = ['GENERIC_INST', named('Pair'), [integer, string]]
    unequal += [(base, other) for other in [
        ['GENERIC_INST', named('Other'), [integer, string]],
        ['GENERIC_INST', named('Pair'), [string, integer]],
        ['GENERIC_INST', named('Pair'), [integer, boolean]],
        ['GENERIC_INST', named('Pair'), [integer]],
    ]]
    base = ['FUNC', [integer, string], boolean, 0, 0]
    unequal += [(base, other) for other in [
        ['FUNC', [string, integer], boolean, 0, 0],
        ['FUNC', [integer], boolean, 0, 0],
        ['FUNC', [integer, string], string, 0, 0],
        ['FUNC', [integer, string], boolean, 1, 0],
        ['FUNC', [integer, string], boolean, 0, 1],
    ]]
    base = ['PROTOCOL_COMPOSITION', [named('P'), named('Q')]]
    unequal += [(base, other) for other in [
        ['PROTOCOL_COMPOSITION', [named('Q'), named('P')]],
        ['PROTOCOL_COMPOSITION', [named('P'), named('R')]],
        ['PROTOCOL_COMPOSITION', [named('P')]],
    ]]
    cases += [(a, b, [0, 0]) for a, b in unequal]
    types = F04Types()
    calls = []
    for a, b, _ in cases:
        left, right = types.add(a), types.add(b)
        calls.append(f'compare({left},{right});')
    observed = f04_probe(types.source() + '\n' + '\n'.join(calls))
    assert observed == [value for _, _, values in cases for value in values]


def test_non_destructive_substitution(f04_probe):
    hit = ['GENERIC_PARAM', 'T', 1]
    unknown = ['GENERIC_PARAM', 'Unmapped', 9]
    named_unknown = ['NAMED', 'Unbound']
    alias = ['NAMED', 'Alias']
    replacement = ['ARRAY', ['GENERIC_PARAM', 'V', 6]]
    before = ['TUPLE', [['hit', hit], ['unknown', unknown], ['named', named_unknown], ['alias', alias]]]
    after = ['TUPLE', [['hit', replacement], ['unknown', unknown], ['named', named_unknown],
                       ['alias', ['STRING']]]]
    cases = [(hit, replacement), (alias, ['STRING']), (unknown, unknown),
             (named_unknown, named_unknown), (before, after)]
    cases += [([kind, before], [kind, after]) for kind in ('OPTIONAL', 'ARRAY', 'SET')]
    cases += [
        (['DICT', hit, before], ['DICT', replacement, after]),
        (['FUNC', [before, alias], hit, 1, 1], ['FUNC', [after, ['STRING']], replacement, 1, 1]),
        (['GENERIC_INST', ['NAMED', 'Container'], [before, hit]],
         ['GENERIC_INST', ['NAMED', 'Container'], [after, replacement]]),
    ]
    for wrap in (
        lambda p: ['DICT', ['INT'], p],
        lambda p: ['TUPLE', [['fixed', ['INT']], ['changed', p]]],
        lambda p: ['GENERIC_INST', ['NAMED', 'Container'], [['INT'], p]],
    ):
        cases.append((wrap(hit), wrap(replacement)))
    for asynchronous, throwing in ((0, 0), (1, 0), (0, 1)):
        cases.append((['FUNC', [['INT'], hit], ['BOOL'], asynchronous, throwing],
                      ['FUNC', [['INT'], replacement], ['BOOL'], asynchronous, throwing]))
    types = F04Types()
    substitutions = [('T', replacement), ('Alias', ['STRING']), ('V', ['BOOL']), ('Container', ['DATA'])]
    mappings = [(name, types.add(value)) for name, value in substitutions]
    refs = [types.add(old) for old, _ in cases]
    calls = ['TypeSubstitution sub={0}; TypeArena arena; type_arena_init(&arena,0);']
    calls += [f'type_sub_set(&sub,{f04_cstr(name)},{ref});' for name, ref in mappings]
    for ref in refs:
        calls += [f'type_result({ref});',
                  f'type_result(type_substitute({ref},&sub,&arena));', f'type_result({ref});']
    calls += ['type_arena_free(&arena);']
    observed = f04_probe(types.source() + '\n' + '\n'.join(calls))
    assert observed == [value for old, new in cases for value in (old, new, old)]


def test_substitution_capacity_and_updates(f04_probe):
    types = F04Types()
    # Distinct replacement content exposes lookup aliasing as well as retention.
    refs = [types.add(['NAMED', f'Value{i}']) for i in range(18)]
    calls = ['TypeSubstitution sub={0};', 'type_result(type_sub_lookup(&sub,"Missing"));']
    expected = [None]
    for i in range(16):
        calls += [f'type_sub_set(&sub,"Key{i}",{refs[i]});',
                  f'type_result(type_sub_lookup(&sub,"Key{i}"));']
        expected += [['NAMED', f'Value{i}']]
        if i == 2:
            calls += [f'type_sub_set(&sub,"Key0",{refs[16]});',
                      'type_result(type_sub_lookup(&sub,"Key0"));']
            expected += [['NAMED', 'Value16']]
    calls += [f'type_sub_set(&sub,"OverflowA",{refs[16]});',
              f'type_sub_set(&sub,"OverflowB",{refs[17]});']
    for i in range(16):
        calls += [f'type_result(type_sub_lookup(&sub,"Key{i}"));']
        expected += [['NAMED', f'Value{16 if i == 0 else i}']]
    for name in ('OverflowA', 'OverflowB'):
        calls += [f'type_result(type_sub_lookup(&sub,{f04_cstr(name)}));']
        expected += [None]
    calls += [f'type_sub_set(&sub,"Key15",{refs[17]});',
              f'char update_key[]="Key0"; type_sub_set(&sub,update_key,{refs[17]});']
    for i in range(16):
        calls += [f'type_result(type_sub_lookup(&sub,"Key{i}"));']
        expected += [['NAMED', f'Value{17 if i in (0, 15) else i}']]
    for name in ('OverflowA', 'OverflowB', 'Missing'):
        calls += [f'type_result(type_sub_lookup(&sub,{f04_cstr(name)}));']
        expected += [None]
    assert f04_probe(types.source() + '\n' + '\n'.join(calls)) == expected


def test_conformance_keys_and_first_condition(f04_probe):
    body = r'''
    ConformanceTable ct={0}; ASTNode first={.kind=AST_WHERE_CLAUSE};
    ASTNode second={.kind=AST_WHERE_CLAUSE};
    char parcel[]="Parcel", readable[]="Readable";
    relationship(&ct,"Parcel","Readable",&first,&second);
    conformance_table_add_conditional(&ct,"Parcel","Readable",&first);
    relationship(&ct,parcel,readable,&first,&second);
    relationship(&ct,"Crate","Readable",&first,&second);
    relationship(&ct,"Parcel","Writable",&first,&second);
    conformance_table_add_conditional(&ct,"Parcel","Readable",&second);
    conformance_table_add(&ct,"Parcel","Readable");
    relationship(&ct,"Parcel","Readable",&first,&second);
    conformance_table_add(&ct,"Crate","Readable");
    conformance_table_add_conditional(&ct,"Crate","Readable",&second);
    relationship(&ct,"Crate","Readable",&first,&second);
    conformance_table_add_conditional(&ct,"Parcel","Writable",&second);
    relationship(&ct,"Parcel","Writable",&first,&second);
    relationship(&ct,"Parcel","Readable",&first,&second);
    relationship(&ct,"Crate","Writable",&first,&second);
    conformance_table_free(&ct);
    '''
    expected = [0, 0, 1, 1, 0, 0, 0, 0, 1, 1, 1, 0, 1, 2, 1, 1, 0, 0]
    growth = []
    for i in range(300):
        growth.append(f'conformance_table_add_conditional(&ct,"Owner{i}","Readable",&first);')
    for i in range(300):
        growth.append(f'relationship(&ct,"Owner{i}","Readable",&first,&second);')
        expected += [1, 1]
    body = body.replace('conformance_table_free(&ct);', '\n'.join(growth) + '\nconformance_table_free(&ct);')
    assert f04_probe(body) == expected


def test_associated_type_complete_key_and_first_binding(f04_probe):
    records = [
        ('Parcel', 'Readable', 'Item', 'Int'),
        ('Crate', 'Readable', 'Item', 'String'),
        ('Parcel', 'Writable', 'Item', 'Bool'),
        ('Parcel', 'Readable', 'Key', 'UInt8'),
    ]
    records += [(f'Owner{i}', 'Readable', 'Item', f'Value{i}') for i in range(48)]
    calls = ['AssocTypeTable at={0}; assoc_type_table_init(&at);']
    expected = []
    for type_name, protocol, assoc, concrete in records:
        key = ','.join(f04_cstr(s) for s in (type_name, protocol, assoc))
        calls += [f'text_result(assoc_type_table_get(&at,{key}));',
                  f'assoc_type_table_add(&at,{key},{f04_cstr(concrete)});',
                  f'text_result(assoc_type_table_get(&at,{key}));']
        expected += [None, concrete]
    for type_name, protocol, assoc, concrete in records:
        key = ','.join(f04_cstr(s) for s in (type_name, protocol, assoc))
        calls += [f'assoc_type_table_add(&at,{key},"Replacement");',
                  f'text_result(assoc_type_table_get(&at,{key}));']
        expected += [concrete]
    for record in [('Crate', 'Writable', 'Item'), ('Parcel', 'Readable', 'Value'),
                   ('Unknown', 'Readable', 'Item')]:
        key = ','.join(map(f04_cstr, record))
        calls += [f'text_result(assoc_type_table_get(&at,{key}));']
        expected += [None]
    calls += ['assoc_type_table_free(&at);']
    assert f04_probe('\n'.join(calls)) == expected


def test_builtin_conformance_initialization(f04_probe):
    # Finite relationship oracle: FP-04.07 through FP-04.13. Not inferred from
    # product records, counts, descriptions, or successful lookups.
    expected = {
        'Int': set('Equatable Hashable Comparable Numeric BinaryInteger SignedInteger SignedNumeric '
                   'FixedWidthInteger CustomStringConvertible Sendable Codable Encodable Decodable '
                   'ExpressibleByIntegerLiteral Copyable'.split()),
        'Float': set('Equatable Hashable Comparable Numeric FloatingPoint BinaryFloatingPoint '
                     'CustomStringConvertible Sendable Codable ExpressibleByIntegerLiteral '
                     'ExpressibleByFloatLiteral Copyable'.split()),
        'Double': set('Equatable Hashable Comparable Numeric FloatingPoint BinaryFloatingPoint '
                      'CustomStringConvertible Sendable Codable ExpressibleByIntegerLiteral '
                      'ExpressibleByFloatLiteral Copyable'.split()),
        'String': set('Equatable Hashable Comparable CustomStringConvertible ExpressibleByStringLiteral '
                      'Sendable Codable Collection Copyable'.split()),
        'Bool': set('Equatable Hashable CustomStringConvertible Sendable Codable '
                    'ExpressibleByBooleanLiteral Copyable'.split()),
        'Array': set('Collection Sequence RandomAccessCollection MutableCollection '
                     'RangeReplaceableCollection ExpressibleByArrayLiteral Sendable'.split()),
        'Dictionary': set('Collection Sequence ExpressibleByDictionaryLiteral Sendable'.split()),
    }
    for name in ('Int8', 'Int16', 'Int32', 'Int64', 'UInt', 'UInt8', 'UInt16', 'UInt32', 'UInt64'):
        expected[name] = {'ExpressibleByIntegerLiteral'}
    for name in ('Void', 'Character', 'Substring', 'Data', 'JSONEncoder', 'JSONDecoder', 'Set', 'Custom'):
        expected[name] = set()
    protocols = sorted(set.union(*expected.values()) | {'CustomProtocol'})
    calls = ['ConformanceTable ct={0}; ASTNode first={.kind=AST_WHERE_CLAUSE};',
             'conformance_table_add_conditional(&ct,"Custom","CustomProtocol",&first);',
             'conformance_table_add_conditional(&ct,"Int","Equatable",&first);',
             'conformance_table_add(&ct,"Int","CustomProtocol");',
             'relationship(&ct,"Custom","CustomProtocol",&first,NULL);',
             'relationship(&ct,"Int","Equatable",&first,NULL);',
             'relationship(&ct,"Int","CustomProtocol",&first,NULL);',
             'conformance_table_init_builtins(&ct);']
    values = [1, 1, 1, 1, 1, 0]
    # Each absent pair guards against global protocol membership or universal
    # conformance. This is one finite-set observation, not scored parameters.
    for name, members in expected.items():
        for protocol in protocols:
            calls += [f'relationship(&ct,{f04_cstr(name)},{f04_cstr(protocol)},&first,NULL);']
            values += [int(protocol in members), 0]
    calls += ['conformance_table_free(&ct);']
    assert f04_probe('\n'.join(calls)) == values
