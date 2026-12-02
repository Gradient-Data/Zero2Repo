# feature: F16
import ast
import errno
from _helpers import project, write_files, write_json, file_uri
from F01_helpers import config_report, config_expect
from F02_helpers import diagnostic_at
from F03_helpers import SITE, VENV
from F11_helpers import live_server, live_diagnostics, live_rule
from F15_helpers import module_import_bindings
from F16_helpers import generate_stub, stub_tree, stub_named, stub_annotation


API = '''level: int = 7
class Meter:
    name: str = "runtime"
    width: int
    def __init__(self, width: int) -> None:
        self.width: int = width
    def render(self, prefix: str) -> str:
        print("implementation-only")
        return prefix + self.name

def scale(value: int, factor: float = 2.0) -> float:
    print("implementation-only")
    return value * factor
'''


def test_usable_declaration_only_stubs():
    with project({SITE + '/measurelib.py': API, 'main.py': ''}) as root:
        write_json(root / 'velnoraconfig.json', {**VENV, 'include': ['main.py'], 'pythonVersion': '3.13'})
        generate_stub(root, 'measurelib')
        tree = stub_tree(root / 'typings/measurelib/__init__.pyi')
        stub_named(tree, 'scale', ast.FunctionDef)
        cls = stub_named(tree, 'Meter', ast.ClassDef)
        stub_named(cls, 'render', ast.FunctionDef)
        assert any(isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
                   and n.target.id == 'level' for n in tree.body)
        assert any(isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
                   and n.target.id == 'width' for n in cls.body), ast.dump(cls)
        # Remove the implementation: subsequent analysis can only use the artifact.
        (root / SITE / 'measurelib.py').unlink()
        write_files(root, {'main.py': 'from measurelib import Meter, scale, level\nm = Meter(3)\nreveal_type(m.width)\nreveal_type(m.render("x"))\nreveal_type(scale(level))\nscale("bad")\n'})
        report = config_report(root, status=1)
        config_expect(report, root, {'main.py': ['int', 'str', 'float']})
        diagnostic_at(report, root, 'main.py', 'reportArgumentType', line=5)


def test_missing_stub_action_generates_artifact():
    source = 'import actionlib\nunknown_name\n'
    with project({SITE + '/actionlib/__init__.py': 'def greet(name: str) -> str:\n    return "Hi " + name\n',
                  'main.py': source}) as root:
        write_json(root / 'velnoraconfig.json', {**VENV, 'reportMissingTypeStubs': 'warning', 'stubPath': 'drafts'})
        with live_server([root]) as client:
            uri = file_uri(root / 'main.py')
            client.open_document(uri, source)
            diagnostics = live_diagnostics(client, uri, version=1, accept=lambda ds:
                any(d.get('code') == 'reportMissingTypeStubs' for d in ds) and
                any(d.get('code') == 'reportUndefinedVariable' for d in ds))
            missing = live_rule(diagnostics, 'reportMissingTypeStubs', severity=2)[0]
            unrelated = live_rule(diagnostics, 'reportUndefinedVariable')[0]
            def actions(diagnostic):
                result = client.request('textDocument/codeAction', {'textDocument': {'uri': uri},
                    'range': diagnostic['range'], 'context': {'diagnostics': [diagnostic]}})
                assert isinstance(result, list), result
                return [a for a in result if a.get('command', {}).get('command') == 'velnora.createtypestub']
            offered = actions(missing)
            assert len(offered) == 1, offered
            assert not actions(unrelated)
            action = offered[0]
            assert action['kind'] == 'quickfix', action
            assert action['command']['arguments'] == [file_uri(root), 'actionlib', uri], action
            client.handlers['window/showMessageRequest'] = lambda params: None
            cursor = len(client.server_requests)
            client.execute_command(action['command']['command'], action['command']['arguments'])
            _, message = client.wait_server_request('window/showMessageRequest', after=cursor)
            assert message['params']['type'] == 3, message
            tree = stub_tree(root / 'drafts/actionlib/__init__.pyi')
            greet = stub_named(tree, 'greet', ast.FunctionDef)
            stub_annotation(greet.args.args[0].annotation, 'str')
            stub_annotation(greet.returns, 'str')


def test_environment_destination_and_package_expansion():
    files = {'main.py': '', 'alternate/solo.py': 'selected: str = "yes"\n',
             'wrong/solo.py': 'wrong: int = 1\n',
             'alternate/tree/__init__.py': '', 'alternate/tree/top.py': 'top: int = 1\n',
             'alternate/tree/branch/__init__.py': '',
             'alternate/tree/branch/leaf.py': 'leaf: str = "leaf"\n',
             'alternate/tree/branch/deep/__init__.py': '',
             'alternate/tree/branch/deep/core.py': 'core: bool = True\n',
             'alternate/other/__init__.py': 'unrelated: int = 1\n'}
    for target in ('solo', 'tree', 'tree.branch'):
        with project(files) as root:
            write_json(root / 'velnoraconfig.json', {'include': ['main.py'], 'extraPaths': ['wrong'],
                'executionEnvironments': [{'root': '.', 'extraPaths': ['alternate']}], 'stubPath': 'custom/drafts'})
            generate_stub(root, target)
            dest = root / 'custom/drafts'
            if target == 'solo':
                assert {str(p.relative_to(dest)) for p in dest.rglob('*.pyi')} == {'solo/__init__.pyi'}
                tree = stub_tree(dest / 'solo/__init__.pyi')
                assert any(isinstance(n, ast.AnnAssign) and n.target.id == 'selected' for n in tree.body), ast.dump(tree)
            else:
                expected = ['tree/branch/__init__.pyi', 'tree/branch/leaf.pyi',
                            'tree/branch/deep/__init__.pyi', 'tree/branch/deep/core.pyi']
                expected += ['tree/__init__.pyi', 'tree/top.pyi']
                for name in expected:
                    stub_tree(dest / name)
                # File creation alone does not establish package traversal. Each
                # nonempty descendant must carry its own typed declarations.
                for filename, symbol, annotation in [('tree/top.pyi', 'top', 'int'),
                        ('tree/branch/leaf.pyi', 'leaf', 'str'),
                        ('tree/branch/deep/core.pyi', 'core', 'bool')]:
                    tree = stub_tree(dest / filename)
                    declarations = [n for n in tree.body if isinstance(n, ast.AnnAssign)
                                    and isinstance(n.target, ast.Name) and n.target.id == symbol]
                    assert len(declarations) == 1, ast.dump(tree)
                    stub_annotation(declarations[0].annotation, annotation)
                assert not (dest / 'other').exists()
                # Nested targets include the containing concrete package.
            assert not (root / 'typings').exists()


def test_signature_import_and_exception_preservation():
    source = '''import os
from typing import Iterable

def collect(first: int, /, values: Iterable[str], limit: int = 4, *, enabled: bool = True) -> list[str]:
    try:
        print(os.getcwd())
        return list(values)[:limit]
    except Exception:
        raise RuntimeError("implementation")
'''
    with project({'libs/siglib/__init__.py': 'from .core import collect\nfrom . import extra\n',
                  'libs/siglib/core.py': source, 'libs/siglib/extra.py': 'flag: bool = True\n',
                  'main.py': ''}) as root:
        write_json(root / 'velnoraconfig.json', {'include': ['main.py'], 'extraPaths': ['libs']})
        generate_stub(root, 'siglib')
        tree = stub_tree(root / 'typings/siglib/core.pyi')
        fn = stub_named(tree, 'collect', ast.FunctionDef)
        assert [a.arg for a in fn.args.posonlyargs] == ['first']
        assert [a.arg for a in fn.args.args] == ['values', 'limit']
        assert [a.arg for a in fn.args.kwonlyargs] == ['enabled']
        for arg, annotation in zip(fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs,
                                   ['int', 'Iterable[str]', 'int', 'bool']):
            stub_annotation(arg.annotation, annotation)
        stub_annotation(fn.returns, 'list[str]')
        assert len(fn.args.defaults) == 1 and fn.args.kw_defaults[0] is not None
        bindings = module_import_bindings(ast.unparse(tree))
        assert ('from', 0, 'typing', 'Iterable', None) in bindings
        assert not any(b[0] == 'import' and b[1] == 'os' for b in bindings)
        init = stub_tree(root / 'typings/siglib/__init__.pyi')
        retained = module_import_bindings(ast.unparse(init))
        assert any(b[:4] == ('from', 1, 'core', 'collect') for b in retained), retained
        assert any(b[:4] == ('from', 1, None, 'extra') for b in retained), retained
        write_files(root, {'main.py': 'from siglib.core import collect\nreveal_type(collect(1, ["a"]))\ncollect(first=1, values=["a"])\ncollect(1, ["a"], enabled="bad")\n'})
        report = config_report(root, status=1)
        config_expect(report, root, {'main.py': ['list[str]']})
        diagnostic_at(report, root, 'main.py', 'reportCallIssue', line=2)
        diagnostic_at(report, root, 'main.py', 'reportArgumentType', line=3)


def test_unresolved_target_failure():
    with project({'available.py': 'value: int = 1\n'}) as root:
        generate_stub(root, 'available')
        baseline = stub_tree(root / 'typings/available/__init__.pyi')
        assert any(isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
                   and n.target.id == 'value' for n in baseline.body), ast.dump(baseline)
        generate_stub(root, 'absent_target_for_draft', status=2)


def test_unwritable_destination_failure():
    with project({'available.py': 'value: int = 1\n'}) as root:
        generate_stub(root, 'available')
        baseline = stub_tree(root / 'typings/available/__init__.pyi')
        assert any(isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
                   and n.target.id == 'value' for n in baseline.body), ast.dump(baseline)
        locked = root / 'locked'
        locked.mkdir()
        locked.chmod(0o555)
        try:
            try:
                (locked / 'independent-probe').write_text('probe')
            except OSError as error:
                assert error.errno in (errno.EACCES, errno.EROFS), error
            else:
                raise AssertionError('Destination must be independently unwritable as judge user')
            write_json(root / 'velnoraconfig.json', {'stubPath': 'locked'})
            generate_stub(root, 'available', status=2)
        finally:
            locked.chmod(0o755)
