# feature: F16
"""Stub artifacts observed independently through Python syntax trees."""
import ast
from F02_helpers import human_cli


def generate_stub(root, target, *, status=0):
    result = human_cli(root, '--createstub', target)
    assert result.returncode == status, result
    if status != 0:
        assert any(line.startswith('Error occurred when creating type stub:') and
                   line.removeprefix('Error occurred when creating type stub:').strip()
                   for line in result.stderr.splitlines()), result
    return result


def stub_tree(path):
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    # Drafts may contain docstrings and ellipses; real implementation statements
    # must not survive in function bodies.
    for node in ast.walk(tree):
        assert not isinstance(node, (ast.Try, ast.Raise)), ast.dump(node)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            assert all(isinstance(stmt, ast.Pass) or
                       (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
                        and (stmt.value.value is Ellipsis or isinstance(stmt.value.value, str)))
                       for stmt in node.body), ast.dump(node)
    return tree


def stub_named(tree, name, kind):
    matches = [node for node in tree.body if isinstance(node, kind) and node.name == name]
    assert len(matches) == 1, (name, ast.dump(tree))
    return matches[0]


def stub_annotation(node, expected):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        node = ast.parse(node.value, mode="eval").body
    assert ast.dump(node) == ast.dump(ast.parse(expected, mode='eval').body), ast.dump(node)
