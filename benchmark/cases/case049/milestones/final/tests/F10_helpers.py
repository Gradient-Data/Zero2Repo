# feature: F10
"""Controlled message editing and independent complete-history observation."""
from _helpers import executable_program, git, commit_object


def correction_editor(path, replacements):
    """Supply fixture-owned single-line corrections regardless of visit order."""
    return executable_program(path,
        'import pathlib, sys\n'
        f'replacements = {replacements!r}\n'
        'target = pathlib.Path(sys.argv[-1])\n'
        'lines = target.read_text().splitlines()\n'
        'matches = [new for old, new in replacements.items() if old in lines]\n'
        'assert len(matches) == 1, lines\n'
        'target.write_text(matches[0] + "\\n")\n')


def correction_history(repo, env):
    """Read the whole linear ancestry, oldest first, failing on any Git error."""
    identities = git(repo, 'rev-list', '--reverse', 'HEAD', env=env).stdout.splitlines()
    return [commit_object(repo, oid, env=env) for oid in identities]
