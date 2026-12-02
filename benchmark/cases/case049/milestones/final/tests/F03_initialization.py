# feature: F03
import re

from _helpers import (CLI, init_repo, fixture_commit, write_file, git, head,
                      commit_object, tree_entries, index_entries, blob)
from F01_helpers import policy_success, policy_refusal
from F03_helpers import initialization_cli, initialized_configuration


def test_new_repository_current_and_selected_targets(tmp_path):
    for selected in (False, True):
        cli, env = initialization_cli(tmp_path / str(selected))
        if selected:
            repo = cli.cwd / 'selected target'
            args = ('init', str(repo))
        else:
            repo = cli.cwd
            args = ('init',)
        policy_success(cli(*args))
        assert git(repo, 'rev-parse', '--show-toplevel', env=env).stdout.strip() == str(repo)
        config = initialized_configuration(repo, env)
        commit = commit_object(repo, env=env)
        assert commit['parents'] == ()
        # The description is prose; only conventional chore structure is fixed.
        assert re.fullmatch(rb'chore(?:\([^\r\n()]+\))?!?: [^\r\n]+',
                            commit['message'].splitlines()[0])
        assert 'vel.toml' in tree_entries(repo, env=env)
        assert blob(repo, 'HEAD:vel.toml', env=env) == config


def test_existing_repository_stages_configuration_without_commit(tmp_path):
    for committed in (False, True):
        repo, env = init_repo(tmp_path / str(committed) / 'repo',
                              home=tmp_path / str(committed) / 'home')
        if committed:
            fixture_commit(repo, 'chore: existing history',
                           files={'tracked.txt': 'existing bytes'}, env=env)
        before = head(repo, env=env)
        # An unrelated index entry must not be required to disappear.
        write_file(repo / 'already-staged.txt', 'independent staged content')
        git(repo, 'add', 'already-staged.txt', env=env)
        cli = CLI('/app/target/release/vel', cwd=repo, env=env)
        policy_success(cli('init'))
        config = initialized_configuration(repo, env)
        assert head(repo, env=env) == before
        entries = {path: stage for path, mode, oid, stage in index_entries(repo, env=env)}
        assert entries['vel.toml'] == 0
        assert blob(repo, ':vel.toml', env=env) == config


def test_initialization_refuses_occupied_unwritable_and_identityless_targets(tmp_path):
    # A working baseline also proves the isolated author setup is usable.
    baseline, env = initialization_cli(tmp_path / 'baseline')
    policy_success(baseline('init'))
    assert commit_object(baseline.cwd, env=env)['parents'] == ()

    for existing in (False, True):
        cli, env = initialization_cli(tmp_path / f'occupied-{existing}')
        repo = cli.cwd / 'target'
        if existing:
            git(cli.cwd, 'init', str(repo), env=env)
        else:
            repo.mkdir()
        saved = b'# preserve caller configuration\nscopes = ["owned"]\n'
        write_file(repo / 'vel.toml', saved)
        policy_refusal(cli('init', str(repo)))
        assert (repo / 'vel.toml').read_bytes() == saved

    # Permission checks run as the harness's non-root judge user.
    cli, env = initialization_cli(tmp_path / 'permissions')
    blocked = cli.cwd / 'blocked'
    blocked.mkdir()
    blocked.chmod(0o555)
    try:
        policy_refusal(cli('init', str(blocked / 'cannot-create')))
    finally:
        blocked.chmod(0o755)
    repo, local_env = init_repo(cli.cwd / 'cannot-write', home=cli.cwd / 'local-home')
    repo.chmod(0o555)
    try:
        policy_refusal(CLI('/app/target/release/vel', cwd=repo, env=local_env)('init'))
    finally:
        repo.chmod(0o755)

    cli, env = initialization_cli(tmp_path / 'missing-identity', identity=False)
    policy_refusal(cli('init'))
    # Partial files are permitted; only completion of the commit is refused.
    assert head(cli.cwd, env=env) is None
