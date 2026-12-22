# feature: F04
"""Hook configuration fixtures and direct installed-file observations."""
import json
import os
import re

from _helpers import write_config


HOOK_EVENTS = (
    'applypatch-msg', 'pre-applypatch', 'post-applypatch', 'pre-commit',
    'pre-merge-commit', 'commit-msg', 'post-commit', 'pre-rebase',
    'post-checkout', 'post-merge', 'pre-push', 'pre-auto-gc', 'post-rewrite',
    'sendemail-validate', 'fsmonitor-watchman', 'p4-changelist',
    'p4-prepare-changelist', 'p4-postchangelist', 'p4-pre-submit',
    'post-index-change',
)


def hook_configuration(path, definitions):
    return write_config(path, '\n'.join(
        f'[git_hooks.{event}]\n{kind} = {json.dumps(value)}\n'
        for event, (kind, value) in definitions.items()))


def installed_hook(repo, event, script):
    path = repo / '.git' / 'hooks' / event
    assert path.read_bytes() == script.encode('utf-8')
    assert os.access(path, os.X_OK), f'installed hook is not executable: {path}'


def replacement_prompt(result, destination):
    # Only the prompt marker, named object and decision token are shell;
    # the sentence between them is explanatory prose.
    assert re.search(r'(?m)^Git hook `' + re.escape(str(destination)) +
                     r'`[^\n]*\(Overwrite Y/n\)$', result.stdout), result.diagnostics()
