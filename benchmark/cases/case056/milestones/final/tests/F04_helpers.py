# feature: F04
"""Expression fixtures observed through CLI JSON, with located expectations."""
import ast
import builtins
import io
import keyword
import re
import secrets
import string
import tokenize
import textwrap
from pathlib import Path
from _helpers import project
from F00_revelations import revelation
from F02_helpers import diagnostic_run, diagnostic_at


def fixture_program(source):
    """Remove oracle comments without moving source tokens or line numbers.

    Tokenization preserves comment-like text in strings and actual product
    controls, including type-ignore comments.
    """
    lines = source.splitlines(keepends=True)
    # Alpha-rename common fixture-local function names on every invocation.
    # Equal-length ASCII replacements keep independent range oracles valid.
    names = {name: ''.join(secrets.choice(string.ascii_lowercase) for _ in name)
             for name in ('inspect', 'check', 'select')}
    occupied = {t.string for t in tokenize.generate_tokens(io.StringIO(source).readline)
                if t.type == tokenize.NAME}
    occupied.update(keyword.kwlist)
    occupied.update(dir(builtins))
    for name in names:
        for _ in range(32):
            if names[name] not in occupied:
                break
            names[name] = ''.join(secrets.choice(string.ascii_lowercase) for _ in name)
        else:
            raise AssertionError('Could not allocate an independent fixture identifier')
        occupied.add(names[name])
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT and (
                token.string.startswith('# error: ') or
                (token.string.startswith('# type: ') and
                 not token.string.startswith('# type: ignore'))):
            line, start = token.start
            end = token.end[1]
            lines[line - 1] = lines[line - 1][:start].rstrip(' \t') + lines[line - 1][end:]
        elif token.type == tokenize.NAME and token.string in names:
            line, start = token.start
            end = token.end[1]
            lines[line - 1] = lines[line - 1][:start] + names[token.string] + lines[line - 1][end:]
    return ''.join(lines)


def expression_type(text):
    """Compare the Contract's type display spellings without changing meaning."""
    text = text.strip().removeprefix('typing.')

    def union(items):
        members = set()
        for item in items:
            if isinstance(item, tuple) and item[0] == 'union':
                members.update(item[1])
            else:
                members.add(item)
        assert members, text
        return next(iter(members)) if len(members) == 1 else ('union', frozenset(members))

    def split(value, delimiter):
        depth = 0
        quote = None
        escaped = False
        parts, start = [], 0
        for i, char in enumerate(value):
            if quote:
                if escaped:
                    escaped = False
                elif char == chr(92):
                    escaped = True
                elif char == quote:
                    quote = None
            elif char in "\"'":
                quote = char
            elif char in '[(':
                depth += 1
            elif char in '])':
                depth -= 1
            elif char == delimiter and depth == 0:
                parts.append(value[start:i].strip())
                start = i + 1
        return parts + [value[start:].strip()]

    # Parse a callable before its result union, whose bar does not separate
    # alternatives of the whole callable.
    arrow = split(text, '>')
    if text.startswith('(') and len(arrow) > 1 and arrow[0].endswith(') -'):
        parameters = arrow[0][1:-3]
        args = []
        for parameter in split(parameters, ',') if parameters else []:
            label, separator, annotation = parameter.partition(':')
            args.append((label.strip(), expression_type(annotation) if separator else None))
        return ('callable', (tuple(args), expression_type('>'.join(arrow[1:]))))
    alternatives = split(text, '|')
    if len(alternatives) > 1:
        return union(expression_type(p) for p in alternatives)
    if '[' in text and text.endswith(']'):
        name, args = text.split('[', 1)
        name = name.strip().removeprefix('typing.')
        parts = split(args[:-1], ',')
        if name == 'Literal':
            def literal(part):
                try:
                    value = ast.literal_eval(part)
                except (ValueError, SyntaxError):
                    return ('literal', part)  # An enum member's qualified name.
                return ('literal', (type(value).__name__, value))
            return union(literal(part) for part in parts)
        items = tuple(expression_type(p) for p in parts)
        if name == 'Union':
            return union(items)
        if name == 'Optional':
            return union((*items, 'None'))
        name = {'List': 'list', 'Set': 'set', 'Dict': 'dict', 'Tuple': 'tuple', 'Type': 'type'}.get(name, name)
        return (name, items)
    return 'Never' if text == 'NoReturn' else text


def expression_case(source, settings=None, *, diagnostic_locations=None):
    source = textwrap.dedent(source).strip() + '\n'
    expected_errors = {}
    expected_types = {}
    for line, text in enumerate(source.splitlines()):
        if '# error: ' in text:
            expected_errors[line] = text.split('# error: ')[1].split(',')
        if '# type: ' in text:
            expected_types[line] = text.split('# type: ')[1]
    # A conflict belongs to both declarations. Where the public behavior does
    # not select one of them, keep the required diagnostic but accept either
    # independently located declaration. Each group covers one required issue.
    locations = {}
    for rule, markers in (diagnostic_locations or {}).items():
        assert sum(rule in rules for rules in expected_errors.values()) == 1, rule
        locations[rule] = set()
        for marker in markers:
            matches = [line for line, text in enumerate(source.splitlines()) if marker in text]
            assert len(matches) == 1, (marker, matches)
            locations[rule].add(matches[0])
    with project({'main.py': fixture_program(source)}) as root:
        report = diagnostic_run(root, {'reportMissingModuleSource': 'none', **(settings or {})},
                                status=1 if expected_errors else 0)
        actual_errors = set()
        for d in report['generalDiagnostics']:
            assert Path(d['file']) == root / 'main.py', report
            if d['severity'] == 'error':
                actual_errors.add((d['range']['start']['line'], d.get('rule')))
        alternatives = {(line, rule) for rule, lines in locations.items() for line in lines}
        assert all(line in expected_errors or (line, rule) in alternatives
                   for line, rule in actual_errors), report
        for line, rules in expected_errors.items():
            for rule in rules:
                matches = locations.get(rule, {line})
                # A pipe lists equivalent diagnostic categories for an issue
                # whose category the public documents do not select. Commas
                # still require every listed issue. "syntax" is uncategorized.
                categories = {None if name == 'syntax' else name for name in rule.split('|')}
                observed = [(candidate, category) for candidate in matches for category in categories
                            if (candidate, category) in actual_errors]
                assert observed, (line, rule, matches, report)
                for candidate, category in observed:
                    diagnostic_at(report, root, 'main.py', category, line=candidate)
        revealed = {}
        for d in report['generalDiagnostics']:
            if d['severity'] == 'information':
                match = revelation(d)
                assert match, d
                line = d['range']['start']['line']
                assert line not in revealed, report
                parsed = expression_type(match[1])
                if (settings or {}).get('typeCheckingMode') == 'off':
                    # Normalize gradual type atoms only. Literal payloads and
                    # user-defined names containing "Any" retain their meaning.
                    def gradual(value):
                        if value == 'Any':
                            return 'Unknown'
                        if value in ('list', 'set'):
                            return (value, ('Unknown',))
                        if isinstance(value, tuple):
                            name, args = value
                            if name == 'literal':
                                return value
                            converted = (gradual(arg) for arg in args)
                            return (name, frozenset(converted) if name == 'union' else tuple(converted))
                        return value
                    parsed = gradual(parsed)
                revealed[line] = parsed
        assert revealed == {line: expression_type(t) for line, t in expected_types.items()}, report
        return report
