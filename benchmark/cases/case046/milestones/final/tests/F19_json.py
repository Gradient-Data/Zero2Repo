# feature: F19
from F00_probes import run_probe
import copy
import json
from _helpers import run_cli, isolated_workspace, read_json
from F19_helpers import interchange_executable, assert_json_values


CLI = 'rust/target/debug/quorvella'


def test_nested_import_is_editable_and_exports_updated_values():
    original = {
        'nested': {'label': 'before Ω\n"quoted"', 'rows': [13, {'ok': True, 'nil': None}, ['🦀', False, -2.5]]},
        'emptyMap': {}, 'emptyList': [], 'emptyString': '', 'obsolete': 'remove me',
        'numbers': [-9223372036854775808, 18446744073709551615, 0, 6.125],
    }
    expected = copy.deepcopy(original)
    expected['nested']['label'] = 'edited Ω'
    expected['nested']['rows'] = [{'ok': True, 'nil': None}, 77, ['🦀', False, -2.5]]
    del expected['obsolete']
    expected['added'] = False
    with isolated_workspace() as directory:
        source, imported, edited = [directory / name for name in ['input.json', 'imported', 'edited']]
        source.write_text(json.dumps(original))
        # Exercise stdin/stdout and file access with the same semantic oracle.
        for file_mode in [False, True]:
            imported.unlink(missing_ok=True)
            command = [CLI, 'import', '--format', 'json']
            if file_mode:
                command += [str(source), '--out', str(imported)]
            result = run_cli(command, input=None if file_mode else source.read_bytes())
            assert result.returncode == 0, result.text('stderr')
            if not file_mode:
                imported.write_bytes(result.stdout)
            result = run_probe([str(interchange_executable()), 'edit', str(imported), str(source), str(edited)])
            assert result.returncode == 0, result.text('stderr')
            exported = directory / 'output.json'
            command = [CLI, 'export', '--format', 'json']
            if file_mode:
                command += [str(edited), '--out', str(exported)]
            result = run_cli(command, input=None if file_mode else edited.read_bytes())
            assert result.returncode == 0, result.text('stderr')
            assert_json_values(read_json(exported) if file_mode else result.json(), expected)


def test_json_import_refuses_malformed_and_nonobject_roots():
    valid = run_cli([CLI, 'import'], input='{"ready":true}')
    assert valid.returncode == 0, valid.text('stderr')
    exported = run_cli([CLI, 'export'], input=valid.stdout)
    assert exported.returncode == 0, exported.text('stderr')
    assert_json_values(exported.json(), {'ready': True})
    for invalid in ['{"unfinished":', '{"a":1,}', '[1,{"a":2}]', '"text"', '42', 'true', 'null']:
        result = run_cli([CLI, 'import', '--format', 'json'], input=invalid)
        assert result.returncode == 1, (invalid, result)
        # Rust main's error carrier is stderr; wording is not part of the rule.
        assert result.stderr.strip(), invalid


def test_current_state_projects_typed_values_and_one_visible_alternative():
    with isolated_workspace() as directory:
        artifact = directory / 'typed'
        result = run_probe([str(interchange_executable()), 'typed', str(artifact)])
        assert result.returncode == 0, result.text('stderr')
        observed = result.json()
        expected = {
            'replaced': 'current', 'choice': observed['winner'],
            'text': 'editable 🦀 Ω', 'string': 'scalar 🦀', 'counter': 7,
            'timestamp': -1700123456789, 'bytes': [0, 255, 31, 128, 7],
            'list': [[9, 0, 254], 1700123456789, -4],
        }
        assert_json_values(observed['projection'], expected)
        exported = run_cli([CLI, 'export', '--format', 'json', str(artifact)])
        assert exported.returncode == 0, exported.text('stderr')
        assert_json_values(exported.json(), expected)
