# feature: F14
import json
from _helpers import (head, refs, blob, git, fixture_tag, write_file, snapshot,
                      stashes)
from F01_helpers import policy_success, policy_refusal
from F13_helpers import hook_lists
from F14_helpers import (repository_release, release_commit, release_notes,
                         release_probe, F14_OLD)


def test_release_order_commit_tree_and_post_observation(tmp_path):
    pre_record, post_record = tmp_path / 'pre.json', tmp_path / 'post.json'
    pre = release_probe(tmp_path / 'pre', pre_record)
    post = release_probe(tmp_path / 'post', post_record)
    repo, env, cli = repository_release(tmp_path / 'fixture', hook_lists(
        pre_bump_hooks=[pre], post_bump_hooks=[post]))
    previous = head(repo, env=env)
    policy_success(cli('bump', '--minor'))
    current = release_commit(repo, env, previous)
    pre_data, post_data = json.loads(pre_record.read_text()), json.loads(post_record.read_text())
    release_notes(pre_data['notes'])
    release_notes((repo / 'CHANGELOG.md').read_text())
    assert pre_data['head'] == previous
    assert post_data['head'] == current
    assert 'refs/tags/2.5.0:' + current in post_data['tags']
    assert blob(repo, 'HEAD:payload', env=env) == b'hook edited payload'
    assert blob(repo, 'HEAD:CHANGELOG.md', env=env) == (repo / 'CHANGELOG.md').read_bytes()


def test_cleanliness_and_explicit_dirty_permissions(tmp_path):
    repo, env, cli = repository_release(tmp_path / 'clean')
    previous = head(repo, env=env)
    clean = policy_success(cli('bump', '--minor'))
    dirty_labels = {'Changes to be committed :', 'Untracked files :'}
    assert not dirty_labels.intersection(clean.stderr.splitlines()), clean.diagnostics()
    release_commit(repo, env, previous)
    # Each permission is exercised for each distinct dirty state from fresh history.
    for state in ('staged', 'unstaged', 'untracked'):
        for permission in ('default', 'configuration', 'invocation'):
            config = 'skip_untracked = true\n' if permission == 'configuration' else ''
            repo, env, cli = repository_release(tmp_path / (state + permission), config)
            name = 'extra' if state == 'untracked' else 'payload'
            write_file(repo / name, 'pending changes')
            if state == 'staged':
                git(repo, 'add', name, env=env)
            previous = head(repo, env=env)
            before = snapshot(repo, env=env)
            result = cli('bump', '--minor', *(('--skip-untracked',) if permission == 'invocation' else ()))
            if permission == 'default':
                policy_refusal(result)
                assert snapshot(repo, env=env) == before
            else:
                policy_success(result)
                release_commit(repo, env, previous)
                labels = (dirty_labels if state == 'unstaged' else
                          {'Changes to be committed :' if state == 'staged' else 'Untracked files :'})
                assert labels.intersection(result.stderr.splitlines()), result.diagnostics()


def test_named_branch_literal_and_trailing_star_restrictions(tmp_path):
    scenarios = [('main', [], True), ('topic', [], True),
                 ('main', ['main'], True), ('topic', ['main'], False),
                 ('release-next', ['main', 'release-*'], True),
                 ('topic', ['main', 'release-*'], False)]
    for i, (branch, allowed, accepted) in enumerate(scenarios):
        repo, env, cli = repository_release(tmp_path / str(i),
            'branch_whitelist = ' + json.dumps(allowed) + '\n')
        git(repo, 'checkout', '-B', branch, env=env)
        previous = head(repo, env=env)
        before = snapshot(repo, env=env)
        result = cli('bump', '--minor')
        if accepted:
            policy_success(result)
            release_commit(repo, env, previous)
        else:
            policy_refusal(result)
            assert snapshot(repo, env=env) == before


def test_independent_changelog_and_commit_disabling(tmp_path):
    for mode, config, flags in [
        ('default', '', ()),
        ('notes-off', 'disable_changelog = true\n', ()),
        ('commit-config', 'disable_bump_commit = true\n', ()),
        ('commit-flag', '', ('--disable-bump-commit',))]:
        repo, env, cli = repository_release(tmp_path / mode, config)
        previous = head(repo, env=env)
        policy_success(cli('bump', '--minor', *flags))
        committed = not mode.startswith('commit-')
        release_commit(repo, env, previous, committed=committed)
        notes = (repo / 'CHANGELOG.md').read_text()
        if mode == 'notes-off':
            assert notes == F14_OLD
            assert blob(repo, 'HEAD:CHANGELOG.md', env=env) == F14_OLD.encode()
        else:
            release_notes(notes)
            if committed:
                assert blob(repo, 'HEAD:CHANGELOG.md', env=env) == notes.encode()
            else:
                assert blob(repo, 'HEAD:CHANGELOG.md', env=env) == F14_OLD.encode()
                assert git(repo, 'status', '--porcelain', env=env).stdout.strip()


def test_tag_prefix_lightweight_annotation_and_existing_protection(tmp_path):
    for annotated in (False, True):
        repo, env, cli = repository_release(tmp_path / str(annotated), prefix='v')
        flags = ('--annotated', 'from {{latest}} to {{version}}') if annotated else ()
        policy_success(cli('bump', '--minor', *flags))
        oid, kind = refs(repo, env=env)['refs/tags/v2.5.0']
        assert kind == ('tag' if annotated else 'commit')
        assert git(repo, 'rev-parse', 'v2.5.0^{commit}', env=env).stdout.strip() == head(repo, env=env)
        if annotated:
            annotation = git(repo, 'cat-file', 'tag', oid, env=env).stdout.split('\n\n', 1)[1]
            assert annotation.strip() == 'from 2.4.7 to 2.5.0'
    repo, env, cli = repository_release(tmp_path / 'occupied', prefix='v')
    fixture_tag(repo, 'v2.5.0-rc.1', target='HEAD~1', message='existing annotation', env=env)
    existing = refs(repo, env=env)['refs/tags/v2.5.0-rc.1']
    policy_refusal(cli('bump', '--minor', '--pre', 'rc.1'))
    assert refs(repo, env=env)['refs/tags/v2.5.0-rc.1'] == existing


def test_failed_hooks_recovery_and_release_boundary(tmp_path):
    for phase in ('pre', 'post'):
        record = tmp_path / (phase + '.json')
        command = release_probe(tmp_path / phase, record, fail=True)
        repo, env, cli = repository_release(tmp_path / (phase + '-fixture'),
            hook_lists(**{phase + '_bump_hooks': [command]}))
        previous = head(repo, env=env)
        policy_refusal(cli('bump', '--minor'))
        assert record.is_file()
        if phase == 'pre':
            assert 'refs/tags/2.5.0' not in refs(repo, env=env)
            assert head(repo, env=env) == previous
            assert stashes(repo, env=env)
            recovery = tmp_path / 'recovery'
            git(repo, 'worktree', 'add', '--detach', str(recovery), previous, env=env)
            git(recovery, 'stash', 'apply', 'stash@{0}', env=env)
            assert (recovery / 'payload').read_bytes() == b'hook edited payload'
            release_notes((recovery / 'CHANGELOG.md').read_text())
        else:
            # Report failure without requiring rollback of the completed release.
            assert json.loads(record.read_text())['head'] != previous
