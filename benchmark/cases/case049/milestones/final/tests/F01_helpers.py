# feature: F01
"""F01 fixtures and observations through the public command line."""
from pathlib import Path
from _helpers import (CLI, init_repo, fixture_commit, fixture_tag, write_config,
                      git, labeled_fields, markdown_blocks)


def policy_repo(path, config=None):
    launcher = Path('/app/target/release/vel')
    repo, env = init_repo(path / 'repo', home=path / 'home')
    files = {'payload': 'root'}
    if config is not None:
        write_config(repo / 'vel.toml', config)
        files['vel.toml'] = config
    fixture_commit(repo, 'chore: foundation', files=files, env=env)
    return repo, env, CLI(launcher, cwd=repo, env=env)


def policy_success(result):
    assert result.returncode == 0, result.diagnostics()
    return result


def policy_refusal(result):
    assert result.returncode != 0, result.diagnostics()
    assert result.stderr.strip(), result.diagnostics()


def policy_summary(result, typ, scope):
    policy_success(result)
    fields = labeled_fields(result, channel='stderr', labels=('\tType', '\tScope'))
    assert fields['\tType'] == (typ,), result.diagnostics()
    assert fields['\tScope'] == (scope,), result.diagnostics()


def policy_history(repo, env, cli, message, **kwargs):
    """Check one new message against an independently tagged compliant root."""
    fixture_tag(repo, '1.2.3', env=env)
    fixture_commit(repo, message, files={'payload': message}, env=env)
    return cli('check', '--from-latest-tag', **kwargs)


def policy_changelog(cli):
    result = policy_success(cli('changelog'))
    return markdown_blocks(result.stdout)
