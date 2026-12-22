# feature: F12
"""Generic and protocol obligations through source analysis.

Constraint retention and call validation use trailing where clauses.
Source-level result substitution is outside the baseline scope; diagnostic
meaning is not classified from human-readable text.
"""
from F05_helpers import f05_clean, f05_decl, f05_initializer, f05_type_meaning
from F11_helpers import f11_reported_on, f11_reported_within
from F12_helpers import f12_probe, f12_child, f12_constraints


def test_generic_requirement_retention_and_bound_validity(f12_probe):
    source = '''protocol Tagged {}
protocol Readable {}
class Root {}
func constrained<A, B, C>(_ first: A, _ second: B, _ third: C) -> A where A: Tagged, B: Root, C == String, A: Readable { return first }
'''
    root = f05_clean(f12_probe(source))
    function = f05_decl(root, 'constrained', 'func_decl')
    for name, expected in [
        ('A', {('CONFORMANCE', 'Tagged'), ('CONFORMANCE', 'Readable')}),
        ('B', {('SUPERCLASS', ('NAMED', 'Root'))}),
        ('C', {('SAME_TYPE', ('STRING',))}),
    ]:
        parameter = f12_child(function, 'generic_param', name)
        assert f05_type_meaning(parameter['type']) == ['GENERIC_PARAM', name]
        assert f12_constraints(parameter) == expected

    # The same conformance-style syntax must reject value-type bounds.
    for prefix, bound in [('struct Bound {}\n', 'Bound'), ('enum Bound {}\n', 'Bound'),
                          ('', 'Int'), ('', 'String'), ('', 'Bool')]:
        line = f'func constrained<T>(_ value: T) where T: {bound} {{}}'
        source = prefix + line + '\n'
        root = f11_reported_on(f12_probe(source), source, line)
        function = f05_decl(root, 'constrained', 'func_decl')
        parameter = f12_child(function, 'generic_param', 'T')
        assert f05_type_meaning(parameter['type']) == ['GENERIC_PARAM', 'T']


def test_generic_call_protocol_constraints(f12_probe):
    # Concrete declared results establish successful calls without assuming
    # source-level generic result substitution.
    declarations = '''protocol Tagged {}
struct Tag: Tagged {}
struct Plain {}
struct Later {}
extension Later: Tagged {}
func accept<T>(_ value: T) -> Bool where T: Tagged { return true }
'''
    # A conformance declared in an extension meets the constraint as well.
    for actual, accepted in [('Tag', True), ('Later', True), ('Plain', False)]:
        source = declarations + f'''func caller(_ value: {actual}) {{
 let result = accept(value)
}}
'''
        observed = f12_probe(source)
        root = (f05_clean(observed) if accepted else
                f11_reported_on(observed, source, ' let result = accept(value)'))
        caller = f05_decl(root, 'caller', 'func_decl')
        parameter = f12_child(caller, 'parameter', 'value')
        assert f05_type_meaning(parameter['type']) == ['NAMED', actual]
        call = f12_child(f05_decl(root, 'result'), 'call_expr')
        assert f05_type_meaning(call['children'][1]['type']) == ['NAMED', actual]
        if accepted:
            f05_initializer(root, 'result', ['BOOL'])
        # No assertion constrains the rejected call's recovery type.

    source = declarations + '''func caller<U>(_ value: U) where U: Tagged {
 let result = accept(value)
}
'''
    root = f05_clean(f12_probe(source))
    call = f05_initializer(root, 'result', ['BOOL'])
    argument = call['children'][1]
    assert f05_type_meaning(argument['type']) == ['GENERIC_PARAM', 'U']
    assert ('CONFORMANCE', 'Tagged') in f12_constraints(argument)

    # Bounds are checked by protocol identity, at every generic position and
    # for every bound, including concrete builtins and constrained arguments.
    declarations = """protocol Tagged {}
protocol Readable {}
struct Tag: Tagged {}
struct Both: Tagged, Readable {}
func accept<A, B>(_ first: A, _ second: B) -> Bool where A: Tagged, B: Tagged, B: Readable { return true }
"""
    for actual, accepted in [('Both', True), ('Tag', False), ('Int', False)]:
        source = declarations + f'func caller(first: Tag, second: {actual}) {{\n let result = accept(first, second)\n}}\n'
        observed = f12_probe(source)
        root = (f05_clean(observed) if accepted else
                f11_reported_on(observed, source, ' let result = accept(first, second)'))
        if accepted:
            f05_initializer(root, 'result', ['BOOL'])
    for bound, accepted in [('Tagged', True), ('Other', False)]:
        source = f"""protocol Tagged {{}}
protocol Other {{}}
func accept<T>(_ value: T) -> Bool where T: Tagged {{ return true }}
func caller<U>(_ value: U) where U: {bound} {{
 let result = accept(value)
}}
"""
        observed = f12_probe(source)
        root = (f05_clean(observed) if accepted else
                f11_reported_on(observed, source, ' let result = accept(value)'))
        if accepted:
            f05_initializer(root, 'result', ['BOOL'])


def test_protocol_requirements_across_implementation_origins(f12_probe):
    requirements = '''protocol Shape {
 func area() -> Int
 var title: String { get }
}
'''
    members = {
        'area': ' func area() -> Int { return 7 }\n',
        'title': ' var title: String { return "shape" }\n',
    }
    for origin in ('direct', 'extension', 'inherited', 'default', 'enum', 'actor', 'refined', 'second-parent'):
        # Remove each requirement separately in the same origin to prove both
        # that its implementation is found and that an absent one is diagnosed.
        for missing in (None, 'area', 'title'):
            body = ''.join(text for name, text in members.items() if name != missing)
            if origin in ('direct', 'enum', 'actor', 'refined', 'second-parent'):
                owner_kind = origin if origin in ('enum', 'actor') else 'struct'
                protocol_name = 'Solid' if origin in ('refined', 'second-parent') else 'Shape'
                declaration = f'{owner_kind} Figure: {protocol_name} {{'
                suffix = declaration + '\n' + body + '}\n'
                owner = 'Figure'
            elif origin == 'extension':
                declaration = 'struct Figure: Shape {}'
                suffix = declaration + '\nextension Figure {\n' + body + '}\n'
                owner = 'Figure'
            elif origin == 'inherited':
                declaration = 'class Figure: Middle, Shape {}'
                suffix = 'class Parent {\n' + body + '}\nclass Middle: Parent {}\n' + declaration + '\n'
                owner = 'Parent'
            else:
                declaration = 'struct Figure: Shape {}'
                suffix = 'extension Shape {\n' + body + '}\n' + declaration + '\n'
                owner = 'Shape'
            # 'second-parent' inherits the requirements from a later parent.
            parents = {'refined': 'protocol Solid: Shape {}\n',
                       'second-parent': 'protocol Marker {}\nprotocol Solid: Marker, Shape {}\n'}
            source = requirements + parents.get(origin, '') + suffix
            source += 'struct Unrelated {\n' + ''.join(members.values()) + '}\n'
            observed = f12_probe(source)
            root = (f05_clean(observed) if missing is None else
                    f11_reported_on(observed, source, declaration))
            protocol = f12_child(root, 'protocol_decl', 'Shape')
            for name, kind in [('area', 'INT'), ('title', 'STRING')]:
                requirement = f12_child(protocol, 'protocol_requirement', name)
                annotation = f12_child(requirement, 'type_ident')
                assert f05_type_meaning(annotation['type']) == [kind]
            owner_kind = ('extension_decl' if origin in ('extension', 'default')
                          else 'class_decl' if origin == 'inherited' else
                          origin + '_decl' if origin in ('enum', 'actor') else 'struct_decl')
            body_node = f12_child(f12_child(root, owner_kind, owner), 'brace_stmt')
            for name, kind in [('area', 'func_decl'), ('title', 'var_decl')]:
                if name != missing:
                    f12_child(body_node, kind, name)


def test_concrete_protocol_method_signature_compatibility(f12_probe):
    for owner, required, implemented, body, parameter_types, result_type, accepted in [
        ('struct', 'at point: Int', 'at local: Int', 'return local', ['INT'], 'INT', True),
        ('struct', 'at point: Int', 'at local: Int', 'return true', ['INT'], 'BOOL', False),
        ('struct', 'at point: Int', 'at local: Int, extra: Int', 'return local', ['INT', 'INT'], 'INT', False),
        ('struct', 'at point: Int', 'at local: String', 'return 1', ['STRING'], 'INT', False),
        ('struct', 'at point: Int', 'from local: Int', 'return local', ['INT'], 'INT', False),
        ('struct', '_ point: Int', '_ local: Int', 'return local', ['INT'], 'INT', True),
        ('struct', '_ point: Int', 'local: Int', 'return local', ['INT'], 'INT', False),
        ('class', 'at point: Int', 'at local: Int', 'return true', ['INT'], 'BOOL', False),
        ('struct', '_ first: Int, _ second: Int', '_ first: Int, _ second: String',
         'return first', ['INT', 'STRING'], 'INT', False),
        ('struct', 'at point: Int', '_ local: Int', 'return local', ['INT'], 'INT', False),
    ]:
        annotation = 'Bool' if result_type == 'BOOL' else 'Int'
        line = f' func render({implemented}) -> {annotation} {{ {body} }}'
        source = (f'protocol Painter {{ func render({required}) -> Int }}\n'
                  f'{owner} Brush: Painter {{\n' + line + '\n}\n')
        observed = f12_probe(source)
        root = (f05_clean(observed) if accepted else
                f11_reported_within(observed, source, source[source.index('protocol Painter'):]))
        implementation = f05_decl(root, 'render', 'func_decl')
        parameters = [n for n in implementation['children'] if n['kind'] == 'parameter']
        assert len(parameters) == len(parameter_types)
        for parameter, expected in zip(parameters, parameter_types):
            assert f05_type_meaning(f12_child(parameter, 'type_ident')['type']) == [expected]
        assert f05_type_meaning(f12_child(implementation, 'type_ident')['type']) == [result_type]

    for argument, accepted in [('Apple', True), ('Pear', False)]:
        source = f"""struct Apple {{}}
struct Pear {{}}
protocol Painter {{ func render(_ point: Apple) -> Int }}
struct Brush: Painter {{
 func render(_ local: {argument}) -> Int {{ return 1 }}
}}
"""
        observed = f12_probe(source)
        root = (f05_clean(observed) if accepted else
                f11_reported_within(observed, source, source[source.index('protocol Painter'):]))
        method = f05_decl(root, 'render', 'func_decl')
        parameter = f12_child(method, 'parameter', 'local')
        assert f05_type_meaning(f12_child(parameter, 'type_ident')['type']) == ['NAMED', argument]


def test_associated_types_aliases_and_constrained_extension(f12_probe):
    source = '''protocol Container {
 associatedtype Item
 func obtain() -> Item
 var item: Item { get }
}
struct TextContainer: Container {
 typealias Item = String
 func obtain() -> Item { return "hello" }
 var item: Item { return "value" }
}
'''
    root = f05_clean(f12_probe(source))
    protocol = f12_child(root, 'protocol_decl', 'Container')
    associated = f12_child(protocol, 'protocol_requirement', 'Item')
    assert associated['associated']
    assert f05_type_meaning(associated['type']) == ['GENERIC_PARAM', 'Item']
    for name, typename in [('obtain', 'Item'), ('item', 'Item')]:
        requirement = f12_child(protocol, 'protocol_requirement', name)
        assert f05_type_meaning(f12_child(requirement, 'type_ident')['type']) == ['GENERIC_PARAM', typename]
    alias = f05_decl(root, 'Item', 'typealias_decl')
    assert f05_type_meaning(alias['type']) == ['STRING']
    method = f05_decl(root, 'obtain', 'func_decl')
    assert f05_type_meaning(f12_child(method, 'type_ident')['type']) == ['STRING']

    source = """protocol Indexed {
 associatedtype FirstIndex
 associatedtype SecondIndex
 func first() -> FirstIndex
 func second() -> SecondIndex
}
"""
    root = f05_clean(f12_probe(source))
    protocol = f12_child(root, 'protocol_decl', 'Indexed')
    for method_name, type_name in [('first', 'FirstIndex'), ('second', 'SecondIndex')]:
        associated = f12_child(protocol, 'protocol_requirement', type_name)
        assert associated['associated']
        assert f05_type_meaning(associated['type']) == ['GENERIC_PARAM', type_name]
        method = f12_child(protocol, 'protocol_requirement', method_name)
        assert f05_type_meaning(f12_child(method, 'type_ident')['type']) == ['GENERIC_PARAM', type_name]

    for constrained in (False, True):
        condition = 'where Value: Tagged' if constrained else ''
        source = '''protocol Tagged {}
protocol Wrapped {}
class Box<Value> {}
func accept<T>(_ value: T) -> Bool where T: Tagged { return true }
''' + f'''extension Box: Wrapped {condition} {{
 func inspect(_ value: Value) {{
  let result = accept(value)
 }}
}}
'''
        observed = f12_probe(source)
        root = (f05_clean(observed) if constrained else
                f11_reported_on(observed, source, '  let result = accept(value)'))
        extension = f12_child(root, 'extension_decl', 'Box')
        conformance = f12_child(extension, 'conformance')
        assert f12_child(conformance, 'type_ident')['token'] == 'Wrapped'
        if constrained:
            clause = f12_child(extension, 'where_clause')
            requirement = f12_child(clause, 'binary_expr')
            left, right = requirement['children']
            assert left['token'] == 'Value'
            assert right['token'] == 'Tagged'
            assert f05_type_meaning(left['type']) == ['GENERIC_PARAM', 'Value']
            assert f05_type_meaning(right['type']) == ['NAMED', 'Tagged']
            assert ('CONFORMANCE', 'Tagged') in f12_constraints(left)
            call = f05_initializer(root, 'result', ['BOOL'])
            assert ('CONFORMANCE', 'Tagged') in f12_constraints(call['children'][1])
