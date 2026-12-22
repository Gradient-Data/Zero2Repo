# feature: F08
"""Import-scoped type availability through single-file and module entries."""
from F05_helpers import f05_probe, f05_decl
from F08_helpers import (
    f08_probe, f08_vocabulary, f08_annotations, f08_observe,
    f08_assert_named, f08_assert_diagnostics,
)


def test_imports_resolve_recorded_types_through_both_entries(f08_probe):
    vocabulary = f08_vocabulary({
        'AtlasKit': [('S', 'MapPin'), ('P', 'MapReadable')],
        'HarborKit': [('C', 'BerthView')],
    })
    names = ['MapPin', 'MapReadable', 'BerthView']
    prefixes = [
        'import AtlasKit\nimport HarborKit\n',
        'import struct AtlasKit.MapPin\nimport class HarborKit.BerthView\n',
    ]
    # Both spellings must resolve the containing module, including its other
    # recorded names. Inputs use portable vocabulary data, no SDK or binary.
    for mode in ('single', 'module'):
        for prefix in prefixes:
            source, _ = f08_annotations(prefix, names)
            files = [('use.swift', source)]
            if mode == 'module':
                files.insert(0, ('local.swift', 'struct LocalMarker {}\n'))
            roots, errors = f08_observe(f08_probe, mode, files, vocabulary)
            assert errors == []
            f08_assert_named(roots[-1], names)
    vocabulary = f08_vocabulary({'CompleteKit': [
        ('S', f'Record{i}') for i in range(12)] + [('T', 'Renamed'), ('P', 'Readable'), ('E', 'Choice')]})
    names = [f'Record{i}' for i in range(12)] + ['Renamed', 'Readable', 'Choice']
    annotations, _ = f08_annotations('', names)
    for mode in ('single', 'module'):
        for declaration_kind, member in [('protocol', 'Readable'), ('enum', 'Choice'), ('typealias', 'Renamed'),
                                         ('func', 'helper'), ('var', 'setting'), ('let', 'constant')]:
            source = annotations + f'import {declaration_kind} CompleteKit.{member}\n'
            roots, errors = f08_observe(f08_probe, mode, [('later.swift', source)], vocabulary)
            assert errors == []
            f08_assert_named(roots[0], names)



def test_visibility_follows_imports_and_separate_external_scope(f08_probe, f05_probe):
    modules = {
        'AnchorKit': [('S', 'AnchorToken')],
        'HarborKit': [('C', 'BerthView')],
        'ArchiveKit': [('S', 'ArchiveStamp')],
        'SignalKit': [('E', 'SignalTone')],
    }
    vocabulary = f08_vocabulary(modules)
    names = ['AnchorToken', 'BerthView', 'ArchiveStamp', 'SignalTone']
    active = 'import AnchorKit\n'
    imports = 'import HarborKit\nimport ArchiveKit\nimport SignalKit\n'
    apparent_imports = (
        '// import HarborKit\n'
        '/* import ArchiveKit */\n'
        'let note = "import SignalKit"\n'
    )
    # Fresh analyses keep vocabulary and annotations fixed. The active module
    # supplies a positive result even while the other names remain undeclared.
    for mode in ('single', 'module'):
        for prefix, missing in (
            (active + imports, set()),
            (active, set(names[1:])),
            (active + apparent_imports, set(names[1:])),
            ('', set(names)),
        ):
            source, sites = f08_annotations(prefix, names)
            files = [('use.swift', source)]
            if mode == 'module':
                files.insert(0, ('local.swift', 'struct LocalMarker {}\n'))
            roots, errors = f08_observe(
                f08_probe, mode, files, vocabulary, diagnosed=bool(missing),
            )
            expected = [('use.swift', site) for site, name in sites.items() if name in missing]
            f08_assert_diagnostics(errors, expected, mode)
            f08_assert_named(roots[-1], names,
                             [i for i, name in enumerate(names) if name not in missing])
            # Error recovery types are deliberately not constrained. The
            # original has no planned D.code/D.subject carrier; see ledger.

    # The single-file external-name entry is separate: it has no vocabulary
    # argument. Supply only a subset so ignoring the list or disabling all
    # missing-name checks cannot satisfy this arm.
    source, sites = f08_annotations('', names)
    supplied = names[:2]
    observed = f05_probe(source, external=supplied)
    f08_assert_diagnostics(observed['errors'],
        [('use.swift', site) for site, name in sites.items() if name not in supplied], 'single')
    for index, name in enumerate(supplied):
        declaration = f05_decl(observed['root'], f'item{index}')
        assert declaration['type'] == ['NAMED', name]
        annotations = [child for child in declaration['children'] if child['kind'] == 'type_ident']
        assert len(annotations) == 1
        assert annotations[0]['type'] == ['NAMED', name]

    # A separate SDK vocabulary may broaden only the names it actually holds.
    # The import vocabulary and source are identical to the absent-import arm.
    source, sites = f08_annotations(active, names)
    files = [('local.swift', 'struct LocalMarker {}\n'), ('use.swift', source)]
    sdk = f08_vocabulary({'PlatformKit': [('C', 'BerthView')]})
    roots, errors = f08_observe(f08_probe, 'module', files, vocabulary,
                               sdk=sdk, diagnosed=True)
    f08_assert_diagnostics(errors,
        [('use.swift', site) for site, name in sites.items() if name in names[2:]], 'module')
    f08_assert_named(roots[-1], names, [0, 1])
    vocabulary = f08_vocabulary({'Visible': [('S', 'VisibleType')],
                                 'VisibleExtra': [('S', 'HiddenType')],
                                 'VisibleEx': []})
    for prefix in ('import Visible\n', 'import VisibleEx\n',
                   'import Visible\n/*\nimport VisibleExtra\n*/\n',
                   'import Visible\nlet text = """\nimport VisibleExtra\n"""\n'):
        names = ['VisibleType', 'HiddenType']
        source, sites = f08_annotations(prefix, names)
        missing = set(names) if prefix == 'import VisibleEx\n' else {'HiddenType'}
        for mode in ('single', 'module'):
            roots, errors = f08_observe(f08_probe, mode, [('use.swift', source)], vocabulary, diagnosed=True)
            f08_assert_diagnostics(errors, [('use.swift', site) for site, name in sites.items()
                                           if name in missing], mode)
            f08_assert_named(roots[0], names, [i for i, name in enumerate(names) if name not in missing])
    imported, _ = f08_annotations('import VisibleExtra\n', ['HiddenType'])
    absent, sites = f08_annotations('', ['HiddenType'])
    sequence = f08_probe('sequence', [('first.swift', imported), ('second.swift', absent)], vocabulary)
    assert len(sequence['results']) == 2
    from F07_helpers import f07_typed_root
    assert sequence['results'][0]['errors'] == []
    f08_assert_named(f07_typed_root(sequence['results'][0]), ['HiddenType'])
    f08_assert_diagnostics(sequence['results'][1]['errors'],
                           [('second.swift', site) for site in sites], 'single')


