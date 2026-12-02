# feature: F19
from F06_helpers import assert_package_rejected, write_package_files
from _helpers import candidate_cli, run_process


def workflow(root, body, name="run", stdin=None, env=None):
    write_package_files(root, {
        "velnora.mod/module.velnora": 'module: "example.org/workflow"\nlanguage: version: "v0.9.0"\n',
        "task_tool.velnora": 'package task\n' + body,
    })
    return run_process([candidate_cli(), "cmd", name], cwd=root, stdin=stdin, env=env)


def rejected(result):
    assert_package_rejected(result)
