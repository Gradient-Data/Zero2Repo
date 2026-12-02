# feature: F11
"""Changelog observations through CLI-selected templates and Markdown."""
import json
import re
from _helpers import (CLI, init_repo, fixture_commit, write_config, write_file,
                      markdown_blocks, git, parse_records, parse_markdown)
from F01_helpers import policy_success

RELEASE_JSON = '''{"version":{{ version | json_encode | safe }},"from":{{ from | json_encode | safe }},"date":{{ date | json_encode | safe }},"commits":{{ commits | json_encode | safe }}}'''
REMOTE = ('--remote', 'forge.example', '--owner', 'team', '--repository', 'project')


def changelog_repo(path, config=''):
    repo, env = init_repo(path / 'repo', home=path / 'home')
    write_config(repo / 'vel.toml', config)
    write_file(repo / '.git/info/exclude', 'vel.toml\n')
    root = fixture_commit(repo, 'chore: foundation', files={'seed': 'root'}, env=env)
    return repo, env, CLI('/app/target/release/vel', cwd=repo, env=env), root


def change(repo, env, message, *, path='payload', date=None):
    return fixture_commit(repo, message, files={path: message}, env=env, date=date)


def render_records(cli, path, *selection, template=RELEASE_JSON):
    selected = write_file(path / 'record.tera', template)
    result = policy_success(cli('changelog', *selection, '--template', str(selected)))
    return [json.loads(part) for part in result.stdout.split('\n- - -\n')], result


def identity_set(records):
    return {c['id'] for release in records for c in release['commits']}


def changelog_entries(text):
    return [r for r in markdown_blocks(text) if r['kind'] == 'entry']


def destinations(text):
    return {t.attrGet('href') for block in parse_markdown(text) if block.type == 'inline'
            for t in (block.children or ()) if t.type == 'link_open'}


def comparison_pairs(text, repo, env, repository_url):
    """Resolve the shell's comparison references, accepting tag or hash forms."""
    prefix = repository_url + '/compare/'
    pairs = set()
    for link in destinations(text):
        if link.startswith(prefix):
            endpoints = link[len(prefix):].split('..')
            assert len(endpoints) == 2, link
            pairs.add(tuple(git(repo, 'rev-parse', '--verify', ref + '^{commit}',
                                env=env).stdout.strip() for ref in endpoints))
    return pairs


def release_payload(path):
    text = path.read_text()
    parts = text.split('\n- - -\n')
    assert len(parts) >= 3, text
    return json.loads(parts[1])


def monorepo_config(extra='', *, template='default', package_template='default'):
    return (extra + '\n[changelog]\ntemplate = ' + json.dumps(template) +
            '\npackage_template = ' + json.dumps(package_template) +
            '\nremote = "forge.example"\nowner = "team"\nrepository = "project"\n'
            '\n[monorepo.packages.alpha]\npath = "alpha"\n'
            '\n[monorepo.packages.beta]\npath = "beta"\n')


def default_entry_ids(text, repo, env):
    """Read the default entry's parenthesized Git reference carrier."""
    observed = set()
    for entry in changelog_entries(text):
        match = re.search(r' - \(([0-9a-f]+)\) - ', entry['text'])
        if match:
            observed.add(git(repo, 'rev-parse', '--verify', match[1] + '^{commit}', env=env).stdout.strip())
    return observed


def rejected_changelog_ids(result, repo, env):
    """Read labeled rejected-commit records; failed Git lookups raise."""
    records = parse_records(result, channel='stderr', pattern=(
        r"(?m)^Errored commit: (?P<oid>[0-9a-f]+) <(?P<author>[^\n]*)>\n"
        r"\tCommit message: *(?P<summary>'[^\n]*')\n"
        r"\tError: *(?P<reason>[^\n]+)"))
    return {git(repo, 'rev-parse', '--verify', r['oid'] + '^{commit}', env=env).stdout.strip() for r in records}


def presentation_records(text, presentation, repo, env, *, repository_url=None):
    """Read commit fields from the published Markdown entry carriers.

    Markdown tokens preserve semantic emphasis and link associations.
    Package-update entries have a different carrier and are not commit records.
    """
    scope_summary = r'(?:\((?P<scope>[^()]+)\) )?(?P<summary>.+?)'
    if presentation == 'full_hash':
        grammar = r'(?P<reference>[0-9a-f]+) - ' + scope_summary + r' - (?P<author>.+)'
    else:
        grammar = scope_summary + r' - \((?P<reference>[0-9a-f]+)\) - (?P<author>.+)'
    records = []
    for entry in changelog_entries(text):
        plain = ''
        emphasis, links, stack = [], [], []
        for token in entry['inline']:
            kind = token['type']
            if kind in ('em_open', 'strong_open', 'link_open'):
                stack.append((kind, len(plain), token['attrs'].get('href')))
            elif kind in ('em_close', 'strong_close', 'link_close'):
                opening, start, href = stack.pop()
                if opening == 'link_open':
                    links.append((start, len(plain), href))
                else:
                    emphasis.append((start, len(plain)))
            elif kind in ('text', 'code_inline'):
                plain += token['content']
        match = re.fullmatch(grammar, plain)
        if match:
            row = match.groupdict()
            row['id'] = git(repo, 'rev-parse', '--verify',
                            row['reference'] + '^{commit}', env=env).stdout.strip()
            if row['scope'] is not None:
                start, end = match.span('scope')
                assert any(a <= start and b >= end for a, b in emphasis), entry
            if presentation == 'remote':
                assert repository_url is not None
                start, end = match.span('reference')
                expected = repository_url + '/commit/' + row['id']
                assert any(a <= start and b >= end and href == expected
                           for a, b, href in links), entry
            row['author'] = row['author'].removeprefix('@')
            records.append(row)
    return records
