# feature: F05
"""Acceptance tests for CSS transformation and target compatibility."""

import json

from _helpers import run_cli, run_command, temporary_project
from F02_helpers import F02_ROOT, f02_node
from F05_helpers import (
    F05_MODERN_SOURCE, F05_SUPPORT, f05_assert_features, f05_assert_legacy_color,
    f05_assert_lowered, f05_assert_modern, f05_color, f05_conditional_rules, f05_declarations,
    f05_flat_rule_selectors,
    f05_flat_selectors, f05_gradient_stops, f05_media_matches, f05_rules, f05_split, f05_tokens,
    f05_transform,
)


def test_f05_t01_css_preservation_and_unresolved_references():
    source = '''
@import "./missing-sheet.css" screen;
@future-mode orbital;
@future-block orbit { track: spiral; payload: "semi;brace}"; }
.card, #lead > .title {
  --spacing: 7px;
  margin-left: var(--spacing);
  future-property: orbit(3, "a;b");
  background-image: url("./missing-image.svg");
  color: red;
  color: blue;
}
@media print { .card { display: none; } }
.card { padding: 9px; }
'''
    expected = f05_rules(source)
    api_result = f05_transform(source)
    cli_result = run_cli([F02_ROOT / 'velnora', '--loader=css'], cwd=F02_ROOT, stdin=source)
    assert cli_result.returncode == 0, cli_result.stderr.decode()
    for code in (api_result['code'], cli_result.stdout.decode()):
        actual = f05_rules(code)
        # Ordered rules, component values and declarations include the unresolved
        # paths, unknown material, custom property and duplicate cascade entries.
        assert actual == expected
        declarations = f05_declarations(actual[3][1])
        assert declarations[-2:] == [('color', ('red',)), ('color', ('blue',))]


def test_f05_t02_browser_lowering_and_nonbrowser_targets():
    old_browser = f05_transform(F05_MODERN_SOURCE, target='chrome49')
    f05_assert_lowered(old_browser['code'], prefixed=True)
    # Multiple parent and child alternatives must all survive expansion, with the
    # parent substituted wherever "&" appears (suffix, prefix, compound, nested).
    combinations = f05_transform('.a,.b { & > .c, & > .d { padding: 13px; } }', target='chrome49')
    selectors = []
    for prelude, body in f05_rules(combinations['code']):
        if body == ():
            continue  # An empty intermediate rule has no effect.
        assert f05_declarations(body) == [('padding', ('13px',))]
        selectors.extend(f05_split(prelude, ','))
    assert len(selectors) == 4
    assert set(selectors) == {f05_tokens(f'.{p} > .{c}') for p in ('a', 'b') for c in ('c', 'd')}
    placements = f05_transform(
        '.a,.x { order: 0; &:hover { order: 1; } .b & { order: 2; } & .c { & .d { order: 3; } }'
        ' .e { order: 5; } &.f, &.g { order: 6; } }', target='chrome49')
    expected = [
        (0, ['.a', '.x']), (1, ['.a:hover', '.x:hover']), (2, ['.b .a', '.b .x']),
        (3, ['.a .c .d', '.x .c .d']), (5, ['.a .e', '.x .e']), (6, ['.a.f', '.a.g', '.x.f', '.x.g']),
    ]
    observed = {}
    for rule_selectors, body in f05_flat_rule_selectors(placements['code']):
        declarations = f05_declarations(body)
        if not declarations:
            continue  # An empty intermediate rule has no effect.
        assert len(declarations) == 1 and declarations[0][0] == 'order', declarations
        observed.setdefault(int(declarations[0][1][0]), []).extend(rule_selectors)
    # Cascade order of the nested rules follows the source.
    assert list(observed) == [order for order, _ in expected]
    for order, wanted in expected:
        assert sorted(observed[order]) == sorted(f05_flat_selectors(','.join(wanted) + '{}')), order
    # Only the target changes: all modern syntax remains for non-browser targets.
    for target in ('es2015', 'node8'):
        result = f05_transform(F05_MODERN_SOURCE, target=target)
        f05_assert_modern(result['code'])
    # Browsers that support some listed constructs: only the missing ones are
    # adapted, the supported ones remain, and each browser's own prefix is added.
    # Several targets jointly require what the least capable one lacks, and a
    # language-edition target in the list adds no CSS restriction.
    partial = {'nesting', 'hwb', 'inset-property', 'media-range', 'gradient-double-position'}
    for target, lowered, prefixes in (
        ('firefox60', partial, ('moz',)),
        (['chrome120', 'firefox60'], partial, ('moz',)),
        ('safari12', partial | {'modern-rgb-hsl'}, ('webkit',)),
        (['es2015', 'safari12'], partial | {'modern-rgb-hsl'}, ('webkit',)),
    ):
        result = f05_transform(F05_MODERN_SOURCE, target=target)
        f05_assert_features(result['code'], lowered, prefixes=prefixes)
    # Further forms of the same requirement, kept in one measurement.
    _check_f05_t06_lowering_covers_every_form_of_each_construct()
    # Further forms of the same requirement, kept in one measurement.
    _check_f05_t07_nesting_inside_conditions_relative_and_repeated_parents()


def _check_f05_t06_lowering_covers_every_form_of_each_construct():
    """Each listed construct is adapted in all of its forms, not one sample spelling."""
    # The source spelling is read by the independent color reader, so each expected
    # meaning is computed from the input: every hue, alpha and channel must matter.
    colors = ['#11223344', '#abcd', '#aBcDeF80', '#12345600', 'rgb(1 2 3)', 'rgb(100% 0% 50%)',
              'rgb(100% 0% 50% / 25%)', 'rgba(10 20 30 / 0.75)', 'hsl(210 50% 40%)',
              'hsl(210deg 50% 40% / 0.25)', 'hsla(30 80% 60% / 75%)', 'hsl(0.5turn 50% 40%)',
              'hwb(210 20% 30%)', 'hwb(120 10% 10% / 25%)', 'hwb(300 10% 0%)', 'hwb(90 60% 60%)',
              'hwb(0.5turn 20% 30%)', 'hwb(45deg 5% 15% / 0.5)']
    source = ''.join(f'.c{i} {{ color: {color}; }}\n' for i, color in enumerate(colors))
    rules = f05_rules(f05_transform(source, target='chrome49')['code'])
    assert [rule[0] for rule in rules] == [f05_tokens(f'.c{i}') for i in range(len(colors))]
    for (_, body), color in zip(rules, colors):
        declarations = f05_declarations(body)
        assert len(declarations) == 1 and declarations[0][0] == 'color', color
        f05_assert_legacy_color(declarations[0][1], f05_color(f05_tokens(color)))

    # A color-valued declaration needs adapting whichever property carries it.
    meaning = f05_color(f05_tokens('#1238'))
    properties = ['fill', 'stroke', 'caret-color', 'border-top-color', 'text-decoration-color', 'background']
    source = '.p { ' + ' '.join(f'{name}: #1238;' for name in properties) + ' box-shadow: 0 0 1px #1238; }'
    values = dict(f05_declarations(f05_rules(f05_transform(source, target='chrome49')['code'])[0][1]))
    for name in properties:
        f05_assert_legacy_color(values[name], meaning)
    # Lengths and color may come in either order in this shorthand.
    shadow = values['box-shadow']
    assert shadow[:3] == ('0', '0', '1px') or shadow[-3:] == ('0', '0', '1px')
    f05_assert_legacy_color(shadow[3:] if shadow[:3] == ('0', '0', '1px') else shadow[:-3], meaning)

    # All shorthand arities map to the right sides; importance is part of the meaning.
    for value, sides in (('1px', '1px 1px 1px 1px'), ('1px 2px', '1px 2px 1px 2px'),
                         ('1px 2px 3px', '1px 2px 3px 2px'), ('1px 2px 3px 4px', '1px 2px 3px 4px')):
        declarations = f05_declarations(f05_rules(
            f05_transform(f'.i {{ inset: {value}; }}', target='chrome49')['code'])[0][1])
        assert dict(declarations) == {
            side: (length,) for side, length in zip(('top', 'right', 'bottom', 'left'), sides.split())}
    important = dict(f05_declarations(f05_rules(
        f05_transform('.i { inset: 5px !important; }', target='chrome49')['code'])[0][1]))
    assert set(important) == {'top', 'right', 'bottom', 'left'}
    assert all(value == f05_tokens('5px !important') for value in important.values())

    # Lowered media queries are evaluated, not compared with one spelling, on both
    # sides of each boundary, for every comparison direction, feature and interval.
    for query, feature, truth in (
        ('(width >= 600px)', 'width', lambda v: v >= 600),
        ('(width <= 700px)', 'width', lambda v: v <= 700),
        ('(600px <= width)', 'width', lambda v: v >= 600),
        ('(700px >= width)', 'width', lambda v: v <= 700),
        ('(width > 600px)', 'width', lambda v: v > 600),
        ('(width < 600px)', 'width', lambda v: v < 600),
        ('(height >= 300px)', 'height', lambda v: v >= 300),
        ('(400px <= width <= 700px)', 'width', lambda v: 400 <= v <= 700),
        ('(400px < width < 700px)', 'width', lambda v: 400 < v < 700),
        ('screen and (width >= 600px)', 'width', lambda v: v >= 600),
    ):
        rules = f05_rules(f05_transform(f'@media {query} {{ .m {{ top: 0; }} }}', target='chrome49')['code'])
        assert len(rules) == 1 and rules[0][0][:2] == ('@', 'media'), query
        assert f05_rules(rules[0][1])[0][0] == f05_tokens('.m')
        for probe in (299, 300, 301, 399, 400, 401, 599, 600, 601, 699, 700, 701, 900):
            for medium in ('screen', 'print'):
                expected = truth(probe) and (not query.startswith('screen') or medium == 'screen')
                assert f05_media_matches(rules[0][0][2:], {feature: probe, 'medium': medium}) == expected, (query, probe, medium)

    # Double positions are split in every gradient form and stop, wherever the
    # gradient appears, and colors inside the stops are adapted as well.
    for name, prefix, function in (
        ('background-image', '', 'radial-gradient'),
        ('background-image', '', 'conic-gradient'),
        ('background-image', 'to right, ', 'repeating-linear-gradient'),
        ('background-image', '', 'repeating-radial-gradient'),
        ('background', '', 'linear-gradient'),
        ('mask-image', '', 'linear-gradient'),
    ):
        prefix = 'from 0deg, ' if function == 'conic-gradient' else prefix
        source = f'.g {{ {name}: {function}({prefix}#1238 10% 30%, red 40%, blue 70% 90%); }}'
        values = dict(f05_declarations(f05_rules(f05_transform(source, target='chrome49')['code'])[0][1]))
        assert values[name][0] == function
        stops = f05_gradient_stops(values[name])
        assert [positions for _, positions in stops] == [
            ('10%',), ('30%',), ('40%',), ('70%',), ('90%',)], source
        for (color, _), expected in zip(stops, ('#1238', '#1238', 'red', 'blue', 'blue')):
            f05_assert_legacy_color(color, f05_color(f05_tokens(expected)))

    # A selected browser's prefix is included for each property that needs one, with
    # the declared value, next to the retained unprefixed declaration.
    for target, name, prefix, value in (
        ('chrome49', 'appearance', 'webkit', 'none'), ('firefox60', 'appearance', 'moz', 'none'),
        ('chrome49', 'mask-image', 'webkit', 'none'), ('safari12', 'backdrop-filter', 'webkit', 'blur(1px)'),
    ):
        values = dict(f05_declarations(f05_rules(
            f05_transform(f'.v {{ {name}: {value}; }}', target=target)['code'])[0][1]))
        assert values[f'-{prefix}-{name}'] == f05_tokens(value), (target, name)
        assert values[name] == f05_tokens(value), (target, name)
    # Non-browser targets impose none of these adaptations on any construct above.
    for target in ('es2015', 'node8'):
        kept = '.k { color: hwb(210 20% 30%); inset: 1px; } @media (width <= 700px) { .k { top: 0; } }'
        rules = f05_rules(f05_transform(kept, target=target)['code'])
        values = dict(f05_declarations(rules[0][1]))
        assert values['color'][0].lower() == 'hwb' and values['inset'] == ('1px',)
        assert f05_color(values['color']) == f05_color(f05_tokens('hwb(210 20% 30%)'))
        assert rules[1][0] == f05_tokens('@media (width <= 700px)')


def _check_f05_t07_nesting_inside_conditions_relative_and_repeated_parents():
    """Lowering nesting keeps the meaning of each non-trivial nesting position."""
    code = f05_transform(
        '.a,.b { order: 0; @media print { order: 1; &:hover { order: 2; } }'
        ' @supports (display: grid) { order: 3; .c & { order: 4; } }'
        ' > .r { order: 5; } + .s { order: 6; } & + & { order: 7; } .t { order: 8; & .u { order: 9; } } }',
        target='chrome49')['code']
    observed = {}
    for conditions, selectors, body in f05_conditional_rules(code):
        declarations = f05_declarations(body)
        if declarations:
            assert len(declarations) == 1 and declarations[0][0] == 'order', declarations
            observed.setdefault((int(declarations[0][1][0]), conditions), []).extend(selectors)
    media = (f05_tokens('@media print'),)
    supports = (f05_tokens('@supports (display: grid)'),)
    cross = ','.join(f'.{x} + .{y}' for x in 'ab' for y in 'ab')
    expected = {
        (0, ()): '.a,.b', (1, media): '.a,.b', (2, media): '.a:hover,.b:hover',
        (3, supports): '.a,.b', (4, supports): '.c .a,.c .b', (5, ()): '.a > .r,.b > .r',
        (6, ()): '.a + .s,.b + .s', (7, ()): cross,
        (8, ()): '.a .t,.b .t', (9, ()): '.a .t .u,.b .t .u',
    }
    assert set(observed) == set(expected)
    # Cascade order of the nested rules follows the source.
    assert [order for order, _ in observed] == sorted(order for order, _ in expected)
    for key, selectors in expected.items():
        assert sorted(observed[key]) == sorted(f05_flat_selectors(selectors + '{}')), key


def test_f05_t03_supported_targets_and_support_overrides():
    modern_browser = f05_transform(F05_MODERN_SOURCE, target='chrome120')
    f05_assert_modern(modern_browser['code'])
    forced_lowering = f05_transform(F05_MODERN_SOURCE, target='chrome120', supported=F05_SUPPORT)
    f05_assert_lowered(forced_lowering['code'], prefixed=False)
    forced_preservation = f05_transform(
        F05_MODERN_SOURCE, target='chrome49',
        supported={feature: True for feature in F05_SUPPORT},
    )
    f05_assert_modern(forced_preservation['code'])
    # Per-feature overrides, in both directions, change exactly that feature's
    # decision; every other construct keeps its browser-derived decision.
    for feature in F05_SUPPORT:
        result = f05_transform(F05_MODERN_SOURCE, target='chrome49', supported={feature: True})
        f05_assert_features(result['code'], set(F05_SUPPORT) - {feature}, prefixes=('webkit',))
        result = f05_transform(F05_MODERN_SOURCE, target='chrome120', supported={feature: False})
        f05_assert_features(result['code'], {feature})


def test_f05_t04_selector_expansion_limits():
    results = f02_node(r'''
const results=[];
const list=(n,f)=>Array.from({length:n},(_,i)=>f(i)).join(',');
// The first family has one class per alternative. The second keeps the
// alternative count below the bound while crossing the class-occurrence bound.
// The product families reach the bounds only through parent x child
// multiplication, with each list far below the bound on its own.
const cases=[];
for (const total of [65279,65280,65281]) {
  for (const kind of ['alternatives','occurrences']) {
    let source;
    if (kind==='alternatives') {
      source=list(total,i=>'.c'+i)+' { & { color: red; } }';
    } else {
      const children=Array.from({length:Math.floor(total/2)},(_,i)=>'&.c'+i);
      if (total%2) children.push('&');
      source='.root { '+children.join(',')+' { color: red; } }';
    }
    cases.push({kind,total,source,fails:total>65280});
  }
}
// parents x children: 255x256 = 65280 alternatives and class occurrences.
for (const [parents,children] of [[255,256],[256,256]]) {
  cases.push({kind:'product-alternatives',parents,children,fails:parents*children>65280,
    source:list(parents,i=>'.p'+i)+' { '+list(children,i=>'& t'+i)+' { color: red; } }'});
}
// 128 alternatives x 255 children with two classes each: 32640 alternatives, 65280 occurrences.
for (const [parents,children] of [[128,255],[128,256]]) {
  cases.push({kind:'product-occurrences',parents,children,fails:parents*children*2>65280,
    source:list(parents,i=>'.p'+i)+' { '+list(children,i=>'&.c'+i)+' { color: red; } }'});
}
// A rule that is already large is not an expansion and stays acceptable.
cases.push({kind:'unexpanded',total:65281,fails:false,source:list(65281,i=>'.c'+i)+' { color: red; }'});
// A class-free single parent increases neither count, so a nested rule that is
// large by itself is not refused by the rule about increases.
cases.push({kind:'same-alternatives',total:65281,fails:false,source:'div { '+list(65281,i=>'& t'+i)+' { color: red; } }'});
cases.push({kind:'same-occurrences',total:65281,fails:false,source:'div { '+list(65281,i=>'& .c'+i)+' { color: red; } }'});
// Three nesting levels multiply: 15 x 64 x 68 = 65280 and 16 x 64 x 64 = 65536.
for (const [p,q,r] of [[15,64,68],[16,64,64]]) {
  cases.push({kind:'three-levels',p,q,r,fails:p*q*r>65280,
    source:list(p,i=>'.p'+i)+' { '+list(q,i=>'& t'+i)+' { '+list(r,i=>'& u'+i)+' { color: red; } } }'});
}
// Two parent references are two dimensions, 180 x 180 x 2 = 64800 and 181 x 181 x 2 = 65522.
for (const parents of [180,181]) {
  cases.push({kind:'two-references',parents,fails:parents*parents*2>65280,
    source:list(parents,i=>'.p'+i)+' { & + & { color: red; } }'});
}
// The bounds apply to one rule: rules that are each within them may exceed them together.
cases.push({kind:'separate-rules',fails:false,
  source:[0,1].map(k=>list(40000,i=>'.a'+k+'_'+i)+' { & { color: red; } }').join(' ')});
for (const c of cases) {
  const {source,...result}=c;
  if (!c.fails) {
    const r=await api.transform(source,{loader:'css',target:'chrome49'});
    results.push({...result,code:r.code});
  } else {
    const e=await rejected(()=>api.transform(source,{loader:'css',target:'chrome49'}));
    results.push({...result,errors:e.errors.map(d=>({text:d.text,location:d.location && {line:d.location.line}}))});
  }
}
// With nesting support there is no expansion, so the same large input succeeds.
const kept=await api.transform(list(65281,i=>'.c'+i)+' { & { color: red; } }',{loader:'css',target:'chrome120'});
results.push({kind:'kept',fails:false,code:kept.code});
console.log(JSON.stringify(results));
''')
    assert len(results) == 19
    for result in results:
        kind = result['kind']
        if result['fails']:
            assert 'code' not in result and result['errors']
            assert all(d['text'] and d['location']['line'] == 1 for d in result['errors'])
            continue
        if kind == 'kept':
            rules = f05_rules(result['code'])
            assert len(rules) == 1 and len(f05_split(rules[0][0], ',')) == 65281
            # A bare "&" block may stay nested or be folded into its parent.
            nested = f05_rules(rules[0][1])
            assert len(nested) == 1
            if nested[0][1] is None:
                assert nested[0][0] == ('color', ':', 'red')
            else:
                assert nested[0][0] == ('&',)
                assert f05_declarations(nested[0][1]) == [('color', ('red',))]
            continue
        # An empty intermediate rule has no effect, so only rules with content count.
        selectors = []
        for rule_selectors, body in f05_flat_rule_selectors(result['code']):
            if body == ():
                continue
            assert f05_declarations(body) == [('color', ('red',))]
            selectors.extend(rule_selectors)
        assert all('&' not in selector for selector in selectors)
        if kind == 'same-alternatives':
            expected = {('div', ' ', f't{i}') for i in range(result['total'])}
            assert len(selectors) == len(expected) and set(selectors) == expected
            continue
        if kind == 'same-occurrences':
            expected = {('div', ' ', '.', f'c{i}') for i in range(result['total'])}
            assert len(selectors) == len(expected) and set(selectors) == expected
            continue
        if kind == 'three-levels':
            expected = {('.', f'p{p}', ' ', f't{q}', ' ', f'u{r}') for p in range(result['p'])
                        for q in range(result['q']) for r in range(result['r'])}
            assert len(expected) == 65280
            assert len(selectors) == len(expected) and set(selectors) == expected
            continue
        if kind == 'two-references':
            expected = {('.', f'p{x}', '+', '.', f'p{y}') for x in range(result['parents'])
                        for y in range(result['parents'])}
            assert len(selectors) == len(expected) and set(selectors) == expected
            continue
        if kind == 'separate-rules':
            expected = {('.', f'a{k}_{i}') for k in range(2) for i in range(40000)}
            assert len(selectors) == len(expected) and set(selectors) == expected
            continue
        if kind in ('alternatives', 'unexpanded'):
            total = result['total']
            expected = {('.', f'c{i}') for i in range(total)}
        elif kind == 'occurrences':
            total = result['total']
            expected = {('.', 'root', '.', f'c{i}') for i in range(total // 2)}
            if total % 2:
                expected.add(('.', 'root'))
        elif kind == 'product-alternatives':
            expected = {('.', f'p{p}', ' ', f't{c}')
                        for p in range(result['parents']) for c in range(result['children'])}
            total = len(expected)
            assert total == 65280
        else:
            expected = {('.', f'p{p}', '.', f'c{c}')
                        for p in range(result['parents']) for c in range(result['children'])}
            total = 2 * len(expected)
            assert total == 65280
        assert len(selectors) == len(expected)
        assert set(selectors) == expected
        class_occurrences = sum(selector.count('.') for selector in selectors)
        assert class_occurrences == total


def test_f05_t05_missing_class_identifier_warns_and_recovers():
    # The defect is on a later line and valid rules surround it. Whether the
    # malformed rule itself is retained or dropped is a recovery choice; the
    # valid rules must survive in order and the warning must locate the defect.
    source = '.before { order: 1; }\n\n. { color: red; }\n.survivor { padding: 11px; }'
    compound = '.head { order: 2; }\n.tail. { color: red; }\n.next { order: 3; }'

    # The marker can be followed by anything other than an identifier.
    pseudo = '.first { order: 4; }\n.:hover { color: red; }\n.last { order: 5; }'
    descendant = '.first { order: 6; }\n. .x { color: red; }\n.last { order: 7; }'
    listed = '.first { order: 8; }\n.ok, . { color: red; }\n.last { order: 9; }'

    def assert_recovered(code, text):
        rules = f05_rules(code)
        lines = text.split('\n')
        valid = f05_rules(lines[0]) + f05_rules(lines[-1])
        assert len(valid) == 2
        assert [rule for rule in rules if rule in valid] == valid

    for text, line in ((source, 3), (compound, 2), (pseudo, 2), (descendant, 2), (listed, 2)):
        result = f05_transform(text, sourcefile='recovery.css')
        assert_recovered(result['code'], text)
        assert any(w['id'] == 'css-syntax-error' and w['location']['line'] == line
                   and w['location']['file'] == 'recovery.css' for w in result['warnings'])
    # Well-formed classes, including an escaped dot, do not trigger the warning.
    clean = f05_transform('.a.b { order: 1; }\n.c\\.d { order: 2; }', sourcefile='recovery.css')
    assert clean['warnings'] == []
    # Exercise the same recovery through the public Go entry, not parser internals.
    go_source = r'''
package main
import (
  "encoding/json"
  "os"
  "github.com/velnora-maintainers/velnora/pkg/api"
)
func main() {
  r := api.Transform(os.Args[1], api.TransformOptions{Loader:api.LoaderCSS, Sourcefile:"recovery.css"})
  warnings := []map[string]interface{}{}
  for _, w := range r.Warnings {
    warnings = append(warnings, map[string]interface{}{"id":w.ID,"line":w.Location.Line})
  }
  if err := json.NewEncoder(os.Stdout).Encode(map[string]interface{}{
    "code":string(r.Code),"errors":len(r.Errors),"warnings":warnings,
  }); err != nil { panic(err) }
}
'''
    with temporary_project({'main.go': go_source}) as project:
        go = run_command(['go', 'run', project / 'main.go', source], cwd=F02_ROOT)
    assert go.returncode == 0, go.stderr.decode()
    observed = json.loads(go.stdout)
    assert observed['errors'] == 0
    assert_recovered(observed['code'], source)
    assert any(w['id'] == 'css-syntax-error' and w['line'] == 3 for w in observed['warnings'])
