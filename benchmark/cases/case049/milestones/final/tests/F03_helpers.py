# feature: F03
"""Initialization fixtures; Git independently observes generated state."""
from pathlib import Path

from _helpers import CLI, isolated_env, write_file, read_toml
from F01_helpers import policy_success


def initialization_cli(root, *, identity=True):
    root.mkdir(parents=True, exist_ok=True)
    home = root / 'home'
    env = isolated_env(home)
    # libgit2 reads HOME/.gitconfig; give command-line Git the same file.
    config = home / '.gitconfig'
    env['GIT_CONFIG_GLOBAL'] = str(config)
    if identity:
        write_file(config, '[user]\nname = Initialization Author\n'
                   'email = initialization@example.invalid\n'
                   '[commit]\ngpgSign = false\n')
    return CLI(Path('/app/target/release/vel'), cwd=root, env=env), env


def initialized_configuration(repo, env):
    """Read valid generated TOML and exercise it through its public consumer.

    No serialization snapshot: omitted settings may express defaults as well.
    """
    parsed = read_toml(repo / 'vel.toml')
    assert isinstance(parsed, dict)
    cli = CLI('/app/target/release/vel', cwd=repo, env=env)
    policy_success(cli('verify', 'chore: initialized configuration'))
    # A syntactically valid file can still install a restrictive policy.
    # Observe the promised defaults rather than snapshotting serialized TOML.
    for typ in ('feat', 'fix', 'build', 'ci', 'chore', 'docs', 'perf',
                'refactor', 'revert', 'style', 'test'):
        policy_success(cli('verify', f'{typ}(setup): initialized policy'))
    return (repo / 'vel.toml').read_bytes()
