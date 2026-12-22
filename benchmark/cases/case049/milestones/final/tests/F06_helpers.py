# feature: F06
"""Package attribution fixtures and public changelog observations."""
import json
from _helpers import CLI, init_repo, fixture_commit, write_config, write_file
from F01_helpers import policy_success


def attribution_repo(path, packages, *, root_files=None):
    repo, env = init_repo(path / 'repo', home=path / 'home')
    template = write_file(path / 'identities.tera', '{{ commits | json_encode | safe }}')
    config = '[changelog]\ntemplate = ' + json.dumps(str(template)) + '\n'
    config += 'package_template = ' + json.dumps(str(template)) + '\n'
    for name, package in packages.items():
        config += f'\n[monorepo.packages.{name}]\n'
        for key, value in package.items():
            config += f'{key} = {json.dumps(value)}\n'
        config += f'changelog_path = "reports/{name}.json"\n'
        (repo / package['path']).mkdir(parents=True, exist_ok=True)
    write_config(repo / 'vel.toml', config)
    # Configuration is fixture infrastructure, not a changed-path signal.
    write_file(repo / '.git/info/exclude', 'vel.toml\n')
    root = fixture_commit(repo, 'feat: foundation',
                          files=root_files or {'setup.txt': 'foundation'}, env=env)
    return repo, env, CLI('/app/target/release/vel', cwd=repo, env=env), root


def attributed_ids(text):
    """Read full identities from the caller-selected JSON template output."""
    records = json.loads(text)
    assert isinstance(records, list), records
    return {record['id'] for record in records}


def package_release_ids(repo, cli, name):
    (repo / 'reports').mkdir(exist_ok=True)
    policy_success(cli('bump', '--package', name, '--minor'))
    text = (repo / 'reports' / f'{name}.json').read_text()
    _, opening, remainder = text.partition('\n- - -\n')
    payload, closing, _ = remainder.partition('\n- - -\n')
    assert opening and closing, text
    return attributed_ids(payload)
