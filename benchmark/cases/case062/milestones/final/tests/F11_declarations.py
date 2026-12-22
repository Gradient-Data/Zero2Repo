# feature: F11
"""Declaration and assignment rules through the public analysis entry.

Diagnostic categories are not exposed as structured fields on the original.
These tests do not infer categories from human-readable text.
"""
from F02_helpers import f02_child, f02_children
from F05_helpers import (
    f05_probe, f05_clean, f05_decl, f05_initializer, f05_type_meaning, f05_walk,
)
from F06_helpers import f06_probe
from F11_helpers import f11_reported_on, f11_reported_within, f11_assignment


def test_initialized_constant_mutation_and_mutable_assignment(f05_probe):
    for annotation, initial, replacement, kind in [
        ('Int', '3', '7', 'INT'),
        ('String', '"before"', '"after"', 'STRING'),
        ('Bool', 'false', 'true', 'BOOL'),
    ]:
        template = '{binding} frozen: ' + annotation + ' = ' + initial + '\nfrozen = ' + replacement + '\n'
        for binding in ('var', 'let'):
            source = template.format(binding=binding)
            observed = f05_probe(source)
            root = (f05_clean(observed) if binding == 'var' else
                    f11_reported_on(observed, source, 'frozen = ' + replacement))
            f05_initializer(root, 'frozen', [kind])
            f11_assignment(root, 'frozen', [kind], [kind])

    # A compound assignment assigns again just the same.
    for binding in ('var', 'let'):
        source = f'{binding} frozen: Int = 3\nfrozen += 4\n'
        observed = f05_probe(source)
        root = (f05_clean(observed) if binding == 'var' else
                f11_reported_on(observed, source, 'frozen += 4'))
        f05_initializer(root, 'frozen', ['INT'])

    for binding in ('var', 'let'):
        source = f'func local() {{\n {binding} cell = 3\n cell = 7\n}}\n'
        observed = f05_probe(source)
        root = (f05_clean(observed) if binding == 'var' else
                f11_reported_on(observed, source, ' cell = 7'))
        f05_initializer(root, 'cell', ['INT'])
        f11_assignment(root, 'cell', ['INT'], ['INT'])


def test_nonliteral_assignment_compatibility(f05_probe):
    # Each row isolates one promised compatibility rule; no collected matrix.
    for prefix, target, value, target_type, value_type, accepted in [
        ('', 'Int', 'String', ['INT'], ['STRING'], False),
        ('', 'Double', 'Int', ['DOUBLE'], ['INT'], False),
        ('', 'Int', 'UInt8', ['INT'], ['UINT8'], False),
        ('struct Left {}\nstruct Right {}\n', 'Left', 'Right',
         ['NAMED', 'Left'], ['NAMED', 'Right'], False),
        ('class Left {}\nclass Right {}\n', 'Left', 'Right',
         ['NAMED', 'Left'], ['NAMED', 'Right'], False),
        ('class Parent {}\nclass Child: Parent {}\n', 'Child', 'Parent',
         ['NAMED', 'Child'], ['NAMED', 'Parent'], False),
        ('', 'String', 'String', ['STRING'], ['STRING'], True),
        ('class Parent {}\nclass Child: Parent {}\n', 'Parent', 'Child',
         ['NAMED', 'Parent'], ['NAMED', 'Child'], True),
        ('', 'String?', 'String', ['OPTIONAL', ['STRING']], ['STRING'], True),
        ('struct Parcel {}\n', 'Parcel?', 'Parcel',
         ['OPTIONAL', ['NAMED', 'Parcel']], ['NAMED', 'Parcel'], True),
    ]:
        source = prefix + f'func inspect(value: {value}) {{\n var target: {target}\n target = value\n}}\n'
        observed = f05_probe(source)
        root = (f05_clean(observed) if accepted else
                f11_reported_on(observed, source, ' target = value'))
        assert f05_type_meaning(f05_decl(root, 'target')['type']) == target_type
        f11_assignment(root, 'target', target_type, value_type)

    # Identical target names and assignment sites keep wording differences from
    # being caused only by a renamed subject or a different source position.
    # Cover ordinary mismatch and numeric conversion with independent controls.
    for target_type, initial, incompatible in [('Int', '0', 'String'),
                                               ('Double', '0.0', 'Int')]:
        messages = {}
        for reason, binding, value_type in [('mutation', 'let', target_type),
                                            ('mismatch', 'var', incompatible),
                                            ('accepted', 'var', target_type)]:
            source = (f'func inspect(value: {value_type}) {{\n'
                      f' {binding} target: {target_type} = {initial}\n'
                      ' target = value\n}\n')
            observed = f05_probe(source)
            if reason == 'accepted':
                f05_clean(observed)
            else:
                f11_reported_on(observed, source, ' target = value')
                messages[reason] = {e['message'] for e in observed['errors']
                                    if e['line'] == 3}
        assert messages['mutation'] != messages['mismatch'], messages


def test_extension_storage_and_legal_members(f06_probe):
    for member, accepted, computed, static, local in [
        ('var value: Int = 4', False, False, False, False),
        ('let value: Int = 4', False, False, False, False),
        ('var value: Int', False, False, False, False),
        ('var value: Int = 4 { didSet { } }', False, False, False, False),
        ('var value: Int { return 4 }', True, True, False, False),
        ('static var value: Int = 4', True, False, True, False),
        ('func update() { var value: Int = 4 }', True, False, False, True),
    ]:
        source = 'struct Box {}\nextension Box {\n ' + member + '\n}\n'
        observed = f06_probe(source)
        root = (f05_clean(observed) if accepted else
                f11_reported_on(observed, source, ' ' + member))
        extension = f02_child(root, 'AST_EXTENSION_DECL', 'Box')
        body = f02_child(extension, 'AST_BLOCK')
        if local:
            body = f02_child(f02_child(body, 'AST_FUNC_DECL', 'update'), 'AST_BLOCK')
        prop = f02_child(body, 'AST_LET_DECL' if member.startswith('let ') else 'AST_VAR_DECL', 'value')
        assert bool(prop['computed']) == computed
        assert bool(prop['static']) == static
        if computed:
            assert prop['getter_body'] is not None, prop


def test_duplicate_property_roles_and_method_coexistence(f06_probe):
    for modifier in ('', 'static '):
        source = ('struct Box {\n ' + modifier + 'var size: Int { return 2 }\n '
                  + modifier + 'var size: Int { return 3 }\n}\n')
        root = f11_reported_within(f06_probe(source), source,
                                   source.rstrip('\n'))
        body = f02_child(f02_child(root, 'AST_STRUCT_DECL', 'Box'), 'AST_BLOCK')
        properties = f02_children(body, 'AST_VAR_DECL')
        assert len(properties) == 2, body
        assert all(p['name'] == 'size' for p in properties)
        assert all(bool(p['static']) == bool(modifier) for p in properties)

        source = ('struct Box {\n ' + modifier + 'var size: Int { return 2 }\n '
                  + modifier + 'func size(value: Int) -> Int { return value }\n}\n')
        root = f05_clean(f06_probe(source))
        body = f02_child(f02_child(root, 'AST_STRUCT_DECL', 'Box'), 'AST_BLOCK')
        f02_child(body, 'AST_VAR_DECL', 'size')
        f02_child(body, 'AST_FUNC_DECL', 'size')

    for first, second in [('var', 'var'), ('let', 'var'), ('var', 'let')]:
        source = f'struct Box {{\n {first} size: Int = 2\n {second} size: Int = 3\n}}\n'
        region = source.rstrip('\n')
        root = f11_reported_within(f06_probe(source), source, region)
        body = f02_child(f02_child(root, 'AST_STRUCT_DECL', 'Box'), 'AST_BLOCK')
        assert len([n for n in body['children'] if n.get('name') == 'size']) == 2

    source = 'struct Box {\n var size: Int { return 2 }\n static var size: Int { return 3 }\n}\n'
    root = f05_clean(f06_probe(source))
    body = f02_child(f02_child(root, 'AST_STRUCT_DECL', 'Box'), 'AST_BLOCK')
    properties = f02_children(body, 'AST_VAR_DECL')
    assert len(properties) == 2, body
    assert all(p['name'] == 'size' for p in properties)
    assert {bool(p['static']) for p in properties} == {False, True}


def test_final_and_ordinary_class_inheritance(f06_probe):
    # Diagnoses of other FP-11 natures, each on line 2. A diagnostic that
    # identifies forbidden inheritance cannot repeat exactly the messages of
    # all of these; only inequality is checked, never the wording itself.
    other_natures = []
    for other in ['let frozen = 1\nfrozen = 2\n',
                  'struct Box {}\nextension Box { var value: Int = 4 }\n',
                  'let recursive = 1\nlet cycle = cycle\n',
                  'class Parent {}\nclass Parent {}\n']:
        errors = f06_probe(other)['errors']
        other_natures.append({e['message'] for e in errors if e['line'] == 2})
        assert other_natures[-1], (other, errors)
    for modifier, is_final in [('', False), ('final ', True), ('internal ', False), ('internal final ', True)]:
        source = modifier + 'class Parent {}\nclass Child: Parent {}\n'
        observed = f06_probe(source)
        root = (f11_reported_on(observed, source, 'class Child: Parent {}')
                if is_final else f05_clean(observed))
        if is_final:
            inheritance = {e['message'] for e in observed['errors'] if e['line'] == 2}
            assert all(inheritance != other for other in other_natures), (inheritance, other_natures)
        parent = f02_child(root, 'AST_CLASS_DECL', 'Parent')
        assert bool(parent['final']) == is_final
        child = f02_child(root, 'AST_CLASS_DECL', 'Child')
        inherited = f02_child(child, 'AST_CONFORMANCE')
        assert f02_child(inherited, 'AST_TYPE_IDENT')['token'] == 'Parent'


def test_private_type_exposure_and_internal_conformance(f05_probe, f06_probe):
    # Check result-type exposure and conformance visibility, including
    # accepted internal declarations as controls.
    for visibility in ('private', 'fileprivate'):
        for public in (False, True):
            function = ('public ' if public else '') + 'func expose() -> Secret { return Secret() }'
            source = visibility + ' struct Secret {}\n' + function + '\n'
            observed = f05_probe(source)
            root = (f11_reported_on(observed, source, function) if public else f05_clean(observed))
            declaration = f05_decl(root, 'expose', 'func_decl')
            assert f05_type_meaning(declaration['type'][2]) == ['NAMED', 'Secret']

    # The private type may be wrapped in any container of the result.
    for result, body, meaning in [
        ('Concealed?', 'nil', ['OPTIONAL', ['NAMED', 'Concealed']]),
        ('[Concealed]', '[]', ['ARRAY', ['NAMED', 'Concealed']]),
        ('[String: Concealed]', '[:]', ['DICT', ['STRING'], ['NAMED', 'Concealed']]),
    ]:
        for public in (False, True):
            line = ('public ' if public else '') + f'func optionalResult() -> {result} {{ return {body} }}'
            source = 'private class Concealed {}\n' + line + '\n'
            observed = f05_probe(source)
            root = (f11_reported_on(observed, source, line) if public else f05_clean(observed))
            declaration = f05_decl(root, 'optionalResult', 'func_decl')
            assert f05_type_meaning(declaration['type'][2]) == meaning

    for kind, node_kind in [('struct', 'AST_STRUCT_DECL'), ('class', 'AST_CLASS_DECL'), ('enum', 'AST_ENUM_DECL')]:
        for public in (False, True):
            declaration = ('public ' if public else '') + f'{kind} Box: Visible, Hidden {{}}'
            source = 'protocol Visible {}\nprivate protocol Hidden {}\n' + declaration + '\n'
            observed = f06_probe(source)
            root = (f11_reported_on(observed, source, declaration) if public else f05_clean(observed))
            f02_child(root, 'AST_PROTOCOL_DECL', 'Hidden')
            box = f02_child(root, node_kind, 'Box')
            assert bool(box['public']) == public
            conformances = f02_children(box, 'AST_CONFORMANCE')
            assert {n['token'] for c in conformances for n in c['children']} == {'Visible', 'Hidden'}


def test_direct_initialization_cycle_and_established_value(f05_probe):
    for binding, name, initializer in [('let', 'recursive', 'recursive'),
                                       ('let', 'pending', 'pending'),
                                       ('var', 'mutableCycle', 'mutableCycle'),
                                       ('let', 'wrappedCycle', 'wrappedCycle + 1')]:
        source = f'{binding} {name} = {initializer}\n'
        root = f11_reported_on(f05_probe(source), source, source.rstrip('\n'))
        declaration = f05_decl(root, name)
        assert len(declaration['children']) == 1, declaration
        assert any(n['kind'] == 'unresolved_decl_ref_expr' and n['token'] == name
                   for n in f05_walk(declaration))

    source = 'var value: Int = 8\nvalue = value\nlet copied = value\n'
    root = f05_clean(f05_probe(source))
    f05_initializer(root, 'value', ['INT'])
    f11_assignment(root, 'value', ['INT'], ['INT'])
    copied = f05_initializer(root, 'copied', ['INT'])
    assert copied['token'] == 'value'


def test_nil_coalescing_requires_optional_and_unwraps_result(f05_probe):
    for annotation, kind in [('Int', 'INT'), ('String', 'STRING')]:
        for optional in (False, True):
            source = (f'func inspect(value: {annotation}{"?" if optional else ""}, alternative: {annotation}) {{\n'
                      ' let result = value ?? alternative\n}\n')
            observed = f05_probe(source)
            root = (f05_clean(observed) if optional else
                    f11_reported_on(observed, source, ' let result = value ?? alternative'))
            declaration = f05_decl(root, 'result')
            expressions = [n for n in declaration['children'] if n['kind'] == 'binary_expr']
            assert len(expressions) == 1, declaration
            expression = expressions[0]
            assert expression['op'] == '??'
            left, right = expression['children']
            assert f05_type_meaning(left['type']) == (['OPTIONAL', [kind]] if optional else [kind])
            assert f05_type_meaning(right['type']) == [kind]
            if optional:
                f05_initializer(root, 'result', [kind])

    source = 'struct Parcel {}\nfunc inspect(value: Parcel) {\n let bad = value ?? Parcel()\n}\n'
    root = f11_reported_on(f05_probe(source), source, ' let bad = value ?? Parcel()')
    expression = f05_decl(root, 'bad')['children'][-1]
    assert expression['op'] == '??'
    assert f05_type_meaning(expression['children'][0]['type']) == ['NAMED', 'Parcel']
    source = 'let invalid = 5 ?? 3\n'
    root = f11_reported_on(f05_probe(source), source, source.rstrip('\n'))
    assert f05_decl(root, 'invalid')['children'][-1]['op'] == '??'
    source = 'func inspect(value: Double?) { let converted = value ?? 0 }'
    root = f05_clean(f05_probe(source))
    expression = f05_initializer(root, 'converted', ['DOUBLE'])
    assert expression['op'] == '??'
    assert f05_type_meaning(expression['children'][0]['type']) == ['OPTIONAL', ['DOUBLE']]
