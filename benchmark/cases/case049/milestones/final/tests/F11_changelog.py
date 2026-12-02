# feature: F11
import json
from _helpers import fixture_tag, write_file, write_config, snapshot, markdown_blocks
from F01_helpers import policy_success, policy_refusal
from F11_helpers import (changelog_repo, change, render_records, identity_set,
                         changelog_entries, destinations, release_payload,
                         monorepo_config, RELEASE_JSON, REMOTE, default_entry_ids,
                         rejected_changelog_ids, presentation_records, comparison_pairs)


def test_history_and_selected_releases(tmp_path):
    repo, env, cli, root = changelog_repo(tmp_path)
    first = change(repo, env, 'feat: first release')
    fixture_tag(repo, '1.0.0', env=env)
    second = change(repo, env, 'fix: second release')
    fixture_tag(repo, '1.0.1', env=env)
    tip = change(repo, env, 'feat: pending change')
    records, _ = render_records(cli, tmp_path)
    assert [r['version'].get('tag') for r in records] == [None, '1.0.1', '1.0.0']
    assert [identity_set([r]) for r in records] == [{tip}, {second}, {root, first}]
    for tag, expected in [('1.0.0', {root, first}), ('1.0.1', {second})]:
        records, _ = render_records(cli, tmp_path, '--at', tag)
        assert identity_set(records) == expected


def test_ranges_and_invalid_selections(tmp_path):
    repo, env, cli, root = changelog_repo(tmp_path)
    low = change(repo, env, 'feat: lower')
    middle = change(repo, env, 'fix: middle')
    high = change(repo, env, 'feat: upper')
    tip = change(repo, env, 'docs: tip')
    for selection, expected in [(f'{low}..{high}', {middle, high}),
                                (f'..{high}', {root, low, middle, high}),
                                (f'{low}..', {middle, high, tip})]:
        records, _ = render_records(cli, tmp_path, selection)
        assert identity_set(records) == expected
    for args in [('unknown-revision..HEAD',), ('--at', '9.9.9'), (f'{high}..{low}',)]:
        policy_refusal(cli('changelog', *args))


def test_metadata_dates_and_rejected_entries(tmp_path):
    repo, env, cli, root = changelog_repo(tmp_path, 'scopes = ["parser"]\n')
    good = change(repo, env, 'feat(parser)!: changed API\n\nA useful body.\n\nReviewed-by: Ada', date='2004-03-02T12:34:56+0000')
    fixture_tag(repo, '1.0.0', env=env)
    records, _ = render_records(cli, tmp_path, '--at', '1.0.0')
    record = next(c for c in records[0]['commits'] if c['id'] == good)
    assert {k: record[k] for k in ('scope', 'summary', 'signature', 'body', 'breaking_change')} == {
        'scope': 'parser', 'summary': 'changed API', 'signature': 'Fixture Author',
        'body': 'A useful body.', 'breaking_change': True}
    assert records[0]['date'] == '2004-03-02T12:34:56'
    assert record['date'] == '2004-03-02T12:34:56'
    malformed = change(repo, env, 'not a conventional message')
    invalid = change(repo, env, 'fix(other): disallowed scope')
    records, result = render_records(cli, tmp_path)
    assert identity_set(records) == {root, good}
    assert rejected_changelog_ids(result, repo, env) == {malformed, invalid}, result.diagnostics()


def test_type_inclusion_order_headings_and_omission(tmp_path):
    repo, env, cli, root = changelog_repo(tmp_path)
    types = ['feat', 'fix', 'perf', 'revert', 'docs', 'test', 'build', 'ci', 'refactor', 'chore', 'style']
    ids = {t: change(repo, env, f'{t}: entry {t}') for t in reversed(types)}
    records, _ = render_records(cli, tmp_path)
    by_id = {c['id']: c for r in records for c in r['commits']}
    assert set(by_id) == {root, *ids.values()}
    assert [by_id[ids[t]]['type_order'] for t in types] == list(range(1, 12))
    grouped = '{{ commits | group_by_type | json_encode | safe }}'
    groups, _ = render_records(cli, tmp_path, template=grouped)
    assert [g[0] for g in groups[0]] == [by_id[ids[t]]['type'] for t in types]
    write_config(repo / 'vel.toml', '[commit_types]\ncustom = {changelog_title="Special"}\nfeat = {changelog_title="Launches", order=20}\nfix = {changelog_title="Repairs", order=0}\nchore = {omit_from_changelog=true}\n')
    custom = change(repo, env, 'custom: custom entry')
    breaking = change(repo, env, 'chore!: breaking maintenance')
    records, _ = render_records(cli, tmp_path)
    by_id = {c['id']: c for r in records for c in r['commits']}
    assert root not in by_id and ids['chore'] not in by_id
    assert breaking in by_id
    assert by_id[ids['fix']]['type_order'] == 0
    assert by_id[custom]['type_order'] == 0
    assert by_id[custom]['type'] == 'Special'
    assert (by_id[ids['feat']]['type'], by_id[ids['feat']]['type_order']) == ('Launches', 20)
    groups, _ = render_records(cli, tmp_path, template=grouped)
    orders = [g[1][0]['type_order'] for g in groups[0]]
    assert orders == sorted(orders)
    headings = [r['text'] for r in markdown_blocks(policy_success(cli('changelog')).stdout) if r['kind'] == 'heading']
    assert 'Launches' in headings and 'Repairs' in headings and 'Special' in headings


def test_builtin_presentations_in_all_contexts(tmp_path):
    # Contexts share the same semantic assertions, without collecting a matrix.
    for mono in (False, True):
        for presentation in ('default', 'full_hash', 'remote'):
            path = tmp_path / f'{mono}-{presentation}'
            config = monorepo_config(template='monorepo_' + presentation, package_template='package_' + presentation) if mono else '[changelog]\ntemplate=' + json.dumps(presentation) + '\nremote="forge.example"\nowner="team"\nrepository="project"\nauthors=[{signature="Fixture Author",username="writer"}]\n'
            config += '\n[commit_types]\nfeat={changelog_title="Capabilities"}\n'
            repo, env, cli, root = changelog_repo(path, config)
            if mono:
                write_config(repo / 'vel.toml', config.replace('[changelog]', '[changelog]\nauthors=[{signature="Fixture Author",username="writer"}]'))
            scope_ids = []
            facts = {root: (None, "foundation")}
            for scope, summary in [('z', 'z first'), ('a', 'a first'), ('z', 'z second'), (None, 'no scope'), ('a', 'a second')]:
                oid = change(repo, env, f'feat{("("+scope+")") if scope else ""}: {summary}')
                scope_ids.append(oid)
                facts[oid] = (scope, summary)
            fixture_tag(repo, '1.0.0', env=env)
            tip = change(repo, env, 'fix: subsequent')
            facts[tip] = (None, 'subsequent')
            outputs = [(policy_success(cli('changelog', '--template', ('monorepo_' + presentation) if mono else presentation, *REMOTE)).stdout, {root, tip, *scope_ids})]
            if mono:
                package_id = change(repo, env, 'feat: package capability', path='alpha/code')
                facts[package_id] = (None, 'package capability')
                fixture_tag(repo, 'alpha-0.1.0', env=env)
                outputs.append((policy_success(cli('changelog', '--unified', '--template', presentation, *REMOTE)).stdout, {root, tip, package_id, *scope_ids}))
                package_id = change(repo, env, 'fix: package release', path='alpha/code')
                facts[package_id] = (None, 'package release')
                policy_success(cli('bump', '--auto'))
                outputs.extend([((repo / 'CHANGELOG.md').read_text(), {tip}), ((repo / 'alpha/CHANGELOG.md').read_text(), {package_id})])
            else:
                policy_success(cli('bump', '--patch'))
                outputs.append(((repo / 'CHANGELOG.md').read_text(), {tip}))
            for text, expected in outputs:
                entries = changelog_entries(text)
                assert entries, text
                records = presentation_records(text, presentation, repo, env,
                                               repository_url='https://forge.example/team/project')
                for oid in expected:
                    matches = [r for r in records if r['id'] == oid]
                    assert matches, text
                    assert all((r['scope'], r['summary']) == facts[oid]
                               and r['author'] == 'writer' for r in matches), text
                    if presentation == 'full_hash':
                        assert all(r['reference'] == oid for r in matches), text
                if presentation == 'default':
                    assert expected <= default_entry_ids(text, repo, env), text
                elif presentation == 'full_hash':
                    for oid in expected:
                        assert any(oid in r['text'].split() for r in entries), text
                elif presentation == 'remote':
                    links = destinations(text)
                    assert {f'https://forge.example/team/project/commit/{oid}' for oid in expected} <= links
                    assert 'https://forge.example/writer' in links
                    assert any('/compare/' in link for link in links)
            if presentation == 'default':
                records = presentation_records(outputs[0][0], presentation, repo, env)
                labels = [r['scope'] for r in records if r['id'] in scope_ids]
                assert len(labels) == len(scope_ids)
                assert labels.count('z') == 2 and labels.count('a') == 2 and labels.count(None) == 1
                # Every scope, including no scope, occupies one contiguous group.
                runs = [x for i, x in enumerate(labels) if i == 0 or labels[i-1] != x]
                assert len(runs) == len(set(labels)), labels


def test_author_and_coauthor_mapping(tmp_path):
    config = '[changelog]\nauthors=[{signature="Fixture Author",username="writer"},{signature="Ada",username="ada_remote"},{signature="same@example.invalid",username="wrong"}]\n'
    repo, env, cli, root = changelog_repo(tmp_path, config)
    oid = change(repo, env, 'feat: collaboration\n\nCo-authored-by: Ada <same@example.invalid>\nCo-authored-by: Unmapped <same@example.invalid>\nCo-authored-by: Ada\nCo-authored-by: Solo')
    records, _ = render_records(cli, tmp_path)
    c = next(c for r in records for c in r['commits'] if c['id'] == oid)
    assert (c['signature'], c['author']) == ('Fixture Author', 'writer')
    expected = [
        {'user':'Ada','username':'ada_remote'}, {'user':'Unmapped','username':None},
        {'user':'Ada','username':'ada_remote'}, {'user':'Solo','username':None}]
    assert sorted(json.dumps(f['github_co_authored_by'], sort_keys=True) for f in c['footers']) == sorted(json.dumps(f, sort_keys=True) for f in expected)
    write_config(repo / 'vel.toml', '')
    records, _ = render_records(cli, tmp_path)
    assert all(c['author'] is None and c['signature'] == 'Fixture Author' for r in records for c in r['commits'])


def test_closing_and_generic_footer_variants(tmp_path):
    repo, env, cli, root = changelog_repo(tmp_path)
    verbs = ['close','closes','closed','fix','fixes','fixed','resolve','resolves','resolved']
    trailers = [f'{v} #{100+i}' for i,v in enumerate(verbs)]
    oid = change(repo, env, 'fix: references\n\n' + '\n'.join(trailers + ['Reviewed-by: Reviewer', 'Refs #999', 'Fixes: ordinary content']))
    records, _ = render_records(cli, tmp_path)
    c = next(c for r in records for c in r['commits'] if c['id'] == oid)
    expected = ([{'github_closes': {'gh_reference':str(100+i)}} for i in range(9)] +
        [{'footer':{'token':'Reviewed-by','content':'Reviewer'}}, {'footer':{'token':'Refs','content':'999'}}, {'footer':{'token':'Fixes','content':'ordinary content'}}])
    assert sorted(json.dumps(f, sort_keys=True) for f in c['footers']) == sorted(json.dumps(f, sort_keys=True) for f in expected)


def test_custom_template_context_filters_and_macros(tmp_path):
    repo, env, cli, root = changelog_repo(tmp_path, '[commit_types]\nfeat={changelog_title="Capabilities"}\n')
    scoped = change(repo, env, 'feat(api): contextual change\n\nDetailed body.\n\nRefs #42')
    fixture_tag(repo, '1.0.0', env=env)
    template = '''{% import "macros" as macros %}{"release":''' + RELEASE_JSON + ''',"unscoped":{{ commits | unscoped | json_encode | safe }},"groups":{{ commits | group_by_type | json_encode | safe }},"capital":{{ "heading" | upper_first | json_encode }},"remote":[{{ platform | json_encode }},{{ owner | json_encode }},{{ repository_url | json_encode }}],"entries":[{% for c in commits %}{"id":{{ c.id | json_encode }},"simple":{{ macros::simple(commit=c) | json_encode | safe }},"full":{{ macros::fullhash(commit=c) | json_encode | safe }},"linked":{{ macros::remote(commit=c) | json_encode | safe }}}{% if not loop.last %},{% endif %}{% endfor %}],"rendered_text":[{% for c in commits %}{{ c.summary | json_encode }}{% if not loop.last %},{% endif %}{% endfor %}]}'''
    records, _ = render_records(cli, tmp_path, '--at', '1.0.0', *REMOTE, template=template)
    r = records[0]
    assert sorted(r['rendered_text']) == ['contextual change', 'foundation']
    assert r['release']['version'] == {'tag':'1.0.0','id':scoped}
    assert r['release']['from']['id'] == root
    assert {c['id'] for c in r['unscoped']} == {root}
    assert r['capital'] == 'Heading'
    assert r['remote'] == ['https://forge.example','team','https://forge.example/team/project']
    assert r['groups'][0][0] == 'Capabilities'
    facts = {root: (None, 'foundation'), scoped: ('api', 'contextual change')}
    assert {entry['id'] for entry in r['entries']} == set(facts)
    for entry in r['entries']:
        oid = entry['id']
        for field, style in [('simple', 'default'), ('full', 'full_hash'), ('linked', 'remote')]:
            row, = presentation_records(entry[field], style, repo, env,
                                        repository_url='https://forge.example/team/project')
            assert (row['id'], row['scope'], row['summary'], row['author']) == (
                oid, *facts[oid], 'Fixture Author')
            if style == 'full_hash':
                assert row['reference'] == oid
    package_template = write_file(tmp_path / 'package.tera', '{"name":{{ package_name | json_encode }},"release":' + RELEASE_JSON + '}')
    global_template = write_file(tmp_path / 'global.tera', '{"packages":{{ packages | json_encode | safe }},"release":' + RELEASE_JSON + '}')
    write_config(repo / 'vel.toml', monorepo_config(template=str(global_template), package_template=str(package_template)))
    package_id = change(repo, env, 'feat: package context', path='alpha/file')
    policy_success(cli('bump', '--auto'))
    package = release_payload(repo / 'alpha/CHANGELOG.md')
    assert package['name'] == 'alpha'
    assert identity_set([package['release']]) == {package_id}
    global_record = release_payload(repo / 'CHANGELOG.md')
    assert {p['package_name'] for p in global_record['packages']} == {'alpha'}
    assert global_record['packages'][0]['version']['tag'] == 'alpha-0.1.0'


def test_template_failures(tmp_path):
    repo, env, cli, root = changelog_repo(tmp_path)
    records, _ = render_records(cli, tmp_path)
    assert identity_set(records) == {root}
    missing = tmp_path / 'missing.tera'
    unreadable = write_file(tmp_path / 'unreadable.tera', RELEASE_JSON)
    unreadable.chmod(0)
    malformed = write_file(tmp_path / 'malformed.tera', '{% if %}')
    unrenderable = write_file(tmp_path / 'unrenderable.tera', '{{ absent.required }}')
    try:
        for path in (missing, unreadable, malformed, unrenderable):
            policy_refusal(cli('changelog', '--template', str(path)))
    finally:
        unreadable.chmod(0o600)


def test_monorepo_projections_and_package_presentation(tmp_path):
    template = write_file(tmp_path / 'mono.tera', '{"commits":{{ commits | json_encode | safe }},"packages":{{ packages | json_encode | safe }}}')
    repo, env, cli, root = changelog_repo(tmp_path, monorepo_config(template=str(template), package_template='full_hash'))
    alpha = change(repo, env, 'feat: alpha work', path='alpha/file')
    beta = change(repo, env, 'fix: beta work', path='beta/file')
    global_id = change(repo, env, 'fix: global work', path='global')
    records, _ = render_records(cli, tmp_path)
    assert identity_set(records) == {root, global_id}
    records, _ = render_records(cli, tmp_path, '--unified')
    assert identity_set(records) == {root, global_id, alpha, beta}
    policy_success(cli('bump', '--auto'))
    record = release_payload(repo / 'CHANGELOG.md')
    assert {c['id'] for c in record['commits']} == {root, global_id}
    assert {p['package_name']:p['version']['tag'] for p in record['packages']} == {'alpha':'alpha-0.1.0','beta':'beta-0.0.1'}
    for name, oid, other in [('alpha', alpha, beta), ('beta', beta, alpha)]:
        text = (repo / name / 'CHANGELOG.md').read_text()
        assert any(oid in r['text'].split() for r in changelog_entries(text))
        assert other not in text


def test_display_is_readonly_when_updates_disabled(tmp_path):
    for disabled in (False, True):
        repo, env, cli, root = changelog_repo(tmp_path / str(disabled), f'disable_changelog = {str(disabled).lower()}\n')
        oid = change(repo, env, 'feat: visible display')
        before = snapshot(repo, env=env)
        records, _ = render_records(cli, tmp_path / str(disabled))
        assert identity_set(records) == {root, oid}
        assert snapshot(repo, env=env) == before


def test_release_changelog_destinations(tmp_path):
    repo, env, cli, root = changelog_repo(tmp_path / 'single', '[changelog]\npath="notes.md"\n')
    oid = change(repo, env, 'feat: single destination')
    policy_success(cli('bump', '--minor'))
    assert any('single destination' in r['text'] for r in changelog_entries((repo / 'notes.md').read_text()))
    config = monorepo_config().replace('[changelog]', '[changelog]\npath="global-notes.md"').replace('path = "alpha"', 'path = "alpha"\nchangelog_path="alpha-notes.md"')
    repo, env, cli, root = changelog_repo(tmp_path / 'mono', config)
    change(repo, env, 'feat: alpha destination', path='alpha/file')
    change(repo, env, 'fix: beta destination', path='beta/file')
    policy_success(cli('bump', '--auto'))
    for path, summary in [('global-notes.md','foundation'), ('alpha-notes.md','alpha destination'), ('beta/CHANGELOG.md','beta destination')]:
        assert any(summary in r['text'] for r in changelog_entries((repo / path).read_text()))


def test_invocation_overrides_template_and_remote(tmp_path):
    config = '[changelog]\ntemplate="full_hash"\nremote="configured.example"\nowner="old"\nrepository="old-project"\nauthors=[{signature="Fixture Author",username="writer"}]\n'
    repo, env, cli, root = changelog_repo(tmp_path, config)
    oid = change(repo, env, 'feat: overridden')
    fixture_tag(repo, '1.0.0', env=env)
    second = change(repo, env, 'fix: subsequent release')
    fixture_tag(repo, '1.0.1', env=env)
    tip = change(repo, env, 'docs: pending instructions')
    baseline = policy_success(cli('changelog')).stdout
    assert any(oid in r['text'].split() for r in changelog_entries(baseline))
    configured = policy_success(cli('changelog', '--template', 'remote')).stdout
    assert f'https://configured.example/old/old-project/commit/{oid}' in destinations(configured)
    override = policy_success(cli('changelog', '--template', 'remote', *REMOTE)).stdout
    links = destinations(override)
    assert f'https://forge.example/team/project/commit/{oid}' in links
    assert 'https://forge.example/writer' in links
    # FP-11.05 and the comparison-link shell require the actual release boundaries.
    sections = override.split('\n- - -\n')
    assert len(sections) == 3
    assert [comparison_pairs(section, repo, env, 'https://forge.example/team/project')
            for section in sections] == [{(second, tip)}, {(oid, second)}, {(root, oid)}]
    assert not any('configured.example' in link for link in links)
    records, _ = render_records(cli, tmp_path)
    assert identity_set(records) == {root, oid, second, tip}
