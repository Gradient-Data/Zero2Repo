# feature: F13
from _helpers import project, file_uri, source_position
from F11_helpers import live_server, live_diagnostics
from F13_helpers import (navigation_server, navigation_point, range_contains,
                         expect_navigation, open_navigation_files)


def test_definition_and_type_definition_follow_resolved_symbols():
    dep = '''class Parcel:
    weight: int = 1

def deliver(package: Parcel) -> Parcel:
    return package
'''
    text = '''from dep import Parcel, deliver
parcel = Parcel()
result = deliver(parcel)
parcel.weight
missing_name
class Unrelated:
    weight: str = "heavy"
'''
    files = {'main.py': text, 'dep.py': dep}
    with project(files) as root, live_server([root]) as client:
        open_navigation_files(client, root, files)
        uri = file_uri(root/'main.py')
        point = lambda f, t, m, **kw: navigation_point(root, f, t, m, **kw)
        for marker, offset, destination in [
            ('Parcel,', 0, point('dep.py', dep, 'Parcel:')),
            ('deliver(parcel)', 0, point('dep.py', dep, 'deliver(')),
            ('parcel.weight', 7, point('dep.py', dep, 'weight:')),
            ('deliver(parcel)', 8, point('main.py', text, 'parcel =')),
        ]:
            expect_navigation(client.at('textDocument/definition', uri,
                source_position(text, marker, offset=offset)), [destination])
        dep_uri = file_uri(root/'dep.py')
        expect_navigation(client.at('textDocument/definition', dep_uri,
            source_position(dep, 'return package', offset=7)),
            [point('dep.py', dep, 'package:')])
        for marker in ['parcel.weight', 'result =']:
            expect_navigation(client.at('textDocument/typeDefinition', uri, source_position(text, marker)),
                              [point('dep.py', dep, 'Parcel:')])
        for method in ['textDocument/definition', 'textDocument/typeDefinition']:
            expect_navigation(client.at(method, uri, source_position(text, 'missing_name')), [])


def test_source_and_stub_definition_preferences():
    source = 'def process(value):\n    return value\n'
    stub = '\n\ndef process(value: int) -> int: ...\n'
    text = 'from api import process\nprocess(3)\n'
    files = {'api.py': source, 'api.pyi': stub, 'main.py': text}
    with project(files) as root, navigation_server(root) as client:
        open_navigation_files(client, root, files)
        uri = file_uri(root/'main.py')
        pos = source_position(text, 'process(3)')
        for method, filename, contents in [('textDocument/definition', 'api.py', source),
                                            ('textDocument/declaration', 'api.pyi', stub)]:
            expect_navigation(client.at(method, uri, pos),
                              [navigation_point(root, filename, contents, 'process(')])


def test_references_and_highlights_are_semantic_and_declaration_inclusive():
    dep = 'class Beacon:\n    pass\n'
    text = '''from dep import Beacon as Signal
first: "Signal" = Signal()
second = Signal()
class Other:
    Signal = 4
other = Other.Signal
'''
    consumer = 'from dep import Beacon\nthird: "Beacon" = Beacon()\n'
    unrelated = 'class Beacon: pass\nlocal = Beacon()\n'
    files = {'dep.py': dep, 'main.py': text, 'consumer.py': consumer, 'unrelated.py': unrelated}
    with project(files) as root, live_server([root]) as client:
        open_navigation_files(client, root, files)
        # Finish project analysis before asking for cross-document discovery.
        for name in files:
            live_diagnostics(client, file_uri(root/name), version=1)
        selected = source_position(dep, 'Beacon:')
        expected = [navigation_point(root, 'dep.py', dep, 'Beacon:')]
        for name, contents, markers in [
            ('main.py', text, ['Beacon as']),
            ('consumer.py', consumer, ['Beacon\n', 'Beacon"', 'Beacon()']),
        ]:
            for marker in markers:
                expected.append(navigation_point(root, name, contents, marker))
        alias_points = [navigation_point(root, 'main.py', text, marker, occurrence=occurrence)
                        for marker, occurrence in [('Signal\n', 0), ('Signal"', 0),
                                                   ('Signal()', 0), ('Signal()', 1)]]
        result = client.references(file_uri(root/'dep.py'), selected, include_declaration=True)
        expect_navigation(result, expected, optional=alias_points)
        uri = file_uri(root/'main.py')
        alias_refs = client.references(uri, source_position(text, 'Signal()'), include_declaration=True)
        expect_navigation(alias_refs, alias_points, optional=expected)
        highlights = client.at('textDocument/documentHighlight', uri, source_position(text, 'Signal()'))
        assert highlights is not None, highlights
        expect_navigation([{'uri': uri, 'range': h['range']} for h in highlights],
                          alias_points)


def test_document_symbols_expose_declarations_and_containment():
    text = '''top_level = 1
self = 9
class Engine:
    power = 2
    def start(self, speed: int):
        return self.power
    class Wheel:
        @classmethod
        def spin(cls):
            return 3

def build():
    return Engine()
'''
    with project({'main.py': text}) as root, navigation_server(root) as client:
        uri = file_uri(root/'main.py')
        client.open_document(uri, text)
        symbols = client.request('textDocument/documentSymbol', {'textDocument': {'uri': uri}})
        assert isinstance(symbols, list), symbols
        found = {}
        def visit(entries, parent=None, parent_span=None):
            for entry in entries:
                if 'location' in entry:
                    assert entry['location']['uri'] == uri, entry
                    span = entry['location']['range']
                    container = entry.get('containerName') or None
                else:
                    span = entry['selectionRange']
                    container = parent
                    assert range_contains(entry['range'], span['start']), entry
                if parent_span is not None:
                    assert range_contains(parent_span, span['start']), entry
                assert entry['name'] not in found, symbols
                found[entry['name']] = (container, span)
                visit(entry.get('children', []), entry['name'], entry.get('range'))
        visit(symbols)
        expected = {'top_level': None, 'self': None, 'Engine': None, 'power': 'Engine', 'start': 'Engine', 'speed': 'start',
                    'Wheel': 'Engine', 'spin': 'Wheel', 'build': None}
        assert set(found) == set(expected), symbols
        for name, parent in expected.items():
            assert found[name][0] == parent, symbols
            assert range_contains(found[name][1], source_position(text, name)), (name, symbols)


def test_workspace_symbols_match_subsequences_and_exclude_import_aliases():
    definitions = 'class NavigationBeacon: pass\nclass NextBridge: pass\nclass BeaconNavigation: pass\ndef navigate_route(): pass\n'
    consumer = 'from catalog import NavigationBeacon as NeedleBeacon\n'
    files = {'catalog.py': definitions, 'consumer.py': consumer}
    with project(files) as root, live_server([root]) as client:
        open_navigation_files(client, root, files)
        for name in files:
            live_diagnostics(client, file_uri(root/name), version=1)
        for query, names in [('nB', {'NavigationBeacon', 'NextBridge'}),
                             ('NaVr', {'navigate_route'}), ('Needle', set()), ('', set())]:
            results = client.request('workspace/symbol', {'query': query})
            if results is None:
                results = []  # LSP null is also an explicit successful no-result response.
            assert isinstance(results, list), results
            assert {s['name'] for s in results} == names, results
            for symbol in results:
                expect_navigation(symbol['location'], [navigation_point(root, 'catalog.py', definitions, symbol['name'])])


def test_call_hierarchy_tracks_actual_calls_and_resolved_aliases():
    dep = 'def pulse():\n    return 1\n'
    text = '''from dep import pulse as ping

def invoke():
    ping()
    ping()

def entry():
    invoke()

plain = 2
'''
    other = 'def pulse(): return 2\ndef unrelated():\n    pulse()\n'
    files = {'dep.py': dep, 'main.py': text, 'other.py': other}
    with project(files) as root, live_server([root]) as client:
        open_navigation_files(client, root, files)
        for name in files:
            live_diagnostics(client, file_uri(root/name), version=1)
        uri = file_uri(root/'main.py')
        prepare = lambda u, t, m: client.at('textDocument/prepareCallHierarchy', u, source_position(t, m))
        target = prepare(file_uri(root/'dep.py'), dep, 'pulse(')
        assert target, target
        expect_navigation([{'uri': x['uri'], 'range': x['selectionRange']} for x in target],
                          [navigation_point(root, 'dep.py', dep, 'pulse(')])
        alias_target = prepare(uri, text, 'ping()')
        assert alias_target, alias_target
        # The callable can be identified by its local alias declaration or by
        # its resolved declaration; incoming edges must be correct either way.
        expect_navigation([{'uri': x['uri'], 'range': x['selectionRange']} for x in alias_target],
                          [], optional=[navigation_point(root, 'main.py', text, 'ping\n'),
                                        navigation_point(root, 'dep.py', dep, 'pulse(')])
        incoming = client.request('callHierarchy/incomingCalls', {'item': alias_target[0]})
        assert incoming, incoming
        expect_navigation([{'uri': x['from']['uri'], 'range': x['from']['selectionRange']} for x in incoming],
                          [navigation_point(root, 'main.py', text, 'invoke(')])
        expect_navigation([{'uri': x['from']['uri'], 'range': r} for x in incoming for r in x['fromRanges']],
                          [navigation_point(root, 'main.py', text, 'ping()', occurrence=i) for i in range(2)])
        caller = prepare(uri, text, 'invoke(')
        assert caller, caller
        outgoing = client.request('callHierarchy/outgoingCalls', {'item': caller[0]})
        assert outgoing, outgoing
        expect_navigation([{'uri': x['to']['uri'], 'range': x['to']['selectionRange']} for x in outgoing],
                          [navigation_point(root, 'dep.py', dep, 'pulse(')])
        expect_navigation([{'uri': uri, 'range': r} for x in outgoing for r in x['fromRanges']],
                          [navigation_point(root, 'main.py', text, 'ping()', occurrence=i) for i in range(2)])
        # Also prove a different edge, rather than accepting a constant callee.
        entry = prepare(uri, text, 'entry(')
        assert entry, entry
        edges = client.request('callHierarchy/outgoingCalls', {'item': entry[0]})
        expect_navigation([{'uri': x['to']['uri'], 'range': x['to']['selectionRange']} for x in edges],
                          [navigation_point(root, 'main.py', text, 'invoke(')])
        expect_navigation([{'uri': uri, 'range': r} for x in edges for r in x['fromRanges']],
                          [navigation_point(root, 'main.py', text, 'invoke()', occurrence=1)])
        assert prepare(uri, text, 'plain =') in (None, []), 'non-callable hierarchy target'
