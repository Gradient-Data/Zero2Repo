# feature: F02
"""Repository observations through the public C API and F01's probe driver."""
from pathlib import Path
from F01_helpers import config_probe, check_config
from _helpers import git_fixture


def repository_probe(sdk, root, body, files=None):
    # Reuse F01's status, path and configuration observations verbatim.
    prelude = r'''
    git_repository *repo = NULL;
    git_reference *ref = NULL;
    git_repository_init_options opts = GIT_REPOSITORY_INIT_OPTIONS_INIT;
#define CLOSE() do { git_repository_free(repo); repo = NULL; } while (0)
#define STATE(label) do { \
    start(label); fputs(",\"status\":{\"return_code\":0,\"error\":null},\"path\":", stdout); \
    helper_json_string(git_repository_path(repo)); fputs(",\"workdir\":", stdout); \
    helper_json_string(git_repository_workdir(repo)); \
    printf(",\"bare\":%d,\"unborn\":%d,\"detached\":%d,\"shallow\":%d}", \
        git_repository_is_bare(repo), git_repository_head_unborn(repo), \
        git_repository_head_detached(repo), git_repository_is_shallow(repo)); \
} while (0)
#define REQUIRE(label, expr) do { int rc_ = (expr); CALL(label, rc_); if (rc_ < 0) goto done; } while (0)
'''
    return config_probe(sdk, root, prelude + body + '\ndone:\n git_reference_free(ref); CLOSE();\n', files)


def repository_location(row, gitdir, workdir):
    assert Path(row['path']).resolve() == Path(gitdir).resolve(), row
    if workdir is None:
        assert row['workdir'] is None, row
    else:
        assert Path(row['workdir']).resolve() == Path(workdir).resolve(), row
    assert row['bare'] == int(workdir is None), row


def fixture_repository(root, name='repo', *, branch='topic', commit=False, bare=False, extra=()):
    repo = root / name
    args = ['init', '--initial-branch=' + branch]
    if bare:
        args.append('--bare')
    git_fixture('git', [*args, *extra, str(repo)], root=root)
    if commit:
        (repo / 'content').write_text('independent fixture content\n')
        git_fixture('git', ['add', 'content'], root=root, repository=repo)
        git_fixture('git', ['commit', '-m', 'fixture'], root=root, repository=repo)
    return repo
