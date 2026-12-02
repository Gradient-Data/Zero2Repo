# feature: F13
"""Source-map acceptance through public generation and plugin entries."""
from F13_helpers import sourcemap_probe


def test_F13_T01():
    assert sourcemap_probe(r'''
const source = '\n\nimport {scale} from "./scale.mjs";\nexport function calculate(input) {\n  return scale(input) + 23;\n}\n';
const scale = '\nexport function scale(value) {\n  return value * 17 + offset();\n}\nimport {offset} from "./offset.mjs";\n';
const offset = '\n\n\nexport function offset() {\n  return 5;\n}\n';
for (const format of formats) {
  const r = await render({'main.mjs': source, 'scale.mjs': scale, 'offset.mjs': offset}, outputOptions(format, {sourcemap: true}));
  const map = mapJSON(r.chunk.map);
  traces(map, r.chunk.code, 'scale(input) + 23', source, 'main.mjs');
  traces(map, r.chunk.code, '23', source, 'main.mjs');
  traces(map, r.chunk.code, 'value * 17', scale, 'scale.mjs');
  traces(map, r.chunk.code, '5', offset, 'offset.mjs');
  assert.equal((await runFormat(r, format)).value.calculate(3), 79);
}
''').value == {'type': 'boolean', 'value': True}


def test_F13_T02():
    assert sourcemap_probe(r'''
const original = '\nexport function measure(argument) {\n  return argument * 31;\n}\n';
const g = graph({'main.mjs': 'unused on disk'});
const origin = g.id('authored.ts');
const r = await externalOutput(g, {plugins: [
  {name: 'mapped-load', load(id) { if (id === g.id('main.mjs')) return {
    code: '\n\n' + original, map: prefixMap(original, origin, '\n\n', original, 'argument')}; }},
  {name: 'mapped-transform', transform(code, id) { return {
    code: '\n\n\n' + code, map: prefixMap(code, id, '\n\n\n')}; }},
  {name: 'mapped-chunk', renderChunk(code) { return {
    code: '\n\n\n\n' + code, map: prefixMap(code, 'chunk.js', '\n\n\n\n')}; }}
]}, {format: 'cjs', sourcemap: true});
traces(mapJSON(r.chunk.map), r.chunk.code, 'argument * 31', original, 'authored.ts', 'argument * 31', 'argument');
assert.equal(execute(r.chunk).measure(2), 62);
''').value == {'type': 'boolean', 'value': True}


def test_F13_T03():
    assert sourcemap_probe(r'''
const source = '\nexport const value = 47;\n';
for (const mode of [undefined, true, 'inline', 'hidden']) {
  for (const method of ['generate', 'write']) {
    const g = graph({'main.mjs': source});
    const file = join(g.root, 'out', 'bundle.js');
    const b = await velora({input: g.id('main.mjs')});
    try {
      const result = await b[method]({format: 'cjs', file, ...(mode === undefined ? {} : {sourcemap: mode})});
      const c = entryChunk(result), links = discovery(c.code);
      assert.equal(execute(c).value, 47);
      const assets = result.output.filter(o => o.type === 'asset' && o.fileName === c.fileName + '.map');
      if (mode === undefined) {
        assert.equal(c.map, null); assert.deepEqual(links, []); assert.equal(assets.length, 0);
      } else {
        const map = mapJSON(c.map);
        traces(map, c.code, '47', source, 'main.mjs');
        if (mode === 'inline') {
          assert.equal(links.length, 1);
          const prefix = 'data:application/json;charset=utf-8;base64,';
          assert.ok(links[0].startsWith(prefix));
          const embedded = JSON.parse(Buffer.from(links[0].slice(prefix.length), 'base64').toString());
          traces(embedded, c.code, '47', source, 'main.mjs');
          assert.equal(assets.length, 0);
        } else {
          assert.equal(assets.length, 1);
          traces(JSON.parse(assets[0].source), c.code, '47', source, 'main.mjs');
          assert.deepEqual(links, mode === 'hidden' ? [] : [c.fileName + '.map']);
          if (method === 'write') assert.deepEqual(JSON.parse(readFileSync(file + '.map', 'utf8')), map);
        }
      }
      if (method === 'write') {
        assert.equal(readFileSync(file, 'utf8'), c.code);
        assert.equal(existsSync(file + '.map'), mode === true || mode === 'hidden');
      }
    } finally { await b.close(); }
  }
}
''').value == {'type': 'boolean', 'value': True}


def test_F13_T04():
    assert sourcemap_probe(r'''
const source = '\nexport const amount = 59;\n';
const g = graph({'main.mjs': source});
const b = await velora({input: g.id('main.mjs')});
try {
  const file = join(g.root, 'output', 'app.js');
  const destination = join(g.root, 'maps', 'coordinates.js');
  const ordinary = entryChunk(await b.generate({format: 'cjs', file, sourcemap: true}));
  const ordinaryMap = mapJSON(ordinary.map);
  assert.equal(ordinaryMap.sourcesContent[ordinaryMap.sources.findIndex(s => s.endsWith('main.mjs'))], source);
  const seen = [];
  const options = {format: 'cjs', file, sourcemap: true, sourcemapFile: destination,
    sourcemapFileNames: 'maps/custom.map', sourcemapExcludeSources: true,
    sourcemapBaseUrl: 'https://maps.example.invalid/assets/',
    sourcemapPathTransform(path, mapPath) { seen.push({path, mapPath}); return 'authored/' + path.split('/').at(-1); }};
  const result = await b.write(options), c = entryChunk(result), map = mapJSON(c.map);
  assert.ok(map.sourcesContent == null);
  assert.deepEqual(map.sources, ['authored/main.mjs']);
  assert.ok(seen.some(s => s.path === relative(dirname(destination), g.id('main.mjs')) && s.mapPath === destination + '.map'));
  assert.equal(discovery(c.code).length, 1);
  assert.equal(new URL(discovery(c.code)[0]).href, new URL('custom.map', options.sourcemapBaseUrl).href);
  const asset = result.output.find(o => o.type === 'asset' && o.fileName === 'maps/custom.map');
  assert.ok(asset); assert.deepEqual(JSON.parse(readFileSync(join(dirname(file), asset.fileName), 'utf8')), map);
  assert.equal(execute(c).amount, 59);
  const error = await requestFailure(() => b.generate({format: 'cjs', sourcemap: true, sourcemapBaseUrl: '../relative/'}));
  assert.equal(error.code, 'INVALID_OPTION');
} finally { await b.close(); }
''').value == {'type': 'boolean', 'value': True}


def test_F13_T05():
    assert sourcemap_probe(r'''
const files = {'main.mjs': "import {installed} from './node_modules/pkg/index.js'; import {local} from './local.js'; export const total = installed + local;",
 'node_modules/pkg/index.js': 'export const installed = 61;', 'local.js': 'export const local = 7;'};
for (const choice of ['default', 'custom', 'disabled']) {
  const seen = [];
  const r = await render(files, {format: 'cjs', sourcemap: true,
    ...(choice === 'default' ? {} : {sourcemapIgnoreList: choice === 'disabled' ? false : (source, mapPath) => {
      seen.push({source, mapPath}); return source.endsWith('/local.js'); }})});
  const map = mapJSON(r.chunk.map);
  assert.equal(execute(r.chunk).total, 68);
  const ignored = new Set((map.x_google_ignoreList ?? []).map(i => {
    assert.ok(Number.isInteger(i) && i >= 0 && i < map.sources.length); return map.sources[i];
  }));
  assert.ok(map.sources.some(s => s.endsWith('/node_modules/pkg/index.js')));
  assert.ok(map.sources.some(s => s.endsWith('/local.js')));
  for (const source of map.sources) assert.equal(ignored.has(source), choice === 'default' ? source.includes('/node_modules/') : choice === 'custom' && source.endsWith('/local.js'));
  if (choice === 'custom') assert.deepEqual(new Set(seen.map(x => x.source)), new Set(map.sources));
}
''').value == {'type': 'boolean', 'value': True}


def test_F13_T06():
    assert sourcemap_probe(r'''
const originals = {'alpha.mjs': '\nexport const alpha = 83;\n', 'beta.mjs': '\n\nexport const beta = 97;\n'};
const g = graph(originals);
const b = await velora({input: Object.keys(originals).map(g.id)});
try {
  const result = await b.generate({format: 'es', sourcemap: true, sourcemapDebugIds: true});
  const chunks = result.output.filter(o => o.type === 'chunk');
  const pairs = Object.entries(originals).map(([source, original]) => {
    const number = source === 'alpha.mjs' ? 83 : 97;
    const candidates = chunks.filter(c => nodes(syntax(c.code), 'NumericLiteral').some(n => n.value === number));
    assert.equal(candidates.length, 1, 'find the chunk retaining the source expression');
    return {c: candidates[0], source, original};
  });
  assert.notEqual(pairs[0].c, pairs[1].c);
  const maps = pairs.map(({c}) => mapJSON(c.map)).reverse();
  for (const {c, source, original} of pairs) {
    const id = debugIdentifier(c.code);
    const matches = maps.filter(m => m.debugId === id);
    assert.equal(matches.length, 1, 'identifier alone selects an unambiguous map');
    const needle = source === 'alpha.mjs' ? 'alpha = 83' : 'beta = 97';
    traces(matches[0], c.code, needle, original, source);
  }
} finally { await b.close(); }
''').value == {'type': 'boolean', 'value': True}


def test_F13_T07():
    assert sourcemap_probe(r'''
const source = '\nexport const value = 101;\n';
for (const hook of ['transform', 'renderChunk']) {
  for (const contribution of ['missing', 'mapped', 'unchanged']) {
    const plugin = {name: 'mapping-' + hook, [hook](code, id) {
      if (contribution === 'unchanged') return {code, map: null};
      return {code: '\n\n' + code, ...(contribution === 'mapped' ? {map: prefixMap(code, typeof id === 'string' ? id : 'chunk.js', '\n\n')} : {})};
    }};
    const r = await render(source, {format: 'cjs', sourcemap: true}, {plugins: [plugin]});
    assert.equal(execute(r.chunk).value, 101);
    const broken = r.warnings.filter(w => w.code === 'SOURCEMAP_BROKEN');
    if (contribution === 'missing') {
      assert.ok(broken.length > 0); assert.ok(broken.every(w => w.plugin === plugin.name));
    } else {
      assert.deepEqual(broken, []);
      traces(mapJSON(r.chunk.map), r.chunk.code, '101', source, 'main.mjs');
    }
  }
}
''').value == {'type': 'boolean', 'value': True}


def test_F13_T08():
    assert sourcemap_probe(r'''
const original = '\nexport function compute(item) {\n  return item + 107;\n}\n';
const g = graph({'main.mjs': original});
let observed = false;
const r = await externalOutput(g, {plugins: [
  {name: 'first-prefix', transform(code, id) { return {code: '\n\n' + code, map: prefixMap(code, id, '\n\n')}; }},
  {name: 'second-prefix', transform(code, id) { return {code: '\n\n\n' + code, map: prefixMap(code, id, '\n\n\n')}; }},
  {name: 'inspect-combined', transform(code) {
    observed = true;
    const map = this.getCombinedSourcemap();
    traces(map, code, 'item + 107', original, 'main.mjs');
    return {code, map: null};
  }}
]}, {format: 'cjs', sourcemap: true});
assert.equal(observed, true);
traces(mapJSON(r.chunk.map), r.chunk.code, '107', original, 'main.mjs');
assert.equal(execute(r.chunk).compute(3), 110);
''').value == {'type': 'boolean', 'value': True}
