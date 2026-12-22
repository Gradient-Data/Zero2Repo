# feature: F10
"""Acceptance tests for editing noncompliant linear Git history."""
from _helpers import (CLI, fixture_commit, fixture_tag, isolated_env)
from F01_helpers import policy_repo, policy_success, policy_refusal
from F10_helpers import correction_editor, correction_history


def test_rewrites_messages_and_descendants_preserving_trees(tmp_path):
    repo, env, cli = policy_repo(tmp_path)
    replacements = {'legacy first change': 'fix(api): repair first change',
                    'legacy second change': 'feat: describe second change'}
    fixture_commit(repo, 'docs: before corrections', files={'notes': 'keep before'}, env=env)
    fixture_commit(repo, 'legacy first change', files={'payload': 'changed', 'binary': b'\x00\xff'}, env=env)
    fixture_commit(repo, 'docs: retain this message\n\nDetails remain intact.',
                   files={'notes': 'keep between'}, env=env)
    fixture_commit(repo, 'legacy second change', files={'binary': None, 'new': 'second'}, env=env)
    fixture_commit(repo, 'test: retain final descendant', files={'payload': 'final'}, env=env)
    before = correction_history(repo, env)
    env['EDITOR'] = str(correction_editor(tmp_path / 'editor', replacements))
    cli = CLI(cli.launcher, cwd=repo, env=env)
    policy_success(cli('edit'))
    after = correction_history(repo, env)
    assert len(after) == len(before)
    for index, (old, new) in enumerate(zip(before, after)):
        original = old['message'].decode().rstrip('\n')
        assert new['message'].decode().rstrip('\n') == replacements.get(original, original)
        assert new['tree'] == old['tree']
        if index < 2:
            assert new['oid'] == old['oid']
        else:
            assert new['oid'] != old['oid']
        assert new['parents'] == (() if index == 0 else (after[index - 1]['oid'],))
    assert (repo / 'payload').read_bytes() == b'final'
    policy_success(cli('check'))


def test_latest_tag_selection_and_no_correction_preserve_history(tmp_path):
    # Identical fixtures exercise each way of choosing the same boundary.
    for mode in ('invocation', 'configuration'):
        root = tmp_path / mode
        repo, env, cli = policy_repo(root, 'from_latest_tag = ' + str(mode == 'configuration').lower() + '\n')
        fixture_commit(repo, 'legacy released message', files={'payload': 'released'}, env=env)
        fixture_tag(repo, '2.0.0', env=env)
        fixture_commit(repo, 'legacy selected message', files={'payload': 'selected'}, env=env)
        # A later lower stable tag and prerelease must not move the stable boundary.
        fixture_tag(repo, '1.9.0', env=env)
        fixture_tag(repo, '3.0.0-rc.1', env=env)
        fixture_commit(repo, 'docs: selected compliant descendant', files={'notes': 'retained'}, env=env)
        before = correction_history(repo, env)
        env['EDITOR'] = str(correction_editor(root / 'editor', {'legacy selected message': 'fix: corrected selection',
             'legacy released message': 'fix: outside selected history'}))
        cli = CLI(cli.launcher, cwd=repo, env=env)
        flags = ('--from-latest-tag',) if mode == 'invocation' else ()
        policy_success(cli('edit', *flags))
        after = correction_history(repo, env)
        assert len(after) == len(before)
        assert after[:2] == before[:2]
        assert [item['message'].decode().rstrip('\n') for item in after[2:]] == [
            'fix: corrected selection', 'docs: selected compliant descendant']
        assert [item['tree'] for item in after] == [item['tree'] for item in before]
        assert all(old['oid'] != new['oid'] for old, new in zip(before[2:], after[2:]))
        policy_success(cli('edit', *flags))
        assert correction_history(repo, env) == after
    # The no-rewrite promise also applies to an entirely compliant untagged history.
    repo, env, cli = policy_repo(tmp_path / 'compliant')
    fixture_commit(repo, 'fix: already compliant', files={'payload': 'clean'}, env=env)
    env['EDITOR'] = str(correction_editor(tmp_path / 'unused-editor', {}))
    before = correction_history(repo, env)
    policy_success(CLI(cli.launcher, cwd=repo, env=env)('edit'))
    assert correction_history(repo, env) == before


def test_correction_prerequisite_failures(tmp_path):
    # A working editor/repository baseline makes prerequisite refusal meaningful.
    repo, env, cli = policy_repo(tmp_path / 'working')
    fixture_commit(repo, 'legacy baseline', files={'payload': 'baseline'}, env=env)
    editor = correction_editor(tmp_path / 'editor', {'legacy baseline': 'fix: corrected baseline'})
    env['EDITOR'] = str(editor)
    policy_success(CLI(cli.launcher, cwd=repo, env=env)('edit'))
    assert correction_history(repo, env)[-1]['message'].decode().strip() == 'fix: corrected baseline'

    outside = tmp_path / 'outside'
    outside.mkdir()
    clean_env = isolated_env(tmp_path / 'outside-home', overrides={'EDITOR': str(editor)})
    policy_refusal(CLI(cli.launcher, cwd=outside, env=clean_env)('edit'))
    for failure in ('missing-editor', 'failed-launch', 'missing-tag'):
        repo, env, cli = policy_repo(tmp_path / failure)
        fixture_commit(repo, 'legacy prerequisite', files={'payload': failure}, env=env)
        args = ['edit']
        if failure == 'failed-launch':
            env['EDITOR'] = str(tmp_path / 'nonexistent-editor')
        elif failure == 'missing-tag':
            env['EDITOR'] = str(editor)
            args.append('--from-latest-tag')
        policy_refusal(CLI(cli.launcher, cwd=repo, env=env)(*args))
