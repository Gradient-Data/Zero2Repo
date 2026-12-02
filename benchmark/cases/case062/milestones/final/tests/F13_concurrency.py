# feature: F13
"""Concurrency outcomes through public source analysis, without executing Swift.

The baseline has no structured diagnostic category carrier D. Rejections below
check reporting and source attribution; the missing category check is recorded
in the ledger rather than inferred from diagnostic prose.
"""
from F02_helpers import f02_child
from F05_helpers import (
    f05_probe, f05_clean, f05_decl, f05_initializer, f05_type_meaning,
)
from F11_helpers import f11_reported_on, f11_reported_within


def test_suspension_contexts(f05_probe):
    declaration = 'func operation() -> Int { return 3 }\n'
    line = ' let result = await operation()'
    # The same suspension is accepted only when its enclosing context permits it.
    for prefix, suffix, accepted in [
        ('func work() {\n', '}\n', False),
        ('', '', False),
        ('func work() async {\n', '}\n', True),
        ('func work() {\n let task = {\n', ' }\n}\n', True),
    ]:
        source = declaration + prefix + line + '\n' + suffix
        observed = f05_probe(source)
        root = (f05_clean(observed) if accepted else
                f11_reported_on(observed, source, line))
        result = f05_decl(root, 'result')
        suspension = f02_child(result, 'await_expr')
        call = f02_child(suspension, 'call_expr')
        callee = f02_child(call, 'unresolved_decl_ref_expr')
        assert callee['token'] == 'operation'
        if accepted:
            f05_initializer(root, 'result', ['INT'])

    # The rule covers every suspension expression, not only initializers:
    # a discarded result, a bare statement and a returned value.
    for statement, synchronous, asynchronous in [
        (' _ = await operation()', 'func work() {', 'func work() async {'),
        (' await operation()', 'func work() {', 'func work() async {'),
        (' return await operation()', 'func work() -> Int {', 'func work() async -> Int {'),
    ]:
        for header, accepted in [(synchronous, False), (asynchronous, True)]:
            source = declaration + header + '\n' + statement + '\n}\n'
            observed = f05_probe(source)
            if accepted:
                f05_clean(observed)
            else:
                f11_reported_on(observed, source, statement)

    # Removing the suspension alone restores the ordinary synchronous path.
    source = declaration + 'func work() {\n let result = operation()\n}\n'
    root = f05_clean(f05_probe(source))
    f05_initializer(root, 'result', ['INT'])

    # Context belongs to the immediate function and must be restored after a closure.
    for body in [
        'func other() async {}\nfunc work() {\n let result = await operation()\n}\n',
        'func other() async {}\n let result = await operation()\n',
        'func outer() async {\n func work() {\n let result = await operation()\n }\n}\n',
        'func work() {\n let task = { await operation() }\n let result = await operation()\n}\n',
    ]:
        source = declaration + body
        root = f11_reported_on(f05_probe(source), source, line)
        f02_child(f05_decl(root, 'result'), 'await_expr')


def test_actor_and_main_actor_member_access(f05_probe):
    # Each rejection below identifies its nature (FP-06.01). An isolation
    # diagnostic therefore cannot carry exactly the messages of a misplaced
    # suspension or a non-sendable capture; only inequality is checked.
    natures = {}
    for nature, source, line in [
        ('suspension', 'func operation() -> Int { return 3 }\nfunc work() {\n let result = await operation()\n}\n', 3),
        ('isolation', 'actor Counter { var count: Int { return 4 } }\nfunc read(_ value: Counter) {\n let result = value.count\n}\n', 3),
        ('capture', 'class Payload {}\nlet value = Payload()\nlet task = { @Sendable in let captured = value }\n', 3),
    ]:
        natures[nature] = {e['message'] for e in f05_probe(source)['errors'] if e['line'] == line}
        assert natures[nature], (nature, source)
    assert natures['isolation'] != natures['suspension'], natures
    assert natures['isolation'] != natures['capture'], natures
    assert natures['suspension'] != natures['capture'], natures
    for nominal in ('actor Counter', '@MainActor class Counter'):
        cases = [
            ('', '', '', False),
            ('', ' async', 'await ', True),
            ('nonisolated ', '', '', True),
        ]
        if nominal == 'actor Counter':
            # Async alone does not authorize an unawaited actor access.
            cases.append(('', ' async', '', False))
        for member_modifier, effect, suspension, accepted in cases:
            source = (f'{nominal} {{ {member_modifier}var count: Int {{ return 4 }} }}\n'
                      f'func read(_ value: Counter){effect} {{\n'
                      f' let result = {suspension}value.count\n'
                      '}\n')
            line = f' let result = {suspension}value.count'
            observed = f05_probe(source)
            root = (f05_clean(observed) if accepted else
                    f11_reported_on(observed, source, line))
            result = f05_decl(root, 'result')
            parent = f02_child(result, 'await_expr') if suspension else result
            access = f02_child(parent, 'unresolved_dot_expr')
            assert access['name'] == 'count'
            base = f02_child(access, 'unresolved_decl_ref_expr')
            assert base['token'] == 'value'
            assert f05_type_meaning(base['type']) == ['NAMED', 'Counter']
            if accepted:
                f05_initializer(root, 'result', ['INT'])

    # An access nested anywhere inside the awaited expression is awaited.
    for nominal in ('actor Counter', '@MainActor class Counter'):
        for expression in ('await use(value.count)', 'await (value.count)'):
            source = (f'{nominal} {{ var count: Int {{ return 4 }} }}\n'
                      'func use(_ number: Int) -> Int { return number }\n'
                      'func read(_ value: Counter) async {\n'
                      f' let result = {expression}\n}}\n')
            root = f05_clean(f05_probe(source))
            f05_initializer(root, 'result', ['INT'])
        source = (f'{nominal} {{ var count: Int {{ return 4 }} }}\n'
                  'func use(_ number: Int) -> Int { return number }\n'
                  'func read(_ value: Counter) {\n let result = use(value.count)\n}\n')
        f11_reported_on(f05_probe(source), source, ' let result = use(value.count)')

    # Adding only the caller's main-actor annotation permits the same access.
    for annotation, accepted in [('', False), ('@MainActor ', True)]:
        source = ('@MainActor class Screen { var title: String = "ready" }\n'
                  f'{annotation}func read(_ value: Screen) {{\n'
                  ' let result = value.title\n'
                  '}\n')
        observed = f05_probe(source)
        root = (f05_clean(observed) if accepted else
                f11_reported_on(observed, source, ' let result = value.title'))
        access = f02_child(f05_decl(root, 'result'), 'unresolved_dot_expr')
        assert access['name'] == 'title'
        assert f02_child(access, 'unresolved_decl_ref_expr')['token'] == 'value'
        if accepted:
            f05_initializer(root, 'result', ['STRING'])

    # Method isolation and top-level access use the same member rule as properties.
    for nominal in ('actor Counter', '@MainActor class Counter'):
        source = (f'{nominal} {{ func count() -> Int {{ return 4 }} }}\n'
                  'func read(_ value: Counter) {\n let result = value.count()\n}\n')
        f11_reported_on(f05_probe(source), source, ' let result = value.count()')
    for body in [
        'let value = Counter()\nlet result = value.count\n',
        'func read(_ value: Counter) async {\n let other = await operation()\nlet result = value.count\n}\n',
    ]:
        source = ('actor Counter { var count: Int { return 4 } }\n'
                  'func operation() -> Int { return 3 }\n' + body)
        f11_reported_on(f05_probe(source), source, 'let result = value.count')


def test_sendable_closure_captures(f05_probe):
    declarations = [
        ('class Payload { var number: Int = 0 }\n'
         'let value = Payload()\n', False),
        ('struct Payload { var number: Int; var title: String }\n'
         'let value = Payload(number: 4, title: "item")\n', True),
        # The restriction concerns classes with no sendable conformance only.
        ('final class Payload: Sendable {\n let number: Int = 4\n let title: String = "item"\n}\n'
         'let value = Payload()\n', True),
    ]
    for prefix, safe in declarations:
        # The plain-closure arm changes only the sendable annotation.
        for annotation in ('@Sendable in ', ''):
            line = f'let task = {{ {annotation}let captured = value }}'
            source = prefix + line + '\n'
            observed = f05_probe(source)
            accepted = safe or not annotation
            root = (f05_clean(observed) if accepted else
                    f11_reported_on(observed, source, line))
            closure = f02_child(f05_decl(root, 'task'), 'closure_expr')
            captured = f05_initializer(closure, 'captured', ['NAMED', 'Payload'])
            assert captured['kind'] == 'unresolved_decl_ref_expr'
            assert captured['token'] == 'value'
            assert f05_type_meaning(f05_decl(root, 'value')['type']) == ['NAMED', 'Payload']
            if safe:
                assert f05_type_meaning(f05_decl(root, 'number')['type']) == ['INT']
                assert f05_type_meaning(f05_decl(root, 'title')['type']) == ['STRING']

    for local in (False, True):
        prefix = 'class Payload {}\n'
        if local:
            prefix += 'func work() {\n'
        prefix += 'let safe = 1\nlet value = Payload()\n'
        line = 'let task = { @Sendable in let first = safe; let captured = value }'
        source = prefix + line + '\n' + ('}\n' if local else '')
        root = f11_reported_on(f05_probe(source), source, line)
        f05_initializer(root, 'captured', ['NAMED', 'Payload'])
        # The same two captures are permitted without the annotation.
        f05_clean(f05_probe(source.replace('@Sendable in ', '')))


def test_sendable_class_storage(f05_probe):
    # Only explicit sendable conformance imposes this storage restriction.
    for conformance in ('', ': Sendable'):
        line = f'class Container{conformance} {{'
        source = ('class Payload {}\n' + line + '\n'
                  ' var value: Payload = Payload()\n}\n')
        observed = f05_probe(source)
        root = (f11_reported_within(observed, source, source[source.index(line):]) if conformance else
                f05_clean(observed))
        container = f05_decl(root, 'Container', 'class_decl')
        stored = f05_decl(container, 'value')
        assert f05_type_meaning(stored['type']) == ['NAMED', 'Payload']
        assert f02_child(stored, 'type_ident')['token'] == 'Payload'

    source = 'class Container<Element>: Sendable {\n var value: Element\n}\n'
    root = f05_clean(f05_probe(source))
    stored = f05_decl(f05_decl(root, 'Container', 'class_decl'), 'value')
    assert f02_child(stored, 'type_ident')['token'] == 'Element'
    assert f05_type_meaning(stored['type']) == ['GENERIC_PARAM', 'Element']

    for header, field in [
        ('class Container: Sendable', 'var value: Payload = Payload()'),
        ('class Container: Sendable', 'let value: Payload = Payload()'),
        ('class Container<Element>: Sendable', 'var value: Payload = Payload()'),
    ]:
        region = header + ' {\n var safe: Int = 3\n ' + field + '\n}\n'
        source = 'class Payload {}\n' + region
        root = f11_reported_within(f05_probe(source), source, region)
        assert f05_type_meaning(f05_decl(root, 'value')['type']) == ['NAMED', 'Payload']
