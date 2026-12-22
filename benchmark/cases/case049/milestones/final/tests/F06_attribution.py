# feature: F06
from _helpers import fixture_commit
from F01_helpers import policy_success
from F06_helpers import attribution_repo, attributed_ids, package_release_ids


def test_directory_inclusion_and_exclusion_precedence(tmp_path):
    repo, env, cli, _ = attribution_repo(tmp_path, {
        'alpha': {'path': 'units/alpha',
                  'include': ['shared/**'],
                  'ignore': ['units/alpha/generated/**', 'shared/private/**']}})
    wanted = set()
    for label, files, included in [
        ('directory', {'units/alpha/src/main': 'a'}, True),
        ('extra inclusion', {'shared/public/api': 'b'}, True),
        ('excluded directory', {'units/alpha/generated/code': 'c'}, False),
        ('excluded inclusion', {'shared/private/key': 'd'}, False),
        ('mixed directory', {'units/alpha/src/main': 'e',
                             'units/alpha/generated/code': 'e'}, True),
        ('mixed inclusion', {'shared/public/api': 'f', 'shared/private/key': 'f'}, True),
        ('outside', {'units/alpha-neighbor/file': 'g'}, False),
    ]:
        oid = fixture_commit(repo, 'feat: ' + label, files=files, env=env)
        if included:
            wanted.add(oid)
    assert package_release_ids(repo, cli, 'alpha') == wanted


def test_add_modify_delete_and_overlapping_packages(tmp_path):
    repo, env, cli, _ = attribution_repo(tmp_path, {
        'alpha': {'path': 'units/alpha', 'include': ['shared/**']},
        'beta': {'path': 'units/beta', 'include': ['shared/**']}})
    alpha, beta = set(), set()
    for name, expected in [('alpha', alpha), ('beta', beta)]:
        for action, value in [('add', 'first'), ('modify', 'second'), ('delete', None)]:
            # Deliberately misleading scopes: file membership decides attribution.
            other = 'beta' if name == 'alpha' else 'alpha'
            expected.add(fixture_commit(repo, f'feat({other}): {name} {action}',
                         files={f'units/{name}/item': value}, env=env))
    overlap = fixture_commit(repo, 'feat(unrelated): shared update',
                             files={'shared/schema': 'both'}, env=env)
    multi = fixture_commit(repo, 'feat(alpha): two directories',
                           files={'units/alpha/new': 'a', 'units/beta/new': 'b'}, env=env)
    alpha.update([overlap, multi])
    beta.update([overlap, multi])
    assert package_release_ids(repo, cli, 'alpha') == alpha
    assert package_release_ids(repo, cli, 'beta') == beta


def test_global_directory_classification_and_package_overlap(tmp_path):
    repo, env, cli, root = attribution_repo(tmp_path, {
        'alpha': {'path': 'units/alpha', 'include': ['shared/**'],
                  'ignore': ['units/alpha/generated/**', 'shared/private/**']},
        'beta': {'path': 'units/beta'}},
        root_files={'units/alpha/root': 'root entirely inside a package'})
    global_ids, alpha = {root}, {root}
    for label, files, global_member, alpha_member in [
        ('directory only', {'units/alpha/main': 'a'}, False, True),
        ('other package', {'units/beta/main': 'b'}, False, False),
        ('ignored inside', {'units/alpha/generated/file': 'c'}, False, False),
        ('included outside', {'shared/api': 'd'}, True, True),
        ('ignored outside', {'shared/private/file': 'e'}, True, False),
        ('global only', {'manual/page': 'f'}, True, False),
        ('mixed', {'units/alpha/main': 'g', 'manual/page': 'g'}, True, True),
    ]:
        oid = fixture_commit(repo, 'feat: ' + label, files=files, env=env)
        if global_member:
            global_ids.add(oid)
        if alpha_member:
            alpha.add(oid)
    result = policy_success(cli('changelog'))
    assert attributed_ids(result.stdout) == global_ids
    assert package_release_ids(repo, cli, 'alpha') == alpha


def test_published_glob_path_selections(tmp_path):
    repo, env, cli, _ = attribution_repo(tmp_path, {
        'alpha': {'path': 'units/alpha', 'include': [
            'literal/schema', 'star/*.rs', 'question/item?.txt',
            'recursive/**/leaf.rs', 'class/[ab].txt', 'choice/{red,blue}.txt']}})
    # Each syntax has a live matching selection and a nearby nonmatch.
    matching = ['literal/schema', 'star/main.rs', 'question/item7.txt',
                'recursive/leaf.rs', 'recursive/deep/more/leaf.rs',
                'class/a.txt', 'class/b.txt', 'choice/red.txt', 'choice/blue.txt']
    nonmatching = ['literal/schema.extra', 'star/nested/main.rs',
                   'question/item77.txt', 'recursive/deep/other.rs',
                   'class/c.txt', 'choice/green.txt']
    wanted = set()
    for path in matching + nonmatching:
        oid = fixture_commit(repo, 'feat: selection ' + path, files={path: path}, env=env)
        if path in matching:
            wanted.add(oid)
    assert package_release_ids(repo, cli, 'alpha') == wanted
