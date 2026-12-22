# feature: F14
"""Property-wrapper outcomes observed through public source analysis.

Exposed typing is checked for annotated properties. Structured diagnostic
classification is not established by these source-attribution checks.
"""
from F02_helpers import f02_child
from F05_helpers import f05_clean, f05_decl, f05_initializer, f05_type_meaning
from F11_helpers import f11_reported_within
from F14_helpers import f14_probe, f14_wrapper


def test_wrapper_validation_and_exposed_types(f14_probe):
    source = ('@propertyWrapper struct Capsule<T> { var wrappedValue: T }\n'
              '@propertyWrapper struct Envelope<T> { var wrappedValue: T }\n'
              '@Capsule var count: Int = 7\n'
              '@Envelope var title: String = "ready"\n'
              '@Capsule var pending: Bool\n'
              'let countRead = count\n'
              'let titleRead = title\n'
              'let pendingRead = pending\n')
    observed = f14_probe(source)
    root = f05_clean(observed)
    for name, wrapper, expected in [
        ('count', 'Capsule', ['INT']),
        ('title', 'Envelope', ['STRING']),
        ('pending', 'Capsule', ['BOOL']),
    ]:
        metadata = f14_wrapper(observed, name)
        assert metadata['has_wrapper'] == 1, metadata
        assert metadata['wrapper'] == wrapper, metadata
        assert f05_type_meaning(f05_decl(root, name)['type']) == expected
        reference = f05_initializer(root, name + 'Read', expected)
        assert reference['kind'] == 'unresolved_decl_ref_expr', reference
        assert reference['token'] == name, reference
        assert f14_wrapper(observed, name + 'Read')['has_wrapper'] == 0

    # The member name alone changes; a plain structure needs no wrapped value.
    for annotation, member, accepted in [
        ('@propertyWrapper ', 'wrappedValue', True),
        ('@propertyWrapper ', 'otherValue', False),
        ('', 'otherValue', True),
    ]:
        line = annotation + 'struct Holder {'
        source = line + f'\n var {member}: Int\n}}\n'
        observed = f14_probe(source)
        root = (f05_clean(observed) if accepted else
                f11_reported_within(observed, source, source))
        holder = f05_decl(root, 'Holder', 'struct_decl')
        assert f05_type_meaning(f05_decl(holder, member)['type']) == ['INT']

    for members in ('', ' var unrelated: Int\n var another: Bool\n'):
        source = '@propertyWrapper struct Empty {\n' + members + '}\n'
        f11_reported_within(f14_probe(source), source, source)
    f05_clean(f14_probe('@propertyWrapper struct Backed { var storage: Int; var wrappedValue: Int { return storage } }\n'))
    # A constant wrapped-value property is still a wrapped-value property.
    source = ('@propertyWrapper struct Fixed { let wrappedValue: Int }\n'
              '@Fixed var constant: Int\nlet constantRead = constant\n')
    observed = f14_probe(source)
    root = f05_clean(observed)
    assert f14_wrapper(observed, 'constant')['wrapper'] == 'Fixed'
    f05_initializer(root, 'constantRead', ['INT'])
    source = ('@Capsule var later: Int = 7\n'
              '@propertyWrapper struct Capsule<T> { var wrappedValue: T }\n'
              '@available(*, deprecated) var ordinary: Int = 9\n')
    observed = f14_probe(source)
    root = f05_clean(observed)
    assert f14_wrapper(observed, 'later')['has_wrapper'] == 1
    assert f14_wrapper(observed, 'later')['wrapper'] == 'Capsule'
    assert f14_wrapper(observed, 'ordinary')['has_wrapper'] == 0
    assert f05_type_meaning(f05_decl(root, 'later')['type']) == ['INT']


def test_projected_reference_types(f14_probe):
    # Two distinct projection types reject a constant answer as well as copying
    # the exposed type. Removing only the projection supplies the negative arm.
    for value_type, value, exposed, projection_type, expression, projected in [
        ('Int', '7', ['INT'], 'Bool', 'true', ['BOOL']),
        ('String', '"ready"', ['STRING'], '[Int]', '[3, 8]', ['ARRAY', ['INT']]),
    ]:
        for has_projection in (True, False):
            member = (f' var projectedValue: {projection_type} {{ return {expression} }}\n'
                      if has_projection else '')
            source = ('@propertyWrapper struct Capsule<T> {\n'
                      ' var wrappedValue: T\n' + member + '}\n'
                      f'@Capsule var item: {value_type} = {value}\n'
                      'let valueRead = item\n'
                      'let projectionRead = $item\n')
            observed = f14_probe(source)
            # Missing projections have no additional diagnostic requirement.
            root = f05_clean(observed) if has_projection else observed['root']
            assert f05_type_meaning(f05_decl(root, 'item')['type']) == exposed
            ordinary = f05_initializer(root, 'valueRead', exposed)
            assert ordinary['token'] == 'item'
            declaration = f05_decl(root, 'projectionRead')
            reference = f02_child(declaration, 'unresolved_decl_ref_expr')
            assert reference['token'] == '$item'
            if has_projection:
                assert f05_type_meaning(reference['type']) == projected
                assert f05_type_meaning(declaration['type']) == projected
            else:
                # Recovery metadata is allowed; only the wrapped-value type is
                # forbidden as the projection's inferred result.
                for node in (declaration, reference):
                    meaning = (None if node['type'] is None else
                               f05_type_meaning(node['type']))
                    assert meaning != exposed, node

    source = ('@propertyWrapper struct Flagged<T> { var wrappedValue: T; var helper: Int; var projectedValue: Bool }\n'
              '@propertyWrapper struct Named<T> { var wrappedValue: T; let projectedValue: String }\n'
              '@propertyWrapper struct Plain { var wrappedValue: String; var unrelated: Bool }\n'
              '@Flagged var first: Int = 1\n'
              '@Named var second: Int\n'
              '@Plain var bare: Int = 2\n'
              'let firstRead = $first\nlet secondRead = $second\nlet bareRead = $bare\n'
              'func work() { @Flagged var local: Int = 3; let localRead = $local }\n')
    observed = f14_probe(source)
    root = observed['root']
    for name, expected in [('firstRead', ['BOOL']), ('secondRead', ['STRING']), ('localRead', ['BOOL'])]:
        f05_initializer(root, name, expected)
    missing = f05_decl(root, 'bareRead')
    reference = f02_child(missing, 'unresolved_decl_ref_expr')
    for node in (missing, reference):
        meaning = None if node['type'] is None else f05_type_meaning(node['type'])
        assert meaning not in (['INT'], ['STRING'], ['BOOL']), node
