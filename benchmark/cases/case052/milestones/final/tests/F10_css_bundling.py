# feature: F10
"""Acceptance tests for stylesheet bundling, scoped names and composition."""

import base64
import json
import posixpath
from urllib.parse import unquote, unquote_to_bytes, urlsplit

from F05_helpers import f05_declarations, f05_rules, f05_tokens
from F09_helpers import f09_project
from F10_helpers import f10_ordered_styles, f10_project, f10_style_leaves


def test_f10_t01_import_order_conditions_external_and_missing():
    result = f10_project({
        'entry.css': '''@import "./external.css" layer(remote) supports(display: grid) screen;
@import "./first.css";
@import "./conditional.css" layer(theme) supports(display: grid) screen and (min-width: 640px);
.root { order: 4; }''',
        'first.css': '@import "./nested.css"; .first { order: 2; }',
        'nested.css': '.nested { order: 1; }',
        'conditional.css': '@import "./deep.css" (orientation: portrait); .conditional { order: 3; }',
        'deep.css': '.deep { order: 5; }',
    }, r'''
const options={bundle:true,entryPoints:['entry.css'],outfile:'styles.css',external:['./external.css']};
const result=await f06Build(options);
f06Put('broken.css','/* source context */\n  @import "./absent.css"; .survivor { order: 8; }');
await f10RejectAt(()=>f06Build({...options,entryPoints:['broken.css']}),
  'broken.css','./absent.css',['absent.css']);
console.log(JSON.stringify({css:f10CSS(result,'styles.css')}));
''')
    rules = f05_rules(result['css'])
    external = [(p, b) for p, b in rules if p[:2] == ('@', 'import')]
    assert len(external) == 1 and external[0][1] is None
    prelude = external[0][0]
    assert prelude[2][0] in ('string', 'url')
    assert posixpath.normpath(prelude[2][1]) == 'external.css'
    assert prelude[3:] == f05_tokens('layer(remote) supports(display: grid) screen')
    # Conditional-block nesting order may vary; the effective conditions may not.
    local = tuple(t for p, b in rules if p[:2] != ('@', 'import')
                  for t in (*p, ('{', b)))
    leaves = f10_style_leaves(local)
    names = ('nested', 'first', 'deep', 'conditional', 'root')
    assert [p for p, _, _ in leaves] == [f05_tokens('.' + n) for n in names]
    assert [d['order'] for _, d, _ in leaves] == [('1',), ('2',), ('5',), ('3',), ('4',)]
    assert all(not c for _, _, c in (leaves[0], leaves[1], leaves[4]))
    outer = [f05_tokens('@media screen and (min-width: 640px)'),
             f05_tokens('@supports (display: grid)'), f05_tokens('@layer theme')]
    assert sorted(leaves[3][2], key=repr) == sorted(outer, key=repr)
    # A condition on an import inside a conditionally imported sheet adds to,
    # and does not replace, the conditions inherited from the outer import.
    assert sorted(leaves[2][2], key=repr) == sorted(outer + [f05_tokens('@media (orientation: portrait)')], key=repr)
    # Further forms of the same requirement, kept in one measurement.
    _check_f10_t06_ordering_across_repeats_cycles_and_javascript()


def _check_f10_t06_ordering_across_repeats_cycles_and_javascript():
    """Cascade order follows CSS evaluation order, which is not first-seen order."""
    result = f10_project({
        # A repeated unconditional import takes effect at its last position.
        'repeat.css': '@import "./s.css"; @import "./o.css"; @import "./s.css"; .after { order: 3; }',
        's.css': '.shared { order: 1; }', 'o.css': '.other { order: 2; }',
        # Different conditions are different effects, so each one is retained.
        'both.css': '@import "./s.css" screen; @import "./s.css" print; .after { order: 3; }',
        # Each condition kind works alone, in url() and string forms.
        'single.css': '''@import url(./n1.css);
@import url("./n2.css") print;
@import "./n3.css" supports(display: flex);
@import "./n4.css" layer(outer.inner);
@import "./n5.css" layer;
@import "./la.css" layer(first);
@import "./lb.css" layer(second);
.after { order: 6; }''',
        'n1.css': '.n1 { order: 1; }', 'n2.css': '.n2 { order: 2; }', 'n3.css': '.n3 { order: 3; }',
        'n4.css': '.n4 { order: 4; }', 'n5.css': '.n5 { order: 5; }',
        'la.css': '.layer-probe { color: red; }', 'lb.css': '.layer-probe { color: blue; }',
        # A stylesheet evaluates its imports before itself, also around a cycle.
        'cy1.css': '@import "./cy2.css"; .cy1 { order: 2; }',
        'cy2.css': '@import "./cy1.css"; .cy2 { order: 1; }',
        # External imports stay valid at the start, wherever they were reached from.
        'hoist.css': '@import "./n1.css"; @import "./inner.css"; .after { order: 3; }',
        'inner.css': '@import "https://h.example/n.css" print; .inner { order: 2; }',
        # Scripts visit their imports in order, depth first.
        'order.js': 'import "./z.css"; import "./dep.js"; import "./m.css";',
        'dep.js': 'import "./x.css";',
        'z.css': '.z { order: 1; }', 'x.css': '.x { order: 2; }', 'm.css': '.m { order: 3; }',
    }, r'''
const outputs={};
for(const entry of ['repeat','both','single','cy1','hoist']) {
  const r=await f06Build({bundle:true,entryPoints:[entry+'.css'],outfile:'out/'+entry+'.css'});
  outputs[entry]=f10CSS(r,'out/'+entry+'.css');
}
const script=await f06Build({bundle:true,entryPoints:['order.js'],outdir:'out'});
outputs.script=f10CSS(script,'out/order.css');
// FP-10.01: layer-order statements can change the cascade without adding leaves.
const browser=await require('puppeteer').launch({executablePath:'/opt/browser-runtime/chrome-linux64/chrome',
  headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
try {
  const page=await browser.newPage();
  outputs.layerColor=await page.evaluate(css=>{
    document.head.innerHTML='';
    const style=document.createElement('style');style.textContent=css;document.head.appendChild(style);
    const element=document.createElement('div');element.className='layer-probe';document.body.appendChild(element);
    return getComputedStyle(element).color;
  },outputs.single);
} finally {await browser.close();}
console.log(JSON.stringify(outputs));
''')

    def leaves(name):
        # A copy followed by the same rule under the same conditions has no cascade
        # effect, so an implementation may retain it; only the last copy is compared.
        found = [(p, c) for p, _, c in f10_style_leaves(result[name]) if p != f05_tokens('.layer-probe')]
        return [leaf for i, leaf in enumerate(found) if leaf not in found[i + 1:]]

    def selector(name):
        return f05_tokens('.' + name)

    assert leaves('repeat') == [(selector('other'), ()), (selector('shared'), ()), (selector('after'), ())]
    assert leaves('both') == [(selector('shared'), (f05_tokens('@media screen'),)),
                              (selector('shared'), (f05_tokens('@media print'),)), (selector('after'), ())]
    assert result['layerColor'] == 'rgb(0, 0, 255)'
    single = leaves('single')
    # A dotted layer name and nested blocks of its parts name the same layer.
    assert single[3][0] == selector('n4') and single[3][1] in (
        (f05_tokens('@layer outer.inner'),), (f05_tokens('@layer outer'), f05_tokens('@layer inner')))
    assert single[:3] + single[4:] == [
        (selector('n1'), ()), (selector('n2'), (f05_tokens('@media print'),)),
        (selector('n3'), (f05_tokens('@supports (display: flex)'),)),
        (selector('n5'), (f05_tokens('@layer'),)), (selector('after'), ()),
    ]
    assert leaves('cy1') == [(selector('cy2'), ()), (selector('cy1'), ())]
    assert leaves('script') == [(selector('z'), ()), (selector('x'), ()), (selector('m'), ())]
    rules = f05_rules(result['hoist'])
    assert rules[0][0][:2] == ('@', 'import') and rules[0][0][2] in (
        ('string', 'https://h.example/n.css'), ('url', 'https://h.example/n.css'))
    assert rules[0][0][3:] == f05_tokens('print')
    assert [p for p, b in rules[1:]] == [selector('n1'), selector('inner'), selector('after')]


def test_f10_t02_asset_urls_and_incompatible_imports():
    payload = [0, 1, 2, 255, 37, 35, 44, 128]
    result = f10_project({
        'entry.css': '''.emitted { background-image: url(./picture.emit); }
.copied { background-image: url(./picture.copy); }
.embedded { background-image: url(./picture.embed); }
.remote { background-image: url(https://assets.example/icon.svg?x=1#part); }
.excluded { background-image: url(./picture.remote); }
.others { background: url(./picture.emit) no-repeat, url(./picture.embed); list-style-image: url(./picture.copy); filter: url(#local); mask-image: url(//assets.example/mask.svg); }
.encoded { background-image: url(data:image/gif;base64,R0lGOD==); }
@font-face { font-family: chosen; src: url(./picture.emit) format("woff2"), url("./picture.copy"); }''',
        'picture.emit': bytes(payload), 'picture.copy': bytes(reversed(payload)),
        'picture.embed': bytes(payload),
        'code.js': 'export const value=17;', 'data.json': '{"value":17}',
    }, r'''
// Stylesheet and assets are written to different directories, so generated
// references must be relative to the stylesheet that contains them.
const options={bundle:true,entryPoints:['entry.css'],outdir:'out',entryNames:'sheets/[name]',
 assetNames:'media/[name]-[hash]',
 loader:{'.emit':'file','.copy':'copy','.embed':'dataurl','.js':'js'},external:['*.remote']};
const result=await f06Build(options);
// A prefix replaces the relative path of emitted and copied references alike.
const prefixed=await f06Build({...options,publicPath:'https://cdn.example/base'});
const prefixedAssets=[...f09Outputs(prefixed).keys()].filter(n=>n!==path.join(project,'out/sheets/entry.css'))
  .map(n=>path.relative(path.join(project,'out'),n).split(path.sep).join('/'));
// Each sheet's references are relative to it, and a nested sheet resolves from its own directory.
f06Put('sub/nested.css','.nested { background-image: url(./own.emit); }');
f06Put('sub/own.emit','NESTED');
f06Put('own.emit','ROOT');
f06Put('joined.css','@import "./sub/nested.css"; .top { background-image: url(./own.emit); }');
const joined=await f06Build({...options,entryPoints:['joined.css'],entryNames:'[name]',assetNames:'[name]-[hash]'});
for(const dependency of ['code.js','data.json']) {
 f06Put('bad.css','@import "./'+dependency+'";');
 await f10RejectAt(()=>f06Build({...options,entryPoints:['bad.css']}),'bad.css',dependency,[dependency]);
}
// A valid JS module is refused because a CSS URL cannot use executable content.
f06Put('bad.css','.bad { background-image: url(./code.js); }');
await f10RejectAt(()=>f06Build({...options,entryPoints:['bad.css']}),'bad.css','code.js',['code.js']);
// The other executable and structured interpretations are refused in both forms as well.
f06Put('typed.ts','export const value:number=17;');
f06Put('view.jsx','export default <a/>;');
for(const dependency of ['typed.ts','view.jsx']) {
  for(const source of ['@import "./'+dependency+'";','.bad { background-image: url(./'+dependency+'); }']) {
    f06Put('bad.css',source);
    await f10RejectAt(()=>f06Build({...options,entryPoints:['bad.css']}),'bad.css',dependency,[dependency]);
  }
}
f06Put('bad.css','.bad { background-image: url(./absent.emit); }');
await f10RejectAt(()=>f06Build({...options,entryPoints:['bad.css']}),'bad.css','absent.emit',['absent.emit']);
// With the assets now emitted, the interpretation is what made the file acceptable.
f06Put('bad.css','.bad { background-image: url(./code.js); }');
const emittedScript=await f06Build({...options,entryPoints:['bad.css'],loader:{...options.loader,'.js':'file'}});
assert.equal([...f09Outputs(emittedScript).values()].filter(b=>b.toString()==='export const value=17;').length,1);
console.log(JSON.stringify({css:f10CSS(result,'out/sheets/entry.css'),directory:path.join(project,'out/sheets'),
 prefixedCSS:f10CSS(prefixed,'out/sheets/entry.css'),prefixedAssets,
 joinedCSS:f10CSS(joined,'out/joined.css'),joinedAssets:[...f09Outputs(joined)].filter(([n])=>!n.endsWith('.css')).map(([n,b])=>[path.basename(n),b.toString()]),
 assets:result.outputFiles.filter(f=>f.path!==path.join(project,'out/sheets/entry.css')).map(f=>({
  relative:path.relative(path.join(project,'out/sheets'),f.path),bytes:Array.from(f.contents)}))}));
''')
    addresses = {}
    rules = f05_rules(result['css'])
    # Every url() in a value is handled, in every property and at-rule that has one.
    others = next(dict(f05_declarations(b)) for p, b in rules if p == f05_tokens('.others'))
    fonts = next(dict(f05_declarations(b)) for p, b in rules if p == f05_tokens('@font-face'))
    encoded = next(dict(f05_declarations(b)) for p, b in rules if p == f05_tokens('.encoded'))
    # A URL that is already self-contained keeps its payload, whatever its spelling.
    header, carried = encoded['background-image'][0][1].split(',', 1)
    assert header.lower().startswith('data:image/gif')
    assert (base64.b64decode(carried) if header.lower().endswith(';base64') else
            unquote_to_bytes(carried)) == base64.b64decode('R0lGOD==')
    assert others['filter'] == (('url', '#local'),)
    assert others['mask-image'] == (('url', '//assets.example/mask.svg'),)
    for prelude, body in rules:
        if prelude in (f05_tokens('.others'), f05_tokens('@font-face'), f05_tokens('.encoded')):
            continue
        values = dict(f05_declarations(body))['background-image']
        assert len(values) == 1 and values[0][0] == 'url'
        selector = prelude
        assert selector not in addresses
        addresses[selector] = values[0][1]
    assert set(addresses) == {f05_tokens('.' + n) for n in ('emitted', 'copied', 'embedded', 'remote', 'excluded')}
    assets = {posixpath.normpath(posixpath.join(result['directory'], a['relative'])): a['bytes']
              for a in result['assets']}
    assert len(assets) == 2
    for selector, expected in (('.emitted', payload), ('.copied', list(reversed(payload)))):
        address = addresses[f05_tokens(selector)]
        url = urlsplit(address)
        assert not url.scheme and not url.netloc
        destination = posixpath.normpath(posixpath.join(result['directory'], unquote(url.path)))
        assert destination in assets, (address, assets)
        assert assets[destination] == expected
    remote = urlsplit(addresses[f05_tokens('.remote')])
    assert (remote.scheme.lower(), remote.hostname, remote.path, remote.query, remote.fragment) == (
        'https', 'assets.example', '/icon.svg', 'x=1', 'part')
    excluded = urlsplit(addresses[f05_tokens('.excluded')])
    assert not excluded.scheme and not excluded.netloc
    assert posixpath.normpath(unquote(excluded.path)) == 'picture.remote'
    emitted_address = addresses[f05_tokens('.emitted')]
    copied_address = addresses[f05_tokens('.copied')]
    embedded_address = addresses[f05_tokens('.embedded')]
    background = [t[1] for t in others['background'] if isinstance(t, tuple) and t[0] == 'url']
    assert posixpath.normpath(background[0]) == posixpath.normpath(emitted_address)
    assert background[1] == embedded_address and len(background) == 2
    assert posixpath.normpath(others['list-style-image'][0][1]) == posixpath.normpath(copied_address)
    sources = [t[1] for t in fonts['src'] if isinstance(t, tuple) and t[0] == 'url']
    assert [posixpath.normpath(source) for source in sources] == [
        posixpath.normpath(emitted_address), posixpath.normpath(copied_address)]
    assert ('format', ('(', (('string', 'woff2'),))) in [
        (a, b) for a, b in zip(fonts['src'], fonts['src'][1:]) if a == 'format']
    # The prefixed output differs only in the address of generated assets.
    prefixed = {}
    for prelude, body in f05_rules(result['prefixedCSS']):
        if prelude in (f05_tokens('.emitted'), f05_tokens('.copied')):
            prefixed[prelude] = dict(f05_declarations(body))['background-image'][0][1]
    assert len(result['prefixedAssets']) == 2
    assert {prefixed[f05_tokens('.emitted')], prefixed[f05_tokens('.copied')]} == {
        'https://cdn.example/base/' + name for name in result['prefixedAssets']}
    joined = {prelude: dict(f05_declarations(body))['background-image'][0][1]
              for prelude, body in f05_rules(result['joinedCSS'])}
    by_content = {content: name for name, content in result['joinedAssets']}
    assert set(by_content) == {'NESTED', 'ROOT'}
    assert posixpath.basename(joined[f05_tokens('.nested')]) == by_content['NESTED']
    assert posixpath.basename(joined[f05_tokens('.top')]) == by_content['ROOT']
    # Reuse the existing data-URL grammar reader; neither encoding spelling nor
    # generated filenames are fixed. The CSS URL itself is the observed value.
    f09_project({}, 'const value=' + json.dumps(addresses[f05_tokens('.embedded')]) + ';'
                + 'assert.deepEqual(Array.from(f09DataURL(value).bytes),'
                + json.dumps(payload) + ');')


def test_f10_t03_javascript_imports_companion_css_and_destination():
    result = f10_project({
        'entry.js': '''import plain from './plain.css';
import classes from './component.module.css';
import { button } from './component.module.css';
globalThis.answer={plain,classes,button};''',
        'plain.css': '.page { order: 1; }',
        'component.module.css': '.button { order: 2; } .label { order: 3; }',
    }, r'''
const options={bundle:true,entryPoints:['entry.js'],format:'cjs'};
const result=await f06Build({...options,outfile:'out/main.js'});
assert.deepEqual([...f09Outputs(result).keys()].sort(),
 [path.join(project,'out/main.js'),path.join(project,'out/main.css')].sort());
// FP-10.03: a companion requires a destination, a JS-only graph does not.
await rejected(()=>f06Build(options));
f06Put('only.js','globalThis.answer=47;');
const only=await f06Build({...options,entryPoints:['only.js']});
assert.equal(executeCommonJS(only.outputFiles[0].text).answer,47);
// Each entry has its own associated stylesheet holding only the styles it reaches.
f06Put('page-a.js','import "./a-only.css";');
f06Put('page-b.js','import "./b-only.css";');
f06Put('a-only.css','.a-only { order: 1; }');
f06Put('b-only.css','.b-only { order: 2; }');
const pages=await f06Build({bundle:true,entryPoints:['page-a.js','page-b.js'],outdir:'pages'});
console.log(JSON.stringify({css:f10CSS(result),value:plain(f09Value(result)),
 pageA:f10CSS(pages,'pages/page-a.css'),pageB:f10CSS(pages,'pages/page-b.css')}));
''')
    value = result['value']
    assert value['plain'] == {}
    assert set(value['classes']) == {'button', 'label'}
    assert value['button'] == value['classes']['button']
    styles = f10_ordered_styles(result['css'])
    assert set(styles) == {1, 2, 3}
    assert styles[1][0] == f05_tokens('.page')
    for order, key in ((2, 'button'), (3, 'label')):
        assert styles[order][0] == f05_tokens('.' + value['classes'][key])
    assert len(set(value['classes'].values())) == 2
    assert [p for p, _, _ in f10_style_leaves(result['pageA'])] == [f05_tokens('.a-only')]
    assert [p for p, _, _ in f10_style_leaves(result['pageB'])] == [f05_tokens('.b-only')]


def test_f10_t04_scoped_classes_ids_keyframes_and_overrides():
    result = f10_project({
        'a.module.css': '''.item { order: 1; animation: pulse 2s linear; }
#anchor { order: 2; }
:global(.world) { order: 3; }
:local(.force) { order: 4; }
:global(#worldId) { order: 5; }
@keyframes pulse { from { opacity: 0; } to { opacity: 1; } }
.item:not(.force)[title=".item"]::after { order: 13; content: "pulse .item"; grid-area: item; }
.outer .inner > .leaf, .other:is(.alpha, .beta) { order: 14; }
.pair { order: 15; animation: pulse 1s, spin 2s; animation-name: spin, pulse; }
@keyframes spin { to { opacity: 1; } }
@media print { .inmedia { order: 16; } }
@supports (display: grid) { .insupports { order: 17; } }''',
        'b.module.css': '''.item { order: 6; animation-name: pulse; }
#anchor { order: 7; }
@keyframes pulse { from { opacity: 0; } to { opacity: 0.5; } }''',
        'c.css': '''.item { order: 8; animation-name: pulse; }
#anchor { order: 9; }
:local(.force) { order: 10; }
:local(#forcedId) { order: 11; }
:global(.outside) { order: 12; }
@keyframes pulse { from { opacity: 1; } to { opacity: 0; } }''',
    }, r'''
const result=await f09Bundle('import a from "./a.module.css";import b from "./b.module.css";import c from "./c.css";globalThis.answer={a,b,c}',{'.css':'global-css'});
console.log(JSON.stringify({css:f10CSS(result),value:plain(f09Value(result))}));
''')
    a, b, c = (result['value'][key] for key in ('a', 'b', 'c'))
    assert set(a) == {'item', 'anchor', 'pulse', 'force', 'outer', 'inner', 'leaf', 'other', 'alpha', 'beta',
                      'pair', 'spin', 'inmedia', 'insupports'}
    assert set(b) == {'item', 'anchor', 'pulse'}
    assert set(c) == {'force', 'forcedId'}
    top_rules = f05_rules(result['css'])
    conditional = {p[:2]: f05_rules(b) for p, b in top_rules if p[:2] in (('@', 'media'), ('@', 'supports'))}
    assert conditional[('@', 'media')][0][0] == f05_tokens('.' + a['inmedia'])
    assert conditional[('@', 'supports')][0][0] == f05_tokens('.' + a['insupports'])
    styles = f10_ordered_styles(tuple(
        t for p, b in top_rules if p[:2] not in (('@', 'media'), ('@', 'supports')) for t in (*p, ('{', b))))
    assert set(styles) == set(range(1, 16))
    # Every class in a compound, complex or nested list selector is the mapped name.
    list_rule = styles[14][0]
    assert list_rule == f05_tokens('.%s .%s > .%s, .%s:is(.%s, .%s)' % tuple(
        a[n] for n in ('outer', 'inner', 'leaf', 'other', 'alpha', 'beta')))
    # Each listed animation name follows its own mapping, in both declaration forms.
    assert styles[15][1]['animation'] == f05_tokens('%s 1s, %s 2s' % (a['pulse'], a['spin']))
    assert styles[15][1]['animation-name'] == f05_tokens('%s, %s' % (a['spin'], a['pulse']))
    # Names are scoped in every selector position, not in strings or other values.
    assert styles[13][0] == f05_tokens('.%s:not(.%s)[title=".item"]::after' % (a['item'], a['force']))
    assert styles[13][1]['content'] == (('string', 'pulse .item'),)
    assert styles[13][1]['grid-area'] == ('item',)
    for order, prefix, name in (
        (1, '.', a['item']), (2, '#', a['anchor']), (3, '.', 'world'),
        (4, '.', a['force']), (5, '#', 'worldId'), (6, '.', b['item']),
        (7, '#', b['anchor']), (8, '.', 'item'), (9, '#', 'anchor'),
        (10, '.', c['force']), (11, '#', c['forcedId']), (12, '.', 'outside'),
    ):
        assert styles[order][0] == f05_tokens(prefix + name)
    assert len({a['item'], b['item'], 'item'}) == 3
    assert len({a['anchor'], b['anchor'], 'anchor'}) == 3
    assert a['force'] != c['force']
    assert len({a['pulse'], b['pulse'], 'pulse'}) == 3
    assert a['pulse'] in styles[1][1]['animation']
    assert styles[6][1]['animation-name'] == (b['pulse'],)
    assert styles[8][1]['animation-name'] == ('pulse',)
    keyframes = {p[2]: body for p, body in f05_rules(result['css']) if p[:2] == ('@', 'keyframes')}
    assert set(keyframes) == {a['pulse'], b['pulse'], 'pulse', a['spin']}
    assert a['spin'] not in (a['pulse'], b['pulse'], 'spin')
    expected_frames = {a['pulse']: {'0%': 0, '100%': 1},
                       b['pulse']: {'0%': 0, '100%': 0.5},
                       'pulse': {'0%': 1, '100%': 0},
                       a['spin']: {'100%': 1}}
    for name, body in keyframes.items():
        frames = {}
        for selector, declarations in f05_rules(body):
            assert len(selector) == 1
            position = {'from': '0%', 'to': '100%'}.get(selector[0], selector[0])
            assert position not in frames
            values = dict(f05_declarations(declarations))
            assert len(values['opacity']) == 1
            frames[position] = float(values['opacity'][0])
        assert frames == expected_frames[name]
    # Further forms of the same requirement, kept in one measurement.
    _check_f10_t07_generated_names_do_not_collide_and_defaults_apply()


def _check_f10_t07_generated_names_do_not_collide_and_defaults_apply():
    """Scoping keeps equal names apart however they arise, under each default."""
    files = {
        # Equal file basenames must not produce equal generated names.
        'x/item.module.css': '.item { order: 1; }',
        'y/item.module.css': '.item { order: 2; }',
        'entry.js': 'import a from "./x/item.module.css"; import b from "./y/item.module.css";'
                    'import c from "./named.module.css"; import "./guard.module.css"; globalThis.answer={a,b,c};',
        'named.module.css': '.item { order: 3; }',
        'guard.module.css': '.guard { order: 9; }',
    }
    body = r'''
const options={bundle:true,entryPoints:['entry.js'],outfile:'out/main.js',format:'cjs'};
const first=await f06Build(options);
const names=plain(f09Value(first));
// Use a name this build generated as an explicit global name of another module, so
// no generated spelling is assumed: the local name has to move out of its way.
f06Put('guard.module.css','.guard { order: 9; } :global(.'+names.c.item+') { order: 4; }');
const second=await f06Build(options);
// The designations also apply to supplied content. Equal local and global names in one
// sheet tell the scopes apart without assuming that a lone local name has to change.
const supplied={};
for(const loader of ['local-css','global-css']) {
  const r=await f06Build({stdin:{contents:'.own { order: 5; } :global(.own) { order: 6; } :local(.in) { order: 7; } :global(.in) { order: 8; }',loader},outfile:'s.css'});
  supplied[loader]=r.outputFiles[0].text;
}
console.log(JSON.stringify({first:names,firstCSS:f10CSS(first),second:plain(f09Value(second)),secondCSS:f10CSS(second),supplied}));
'''
    result = f10_project(files, body)
    first, second = result['first'], result['second']
    styles = f10_ordered_styles(result['firstCSS'])
    assert len({first['a']['item'], first['b']['item'], first['c']['item']}) == 3
    for order, key in ((1, 'a'), (2, 'b'), (3, 'c')):
        assert styles[order][0] == f05_tokens('.' + first[key]['item'])
    styles = f10_ordered_styles(result['secondCSS'])
    assert second['c']['item'] != first['c']['item']
    assert styles[3][0] == f05_tokens('.' + second['c']['item'])
    assert styles[4][0] == f05_tokens('.' + first['c']['item'])
    local = f10_ordered_styles(result['supplied']['local-css'])
    assert local[5][0] != f05_tokens('.own') and local[7][0] != f05_tokens('.in')
    assert local[6][0] == f05_tokens('.own') and local[8][0] == f05_tokens('.in')
    kept = f10_ordered_styles(result['supplied']['global-css'])
    assert kept[5][0] == kept[6][0] == f05_tokens('.own')
    assert kept[7][0] != f05_tokens('.in') and kept[8][0] == f05_tokens('.in')


def test_f10_t05_local_imported_global_composition_and_errors():
    result = f10_project({
        'compose.module.css': '''.base { order: 20; }
.same { composes: base; order: 21; }
.cross { composes: remote from "./other.module.css"; order: 22; }
.all { composes: same cross; composes: host shell from global; order: 23; }''',
        'other.module.css': '.remote { order: 24; }',
        'code.js': 'export const remote=1;',
        'data.json': '{"remote":1}',
        # Several selectors share a composition; a sheet reached only through composition
        # still contributes its styles; imported compositions chain through their sources.
        'shared.module.css': '.base { order: 30; } .one, .two { composes: base; order: 31; } .pre .scoped { order: 32; }',
        'chain.module.css': '.top { composes: mid from "./middle.module.css"; order: 33; }',
        'middle.module.css': '.mid { composes: low1 low2 from "./lowest.module.css"; order: 34; }',
        'lowest.module.css': '.low1 { order: 35; } .low2 { order: 36; }',
    }, r'''
const result=await f09Bundle('import a from "./compose.module.css";import b from "./other.module.css";globalThis.answer={a,b}',{});
const options={bundle:true,entryPoints:['bad.module.css'],outfile:'out/bad.css'};
f06Put('bad.module.css','/* source context */\n.test { font-family: \"Ω\"; composes: missing from "./other.module.css"; }');
await f10RejectAt(()=>f06Build(options),'bad.module.css','missing',['missing']);
f06Put('bad.module.css','.test { composes: remote from "./code.js"; }');
await f10RejectAt(()=>f06Build(options),'bad.module.css','code.js',['code.js']);
f06Put('bad.module.css','.test { composes: remote from "./data.json"; }');
await f10RejectAt(()=>f06Build(options),'bad.module.css','data.json',['data.json']);
const extra=await f09Bundle('import s from "./shared.module.css";import c from "./chain.module.css";globalThis.answer={s,c}',{});
console.log(JSON.stringify({css:f10CSS(result),value:plain(f09Value(result)),
 extraCSS:f10CSS(extra),extra:plain(f09Value(extra))}));
''')
    styles = f10_ordered_styles(result['css'])
    assert set(styles) == {20, 21, 22, 23, 24}
    names = {}
    for order, (selector, declarations) in styles.items():
        assert len(selector) == 2 and selector[0] == '.'
        names[order] = selector[1]
        assert 'composes' not in declarations
    assert len(set(names.values())) == 5
    a, b = result['value']['a'], result['value']['b']
    assert set(a) == {'base', 'same', 'cross', 'all'}
    assert set(b) == {'remote'}
    # Class-list ordering is incidental; every contributing class must be there.
    assert set(a['base'].split()) == {names[20]}
    assert set(a['same'].split()) == {names[20], names[21]}
    assert set(a['cross'].split()) == {names[22], names[24]}
    assert set(a['all'].split()) == {*names.values(), 'host', 'shell'}
    assert set(b['remote'].split()) == {names[24]}
    # Also when a value holds class names of a list selector or an unimported sheet.
    extra = f10_ordered_styles(result['extraCSS'])
    assert set(extra) == set(range(30, 37))
    shared, chain = result['extra']['s'], result['extra']['c']

    def classes(selector):
        return {selector[i + 1] for i, token in enumerate(selector) if token == '.'}

    assert extra[30][0] == f05_tokens('.' + shared['base'])
    one, two = (set(shared[key].split()) for key in ('one', 'two'))
    assert classes(extra[31][0]) == (one | two) - {shared['base']}
    assert shared['base'] in one and shared['base'] in two
    assert len(one) == len(two) == 2 and one != two
    assert set(chain) == {'top'}
    low = classes(extra[35][0]) | classes(extra[36][0])
    assert set(chain['top'].split()) == classes(extra[33][0]) | classes(extra[34][0]) | low
    assert len(chain['top'].split()) == 4
