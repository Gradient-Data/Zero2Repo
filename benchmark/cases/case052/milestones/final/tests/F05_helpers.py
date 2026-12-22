# feature: F05
"""CSS structural observations layered on the existing product driver."""

import colorsys
import json
import math
import re

from F02_helpers import f02_node


def f05_transform(source, **options):
    """Consume the real asynchronous transform result, preserving diagnostics."""
    return f02_node(
        'const r = await api.transform(' + json.dumps(source) + ', '
        + json.dumps({'loader': 'css', **options}) + ');'
        + 'console.log(JSON.stringify({code:r.code,warnings:r.warnings}));'
    )


# This lexer observes CSS component values, not the product's transformation.
# Strings, comments and balanced blocks are consumed before structural separators.
_F05_LEX = re.compile(
    r'(?P<space>\s+)|(?P<comment>/\*[\s\S]*?\*/)|'
    r'''(?P<string>"(?:\\[\s\S]|[^"\\])*"|'(?:\\[\s\S]|[^'\\])*')|'''
    r'(?P<hash>\#[\w-]+)|'
    r'(?P<number>[+-]?(?:\d*\.\d+|\d+)(?:[eE][+-]?\d+)?(?:%|[a-zA-Z]+)?)|'
    r'(?P<ident>(?:--|-?[a-zA-Z_])(?:[\w-]|\\[\s\S])*)|(?P<punct>[^\s])'
)


def f05_tokens(text, *, keep_space=False):
    """Return balanced CSS component values independent of whitespace/quotes."""
    flat = []
    for match in _F05_LEX.finditer(text):
        kind, value = match.lastgroup, match.group()
        if kind in ('space', 'comment'):
            if keep_space and kind == 'space':
                flat.append(' ')
            continue
        if kind == 'string':
            value = re.sub(
                r'\\([0-9a-fA-F]{1,6})\s?|\\([^\n])',
                lambda m: chr(int(m[1], 16)) if m[1] else m[2], value[1:-1],
            )
            flat.append(('string', value))
        else:
            flat.append(value)
    position = 0

    def block(end=None):
        nonlocal position
        result = []
        while position < len(flat):
            value = flat[position]
            position += 1
            if value == end:
                if end == '}' and result and result[-1] == ';':
                    result.pop()
                return tuple(result)
            if isinstance(value, str) and value in ('(', '[', '{'):
                closing = {'(': ')', '[': ']', '{': '}'}[value]
                contents = block(closing)
                if value == '(' and result and result[-1] == 'url':
                    result.pop()
                    if len(contents) == 1 and isinstance(contents[0], tuple) and contents[0][0] == 'string':
                        address = contents[0][1]
                    else:
                        assert all(isinstance(t, str) for t in contents), contents
                        address = ''.join(contents)
                    result.append(('url', address))
                else:
                    result.append((value, contents))
            else:
                assert value not in (')', ']', '}'), 'Unbalanced CSS output'
                result.append(value)
        assert end is None, 'Unclosed CSS block'
        return tuple(result)

    return block()


def f05_rules(components):
    """Read ordered rules as (prelude, optional block) pairs."""
    if isinstance(components, str):
        components = f05_tokens(components)
    rules, prelude = [], []
    for token in components:
        if isinstance(token, tuple) and token[0] == '{':
            assert prelude, 'Rule without prelude'
            rules.append((tuple(prelude), token[1]))
            prelude = []
        elif token == ';':
            if prelude:
                rules.append((tuple(prelude), None))
            prelude = []
        else:
            prelude.append(token)
    assert not prelude, 'Unterminated CSS rule'
    return rules


def f05_split(components, separator):
    """Split only at separators outside strings and balanced blocks."""
    parts, part = [], []
    for token in components:
        if token == separator:
            parts.append(tuple(part))
            part = []
        else:
            part.append(token)
    parts.append(tuple(part))
    return parts


def f05_declarations(body):
    """Read ordered declarations, rejecting unparsed nested rules."""
    declarations = []
    for item in f05_split(body, ';'):
        if not item:
            continue
        assert len(item) >= 3 and item[1] == ':', item
        assert not any(isinstance(t, tuple) and t[0] == '{' for t in item), item
        declarations.append((item[0], item[2:]))
    return declarations


def f05_color(value):
    """Interpret ordinary CSS color values independently of output spelling."""
    if value and isinstance(value[0], str):
        value = (value[0].lower(), *value[1:])
    if len(value) == 1 and isinstance(value[0], str) and value[0].startswith('#'):
        digits = value[0][1:]
        if len(digits) in (3, 4):
            digits = ''.join(c * 2 for c in digits)
        assert len(digits) in (6, 8)
        channels = [int(digits[i:i + 2], 16) / 255 for i in range(0, len(digits), 2)]
        return tuple(channels if len(channels) == 4 else channels + [1.0])
    names = {'red': (1, 0, 0, 1), 'blue': (0, 0, 1, 1), 'lime': (0, 1, 0, 1),
             'gray': (128 / 255, 128 / 255, 128 / 255, 1), 'grey': (128 / 255, 128 / 255, 128 / 255, 1)}
    if len(value) == 1 and value[0] in names:
        return names[value[0]]
    assert len(value) == 2 and value[1][0] == '(', value
    name, arguments = value[0], value[1][1]
    args = [t.lower() if isinstance(t, str) else t for t in arguments if t not in (',', '/')]
    assert name in ('rgb', 'rgba', 'hsl', 'hsla', 'hwb'), value
    assert len(args) in (3, 4), value
    alpha = 1.0 if len(args) == 3 else f05_number(args[3], 1)
    if name in ('rgb', 'rgba'):
        rgb = tuple(f05_number(t, 255) / 255 for t in args[:3])
    else:
        hue = _f05_hue_turns(args[0])
        if name == 'hwb':
            white, black = f05_number(args[1], 1), f05_number(args[2], 1)
            if white + black >= 1:
                # CSS Color: an over-full whiteness and blackness is a normalized gray.
                rgb = (white / (white + black),) * 3
            else:
                pure = colorsys.hsv_to_rgb(hue, 1, 1)
                rgb = tuple(c * (1 - white - black) + white for c in pure)
        else:
            rgb = colorsys.hls_to_rgb(hue, f05_number(args[2], 1), f05_number(args[1], 1))
    return (*rgb, alpha)


def _f05_hue_turns(token):
    """Read a CSS hue in any angle unit as a fraction of a full turn."""
    for unit, per_turn in (('grad', 400), ('turn', 1), ('rad', 2 * math.pi), ('deg', 360)):
        if token.endswith(unit):
            return float(token[:-len(unit)]) / per_turn % 1
    return float(token) / 360 % 1


def f05_number(token, percent_scale):
    return float(token[:-1]) * percent_scale / 100 if token.endswith('%') else float(token)


def f05_assert_color(actual, expected):
    # Allow one 8-bit channel step for the reference's decimal/hex rounding.
    observed = f05_color(actual)
    assert all(abs(a - b) <= 1 / 255 for a, b in zip(observed, expected)), (observed, expected)


F05_MODERN_SOURCE = '''
.panel { & > .item {
  color: #1238;
  background-color: rgb(12 34 56 / 50%);
  border-color: hsl(120 100% 25% / 50%);
  outline-color: hwb(0 20% 30%);
  inset: 2px 4px 6px 8px;
  background-image: linear-gradient(red 10% 30%, blue 70% 90%);
  user-select: none;
} }
@media (width >= 600px) { .wide { color: red; } }
'''

F05_SUPPORT = {
    'nesting': False, 'hex-rgba': False, 'modern-rgb-hsl': False,
    'hwb': False, 'inset-property': False, 'media-range': False,
    'gradient-double-position': False,
}


def f05_assert_preserved_colors(values, features):
    for feature, property_name, expected in (
        ('hex-rgba', 'color', (17 / 255, 34 / 255, 51 / 255, 8 / 15)),
        ('modern-rgb-hsl', 'background-color', (12 / 255, 34 / 255, 56 / 255, 0.5)),
        ('modern-rgb-hsl', 'border-color', (0, 0.5, 0, 0.5)),
        ('hwb', 'outline-color', (0.7, 0.2, 0.2, 1)),
    ):
        if feature not in features:
            continue
        value = values[property_name]
        if feature == 'hex-rgba':
            assert len(value) == 1 and value[0].startswith('#') and len(value[0]) in (5, 9)
        else:
            assert len(value) == 2 and value[1][0] == '('
            if feature == 'modern-rgb-hsl':
                assert ',' not in value[1][1] and '/' in value[1][1]
            else:
                assert value[0].lower() == 'hwb'
            if property_name == 'background-color':
                assert value[0].lower() in ('rgb', 'rgba')
            elif property_name == 'border-color':
                assert value[0].lower() in ('hsl', 'hsla')
        f05_assert_color(value, expected)


def f05_assert_modern(code):
    """Compare preserved CSS structure and values without pinning formatting."""
    actual, expected = f05_rules(code), f05_rules(F05_MODERN_SOURCE)
    assert len(actual) == len(expected)
    assert actual[0][0] == expected[0][0]
    nested = f05_rules(actual[0][1])
    wanted_nested = f05_rules(expected[0][1])
    assert len(nested) == 1
    assert nested[0][0] == wanted_nested[0][0]
    declarations = f05_declarations(nested[0][1])
    # Vendor prefixes are allowed in addition to preserved declarations.
    values = dict(declarations)
    f05_assert_preserved_colors(values, F05_SUPPORT)
    color_properties = {'color', 'background-color', 'border-color', 'outline-color'}
    assert [(p, v) for p, v in declarations if p not in color_properties and not p.startswith('-webkit-')] == [
        (p, v) for p, v in f05_declarations(wanted_nested[0][1]) if p not in color_properties
    ]
    assert actual[1] == expected[1]


def f05_assert_lowered(code, *, prefixed):
    """Require every listed adaptation and its meaning on an old-browser path."""
    # An empty intermediate rule left by lowering has no effect.
    rules = [rule for rule in f05_rules(code) if rule[1] != ()]
    assert len(rules) == 2
    assert rules[0][0] == f05_tokens('.panel > .item')
    declarations = f05_declarations(rules[0][1])
    values = dict(declarations)
    for property_name, expected in (
        ('color', (17 / 255, 34 / 255, 51 / 255, 8 / 15)),
        ('background-color', (12 / 255, 34 / 255, 56 / 255, 0.5)),
        ('border-color', (0, 0.5, 0, 0.5)),
        ('outline-color', (0.7, 0.2, 0.2, 1)),
    ):
        value = values[property_name]
        # The colors must use syntax understood by the requested browser.
        assert not (len(value) == 1 and str(value[0]).startswith('#') and len(value[0]) in (5, 9))
        if len(value) == 2:
            assert value[0].lower() in ('rgb', 'rgba', 'hsl', 'hsla')
            assert ',' in value[1][1] and '/' not in value[1][1]
        f05_assert_color(value, expected)
    assert 'inset' not in values
    for side, length in zip(('top', 'right', 'bottom', 'left'), (2, 4, 6, 8)):
        assert values[side] == (f'{length}px',)
    gradient = values['background-image']
    assert gradient[0] == 'linear-gradient' and gradient[1][0] == '('
    stops = f05_split(gradient[1][1], ',')
    assert len(stops) == 4
    for stop, color, position in zip(stops, ((1, 0, 0, 1),) * 2 + ((0, 0, 1, 1),) * 2, (10, 30, 70, 90)):
        f05_assert_color(stop[:-1], color)
        assert stop[-1] == f'{position}%'
    if prefixed:
        assert values['-webkit-user-select'] == ('none',)
    assert values['user-select'] == ('none',)
    assert rules[1][0][:2] == ('@', 'media')
    assert all(f05_media_matches(rules[1][0][2:], {'width': width}) == (width >= 600)
               for width in (0, 599, 599.5, 600, 600.5, 601, 10000))
    media_rules = f05_rules(rules[1][1])
    assert len(media_rules) == 1 and media_rules[0][0] == f05_tokens('.wide')
    f05_assert_color(dict(f05_declarations(media_rules[0][1]))['color'], (1, 0, 0, 1))


_F05_COLOR_MEANINGS = (
    ('color', (17 / 255, 34 / 255, 51 / 255, 8 / 15)),
    ('background-color', (12 / 255, 34 / 255, 56 / 255, 0.5)),
    ('border-color', (0, 0.5, 0, 0.5)),
    ('outline-color', (0.7, 0.2, 0.2, 1)),
)


def f05_assert_features(code, lowered, *, prefixes=()):
    """Require exactly the ``lowered`` constructs of F05_MODERN_SOURCE to be adapted.

    Every other listed construct must be kept in its modern form; meanings are
    compared independently of spelling. ``prefixes`` lists vendor prefixes whose
    user-select declaration must be present in addition to the unprefixed one.
    """
    lowered = set(lowered)
    assert lowered <= set(F05_SUPPORT), lowered
    # An empty intermediate rule left by lowering has no effect.
    rules = [rule for rule in f05_rules(code) if rule[1] != ()]
    assert len(rules) == 2
    if 'nesting' in lowered:
        assert rules[0][0] == f05_tokens('.panel > .item')
        body = rules[0][1]
    else:
        assert rules[0][0] == f05_tokens('.panel')
        nested = f05_rules(rules[0][1])
        assert len(nested) == 1 and nested[0][0] == f05_tokens('& > .item')
        body = nested[0][1]
    values = dict(f05_declarations(body))
    f05_assert_preserved_colors(values, set(F05_SUPPORT) - lowered)
    for property_name, expected in _F05_COLOR_MEANINGS:
        value = values[property_name]
        f05_assert_color(value, expected)
        # An adapted color may use any other syntax the targets still support.
        if len(value) == 1 and value[0].startswith('#') and len(value[0]) in (5, 9):
            assert 'hex-rgba' not in lowered, (property_name, value)
        elif len(value) == 2 and value[0].lower() in ('rgb', 'rgba', 'hsl', 'hsla'):
            if 'modern-rgb-hsl' in lowered:
                assert ',' in value[1][1] and '/' not in value[1][1], (property_name, value)
        elif len(value) == 2 and value[0].lower() == 'hwb':
            assert 'hwb' not in lowered, (property_name, value)
    if 'inset-property' in lowered:
        assert 'inset' not in values
        for side, length in zip(('top', 'right', 'bottom', 'left'), (2, 4, 6, 8)):
            assert values[side] == (f'{length}px',)
    else:
        assert values['inset'] == f05_tokens('2px 4px 6px 8px')
        assert not {'top', 'right', 'bottom', 'left'} & set(values)
    gradient = values['background-image']
    if 'gradient-double-position' in lowered:
        assert gradient[0] == 'linear-gradient' and gradient[1][0] == '('
        stops = f05_split(gradient[1][1], ',')
        assert len(stops) == 4
        for stop, color, position in zip(stops, ((1, 0, 0, 1),) * 2 + ((0, 0, 1, 1),) * 2, (10, 30, 70, 90)):
            f05_assert_color(stop[:-1], color)
            assert stop[-1] == f'{position}%'
    else:
        assert gradient == f05_tokens('linear-gradient(red 10% 30%, blue 70% 90%)')
    assert values['user-select'] == ('none',)
    for prefix in prefixes:
        assert values[f'-{prefix}-user-select'] in ({('none',), ('-moz-none',)} if prefix == 'moz' else {('none',)}), (prefix, values)
    if 'media-range' in lowered:
        assert rules[1][0][:2] == ('@', 'media')
        assert all(f05_media_matches(rules[1][0][2:], {'width': width}) == (width >= 600)
                   for width in (0, 599, 599.5, 600, 600.5, 601, 10000))
    else:
        assert rules[1][0] == f05_tokens('@media (width >= 600px)')
    media_rules = f05_rules(rules[1][1])
    assert len(media_rules) == 1 and media_rules[0][0] == f05_tokens('.wide')
    f05_assert_color(dict(f05_declarations(media_rules[0][1]))['color'], (1, 0, 0, 1))


def f05_flat_selectors(code):
    """Read flat selector lists while retaining meaningful descendant spaces."""
    return [selector for selectors, _ in f05_flat_rule_selectors(code) for selector in selectors]


def f05_flat_rule_selectors(code):
    """Read flat rules as (selector list, body components), keeping descendant spaces."""
    rules, selectors, start, depth, body_start = [], None, 0, 0, 0
    for match in _F05_LEX.finditer(code):
        if match.lastgroup != 'punct':
            continue
        if match.group() == '{':
            assert depth == 0, 'Expected fully expanded flat CSS rules'
            tokens = f05_tokens(code[start:match.start()], keep_space=True)
            selectors = []
            for selector in f05_split(tokens, ','):
                meaningful = []
                for index, token in enumerate(selector):
                    if token == ' ':
                        if index == 0 or index == len(selector) - 1:
                            continue
                        before, after = selector[index - 1], selector[index + 1]
                        if before in (' ', '>', '+', '~') or after in (' ', '>', '+', '~'):
                            continue
                    meaningful.append(token)
                selectors.append(tuple(meaningful))
            depth += 1
            body_start = match.end()
        elif match.group() == '}':
            depth -= 1
            assert depth == 0
            rules.append((selectors, f05_tokens(code[body_start:match.start()])))
            start = match.end()
    assert depth == 0 and not code[start:].strip(), 'Unparsed CSS output'
    return rules


def f05_assert_legacy_color(value, expected):
    """Require a meaning-preserving color spelled only in syntax old browsers read."""
    assert len(value) in (1, 2), value
    if len(value) == 1 and value[0].startswith('#'):
        assert len(value[0]) in (4, 7), value
    elif len(value) == 2:
        name, arguments = value[0].lower(), value[1][1]
        assert name in ('rgb', 'rgba', 'hsl', 'hsla'), value
        assert '/' not in arguments, value
        parts = f05_split(arguments, ',')
        assert len(parts) == (4 if name.endswith('a') else 3), value
    f05_assert_color(value, expected)


def f05_gradient_stops(value):
    """Read gradient stops as (color tokens, positions), skipping a leading direction."""
    assert len(value) == 2 and value[1][0] == '(', value
    stops = f05_split(value[1][1], ',')
    first = stops[0][0]
    if isinstance(first, str) and (first in ('to', 'from', 'circle', 'ellipse', 'at') or first.endswith('deg')):
        stops = stops[1:]
    result = []
    for stop in stops:
        count = 0
        while count < len(stop) and isinstance(stop[-1 - count], str) and stop[-1 - count].endswith('%'):
            count += 1
        result.append((stop[:len(stop) - count], stop[len(stop) - count:]))
    return result


def _f05_media_term(term, values):
    assert isinstance(term, tuple) and term[0] == '(', term
    contents = term[1]
    if len(contents) == 3 and contents[1] == ':':
        name, value = contents[0].lower(), contents[2]
        assert value.endswith('px'), contents
        number = float(value[:-2])
        kind, _, feature = name.rpartition('-')
        assert kind in ('', 'min', 'max') and feature in values, contents
        actual = values[feature]
        return actual >= number if kind == 'min' else actual <= number if kind == 'max' else actual == number
    return f05_media_matches(contents, values)


def f05_media_matches(query, values):
    """Parse media lists, types and boolean conditions; evaluate the stated medium.

    FP-05.02 requires media-range conversion to retain the query's activation,
    including its medium. Adjacent terms without conjunctions are invalid.
    """
    tokens = list(query)
    parts = f05_split(tokens, ',')
    if len(parts) > 1:
        results = [f05_media_matches(part, values) for part in parts]
        return any(results)
    assert tokens, query
    negate = len(tokens) > 1 and tokens[0] == 'not' and isinstance(tokens[1], str)
    if negate or tokens[0] == 'only':
        tokens.pop(0)
    if tokens[0] == 'not' and len(tokens) == 2 and isinstance(tokens[1], tuple):
        return _f05_media_condition(tokens, values)
    if isinstance(tokens[0], str):
        medium = tokens.pop(0).lower()
        assert medium in ('all', 'screen', 'print'), query
        result = medium == 'all' or medium == values.get('medium', 'screen')
        if tokens:
            assert tokens.pop(0) == 'and' and tokens, query
            result = _f05_media_condition(tokens, values) and result
    else:
        result = _f05_media_condition(tokens, values)
    return not result if negate else result


def _f05_media_condition(tokens, values):
    if tokens[0] == 'not':
        assert len(tokens) == 2, tokens
        return not _f05_media_term(tokens[1], values)
    assert len(tokens) % 2 == 1, tokens
    terms = [_f05_media_term(tokens[i], values) for i in range(0, len(tokens), 2)]
    operators = tokens[1::2]
    assert all(op == 'and' for op in operators), tokens
    return all(terms)


def f05_conditional_rules(code, conditions=()):
    """Read flat rules inside at-rule blocks as (conditions, selector list, body)."""
    rules, depth, start, body = [], 0, 0, 0
    prelude = ''
    for match in _F05_LEX.finditer(code):
        if match.lastgroup != 'punct':
            continue
        if match.group() == '{':
            if depth == 0:
                prelude, body = code[start:match.start()], match.end()
            depth += 1
        elif match.group() == '}':
            depth -= 1
            if depth == 0:
                tokens = f05_tokens(prelude)
                if tokens[0] == '@':
                    rules.extend(f05_conditional_rules(code[body:match.start()], conditions + (tokens,)))
                else:
                    for selectors, components in f05_flat_rule_selectors(code[start:match.end()]):
                        rules.append((conditions, selectors, components))
                start = match.end()
    assert depth == 0 and not code[start:].strip(), 'Unparsed CSS output'
    return rules
