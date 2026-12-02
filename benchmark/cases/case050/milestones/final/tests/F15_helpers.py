# feature: F15
"""Embedding fixtures and observations through the public export command."""
from F06_helpers import assert_package_rejected, run_package_cli
from F07_helpers import make_module
from F09_helpers import assert_data_meaning, json_documents


def embedding_source(body, *, authorized=True, imports=""):
    return ('@extern(embed)\n' if authorized else '') + 'package lib\n' + imports + '\n' + body + '\n'


def embedding_module(directory, body, files=None, *, authorized=True, imports=""):
    return make_module(directory, "embedding.test@v0", files={
        **(files or {}), "main.velnora": embedding_source(body, authorized=authorized, imports=imports),
    })


def embedding_value(directory, expected, *options):
    result = run_package_cli(directory, "export", *options)
    assert result.returncode == 0, result.stderr.decode()
    values = json_documents(result.stdout)
    assert len(values) == 1, result
    assert_data_meaning(values[0], expected)


def embedding_rejected(directory):
    result = run_package_cli(directory, "export")
    assert_package_rejected(result)
    return result
