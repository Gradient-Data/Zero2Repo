# feature: F09
"""Supplementary SDK scope and referenced-name materialization."""
from collections import Counter

from F08_helpers import (
    f08_probe, f08_vocabulary, f08_annotations, f08_observe,
    f08_assert_named, f08_assert_diagnostics,
)
from F09_helpers import f09_materializer


def test_sdk_names_are_global_without_leaking_project_names(f08_probe):
    # FP-09.01: separate SDK modules are visible without importing either one.
    names = ['ProjectRecord', 'PlatformImage', 'PlatformClock', 'HiddenRecord']
    vocabulary = f08_vocabulary({
        'ActiveProject': [('S', names[0])],
        'HiddenProject': [('C', names[3])],
    })
    sdk = f08_vocabulary({
        'DrawingSDK': [('C', names[1])],
        'TimingSDK': [('S', names[2])],
    })
    # The first two analyses differ only in attachment; the next differs only
    # in the import of the remaining project module. Each has fresh state.
    for attached, prefix, missing in (
        ('', 'import ActiveProject\n', set(names[1:])),
        (sdk, 'import ActiveProject\n', {names[3]}),
        (sdk, 'import ActiveProject\nimport HiddenProject\n', set()),
    ):
        source, sites = f08_annotations(prefix, names)
        files = [('local.swift', 'struct LocalMarker {}\n'), ('use.swift', source)]
        roots, errors = f08_observe(
            f08_probe, 'module', files, vocabulary,
            sdk=attached, diagnosed=bool(missing),
        )
        f08_assert_named(roots[-1], names,
                         [i for i, name in enumerate(names) if name not in missing])
        f08_assert_diagnostics(
            errors, [('use.swift', site) for site, name in sites.items() if name in missing],
            'module',
        )
        # Recovery types are unspecified. Diagnostic classification D is not
        # available in the original; the ledger records that planned gap.
    sdk_names = ['SDKProtocol', 'SDKEnum', 'SDKActor', 'SDKAlias']
    sdk = f08_vocabulary({'SurfaceSDK': list(zip(('P', 'E', 'A', 'T'), sdk_names)) +
                         [('C', 'SDKSignature'), ('E', 'SDKOptional'), ('A', 'SDKArray')]})
    source, _ = f08_annotations('', sdk_names)
    source += ('func echo(_ value: SDKSignature) -> SDKSignature { return value }\n'
               'var optional: SDKOptional?\nvar array: [SDKArray]\n')
    from F02_helpers import f02_child
    for mode in ('module', 'module-late-sdk'):
        roots, errors = f08_observe(f08_probe, mode, [('sdk.swift', source)], '', sdk=sdk)
        assert errors == []
        f08_assert_named(roots[0], sdk_names)
        assert f02_child(roots[0], 'AST_VAR_DECL', 'optional')['type'] == ['OPTIONAL', ['NAMED', 'SDKOptional']]
        assert f02_child(roots[0], 'AST_VAR_DECL', 'array')['type'] == ['ARRAY', ['NAMED', 'SDKArray']]
        function = f02_child(roots[0], 'AST_FUNC_DECL', 'echo')
        assert f02_child(function, 'AST_PARAM')['type'] == ['NAMED', 'SDKSignature']
        assert f02_child(function, 'AST_TYPE_IDENT')['type'] == ['NAMED', 'SDKSignature']



def test_materialization_counts_unique_eligible_referenced_names(f09_materializer):
    # FP-09.02: byte length, not character count, decides eligibility.
    accepted = ['Q', 'RemoteBase', 'Readable', 'a' * 126, 'b' * 127, 'é' * 63 + 'Z', 'RemoteProtocol', 'LaterBase']
    rejected = ['c' * 128, 'é' * 64, '界' * 43]
    declared = ['Descendant', 'Parcel', 'Echo', 'ExistingName', 'LaterChild']
    vocabulary = (
        'arovocab 3\nmodule Surface 3\n'
        'C Descendant : RemoteBase ExistingName\n'
        'S Parcel : ' + ' '.join([name for name in accepted if name not in ('RemoteBase', 'RemoteProtocol', 'LaterBase')]
                                 + rejected + ['ExistingName']) + '\n'
        'E Echo : Readable RemoteBase\n'
        'module Elsewhere 2\nP ExistingName : RemoteProtocol\nC LaterChild : LaterBase\n'
    )
    observed = f09_materializer(vocabulary, "public struct AddedChild: AddedParent {}")
    assert Counter(observed['before']) == Counter(declared)
    assert observed['added'] == len(accepted)
    # Exact multisets establish actual additions, no duplicate existing names,
    # no duplicate references, and exclusion of overlong names. Module choice,
    # enumeration order and the kind assigned to synthesized names are free.
    expected = Counter(declared + accepted)
    assert Counter(observed['after']) == expected
    assert observed['repeated_added'] == 0
    assert Counter(observed['repeated']) == expected
    assert observed['interface_status'] == 1
    assert observed['later_added'] == 1
    assert Counter(observed['later']) == expected + Counter(['AddedChild', 'AddedParent'])


