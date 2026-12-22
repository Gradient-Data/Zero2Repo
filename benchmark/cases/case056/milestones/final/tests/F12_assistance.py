# feature: F12
import ast
import re
from _helpers import project, file_uri, source_position, position_offset, apply_text_edits
from F11_helpers import live_diagnostics, live_server
from F04_helpers import expression_type
from F12_helpers import completion, item, signature, signature_type, imported_references, parameter_label


def test_hover_types_documentation_and_unresolved_location():
    dep = '''class Parent:
    def check(self, value: str) -> bool:
        """Check the supplied label."""
        return True

def imported(value: bytes) -> float:
    """Convert the supplied payload."""
    return 1.0
'''
    stub = 'def stubbed(value: int) -> str:\n    """Format the supplied count."""\n    ...\n'
    text = '''from dep import Parent, imported
from api import stubbed
class Child(Parent): pass
local: list[int] = []
child = Child()
child.check("x")
imported(b"x")
stubbed(1)
unknown_symbol
'''
    with project({'main.py': text, 'dep.py': dep, 'api.pyi': stub}) as root, live_server([root]) as client:
        uri = file_uri(root/'main.py')
        client.open_document(uri, text)
        for marker, tokens, doc in [
            ('local:', ['list', 'int'], None),
            ('child.check', ['str', 'bool'], 'Check the supplied label.'),
            ('imported(b', ['bytes', 'float'], 'Convert the supplied payload.'),
            ('stubbed(1)', ['int', 'str'], 'Format the supplied count.'),
        ]:
            offset = len('child.') if marker == 'child.check' else 0
            position = source_position(text, marker, offset=offset)
            result = client.at('textDocument/hover', uri, position)
            assert result, marker
            value = result['contents']['value']
            for token in tokens:
                assert re.search(r'\b' + token + r'\b', value), result
            if doc:
                displays = [match[0] for line in value.splitlines()
                            if (match := re.search(r'\([^()]*\)\s*->\s*.+$', line))]
                assert len(displays) == 1, result
                assert expression_type(displays[0]) == expression_type(
                    f'(value: {tokens[0]}) -> {tokens[1]}'), result
                assert doc in value, result
            else:
                assert expression_type(value.splitlines()[0].split(': ', 1)[1]) == expression_type('list[int]'), result
            start = position_offset(text, result['range']['start'])
            end = position_offset(text, result['range']['end'])
            assert start <= position_offset(text, position) < end, result
        unresolved = client.at('textDocument/hover', uri, source_position(text, 'unknown_symbol'))
        if unresolved is not None:
            assert re.search(r'\bUnknown\b', unresolved['contents']['value']), unresolved
            assert 'unknown_symbol' in unresolved['contents']['value'], unresolved


def test_contextual_completions_cover_symbols_members_imports_literals_and_keys():
    prefix = '''from typing import Literal, TypedDict
from dep import exported as alias_export
class Base:
    inherited_value: int = 1
class Child(Base):
    own_value: str = "x"
obj = Child()
visible_name = 1
choice: Literal["red", "blue"]
class Config(TypedDict):
    host: str
    port: int
cfg: Config = {"host": "x", "port": 1}
'''
    with project({'dep.py': 'exported = 1\n'}) as root, live_server([root]) as client:
        uri = file_uri(root/'main.py')
        # Each request has one independent cursor context, rather than recovery
        # from several incomplete expressions in the same buffer.
        cases = [
            ('obj.', ['own_value', 'inherited_value'], 6),
            ('choice = "', ['"red"', '"blue"'], 21),
            ('cfg["', ['"host"', '"port"'], 21),
            ('import ', ['typing'], 9),
            ('', ['visible_name', 'alias_export'], 6),
        ]
        for version, (suffix, labels, kind) in enumerate(cases, 1):
            text = prefix + suffix
            if version == 1:
                client.open_document(uri, text)
            else:
                client.change_document(uri, text, version=version)
            entries = completion(client, uri, text, suffix or '\n', occurrence=0,
                                 position={'line': len(prefix.splitlines()), 'character': len(suffix)})
            if kind == 21:
                # Literal labels carry Python string syntax; quote style is free.
                literals = {ast.literal_eval(e['label']) for e in entries if e.get('kind') == 21}
                assert {ast.literal_eval(label) for label in labels} <= literals, entries
            else:
                for label in labels:
                    assert item(entries, label)['kind'] == kind, entries
            if not suffix:
                assert item(entries, 'class')['kind'] == 14
            if suffix == 'obj.':
                assert not any(e['label'] == 'visible_name' for e in entries)


def test_auto_import_toggle_and_ordinary_completion():
    text = 'supply_local = 1\nsup\n'
    with project({'main.py': text, 'provider.py': 'def supply_widget() -> int: return 1\n'}) as root:
        # Independent sessions keep everything except the option identical.
        for enabled in [True, False]:
            settings = {} if enabled else {'python': {'analysis': {'autoImportCompletions': False}}}
            with live_server([root], settings=settings) as client:
                dep_uri = file_uri(root/'provider.py')
                client.open_document(dep_uri, 'def supply_widget() -> int: return 1\n')
                live_diagnostics(client, dep_uri, version=1)
                uri = file_uri(root/'main.py')
                client.open_document(uri, text)
                entries = completion(client, uri, text, 'sup\n', end=True)
                assert item(entries, 'supply_local')['kind'] == 6
                suggestions = [e for e in entries if e['label'] == 'supply_widget']
                if enabled:
                    assert suggestions, entries
                    resolved = client.request('completionItem/resolve', suggestions[0])
                    edited = apply_text_edits(text, [resolved['textEdit']] + resolved.get('additionalTextEdits', []))
                    assert imported_references(ast.parse(edited), 'provider', 'supply_widget'), edited
                else:
                    assert suggestions == [], entries


def test_auto_import_edit_is_usable_and_reuses_existing_import():
    provider = 'def supply_widget() -> int: return 1\ndef supply_other() -> int: return 2\n'
    with project({'provider.py': provider}) as root, live_server([root]) as client:
        dep_uri = file_uri(root/'provider.py')
        client.open_document(dep_uri, provider)
        live_diagnostics(client, dep_uri, version=1)
        for index, prefix in enumerate(['', 'import provider as existing_provider\n']):
            text = prefix + 'result: int = supply_wid()\n'
            uri = file_uri(root/f'client{index}.py')
            client.open_document(uri, text)
            entries = completion(client, uri, text, 'supply_wid', end=True)
            selected = item(entries, 'supply_widget')
            resolved = client.request('completionItem/resolve', selected)
            assert resolved.get('textEdit'), resolved
            updated = apply_text_edits(text, [resolved['textEdit']] + resolved.get('additionalTextEdits', []))
            tree = ast.parse(updated)
            references = imported_references(tree, 'provider', 'supply_widget')
            calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
            assert any(any(node.func is ref for ref in references) for node in calls), updated
            if prefix:
                imports = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
                assert len(imports) == 1 and isinstance(imports[0], ast.Import), updated
                assert [(alias.name, alias.asname) for alias in imports[0].names] == [
                    ('provider', 'existing_provider')], updated
            client.change_document(uri, updated, version=2)
            assert not any(d['severity'] == 1 for d in live_diagnostics(client, uri, version=2)), updated


def test_signature_help_tracks_positional_keyword_and_special_parameters():
    prefix = '''def f(pos: int, /, normal: str, *, flag: bool = False) -> bytes:
    """Build a result.

    Args:
        pos: Count documentation.
        normal: Label documentation.
        flag: Switch documentation.
    """
    return b""
'''
    cases = [('f(', 'pos', 'Count documentation.'),
             ('f(1, ', 'normal', 'Label documentation.'),
             ('f(1, "x", flag=', 'flag', 'Switch documentation.'),
             ('f(1, flag=True, normal=', 'normal', 'Label documentation.')]
    with project() as root, live_server([root]) as client:
        for index, (call, parameter, doc) in enumerate(cases):
            text = prefix + call + ')\n'
            uri = file_uri(root/f'call{index}.py')
            client.open_document(uri, text)
            result = signature(client, uri, text, call, occurrence=1 if call == 'f(' else 0, end=True)
            assert result and result['signatures'], result
            selected_signature = result.get('activeSignature', 0)
            assert type(selected_signature) is int and 0 <= selected_signature < len(result['signatures']), result
            sig = result['signatures'][selected_signature]
            parameters = sig['parameters']
            active = sig.get('activeParameter', result.get('activeParameter'))
            assert type(active) is int and 0 <= active < len(parameters), result
            selected = parameters[active]
            label = parameter_label(sig, selected)
            assert re.match(r'\s*' + parameter + r'\s*:', label), result
            documentation = selected['documentation']
            value = documentation['value'] if isinstance(documentation, dict) else documentation
            assert doc in value, result
            annotation = label.partition(':')[2].partition('=')[0].strip()
            assert expression_type(annotation) == expression_type(
                {'pos': 'int', 'normal': 'str', 'flag': 'bool'}[parameter]), result
            result_type = re.search(r'->\s*(.+)$', sig['label'])
            assert result_type and expression_type(result_type[1]) == expression_type('bytes'), result


def test_signature_help_available_overloads_and_none_outside_call():
    text = '''from typing import overload
@overload
def parse(value: int) -> bytes: ...
@overload
def parse(value: str) -> bool: ...
def parse(value): ...
parse()
plain = 1
"unrelated("
'''
    with project({'main.py': text}) as root, live_server([root]) as client:
        uri = file_uri(root/'main.py')
        client.open_document(uri, text)
        result = signature(client, uri, text, 'parse(', occurrence=3, end=True)
        assert result and len(result['signatures']) == 2, result
        for sig in result['signatures']:
            assert isinstance(sig['parameters'], list) and len(sig['parameters']) == 1, sig
            label = parameter_label(sig, sig['parameters'][0])
            assert re.match(r'\s*value\s*:', label), sig
            assert signature_type(sig['label']) == expression_type(f"({label}) -> {sig['label'].rsplit('->', 1)[1].strip()}"), sig
        for argument, returns in [('int', 'bytes'), ('str', 'bool')]:
            assert any(signature_type(s['label']) == expression_type(f'(value: {argument}) -> {returns}')
                       for s in result['signatures']), result
        for marker in ['plain =', '"unrelated(']:
            outside = signature(client, uri, text, marker, end=True)
            assert outside is None or outside['signatures'] == [], outside
