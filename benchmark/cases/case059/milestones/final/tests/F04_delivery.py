# feature: F04
"""Acceptance coverage for programmatic build results and output delivery."""

from F04_helpers import delivery_probe


def test_F04_T01():
    assert delivery_probe(r'''
const g = graph({'main.mjs': 'export const answer = 6 * 7; export const twice = x => x * 2;'});
const build = await velora({input: g.id('main.mjs')});
try {
  const destination = join(g.root, 'not-written', 'bundle.js');
  const first = await build.generate({format: 'cjs', file: destination});
  const second = await build.generate({format: 'es'});
  const third = await build.generate({format: 'cjs', compact: true});
  assert.equal(existsSync(dirname(destination)), false);
  assert.deepEqual(readdirSync(g.root), ['main.mjs']);
  for (const result of [first, third]) {
    const value = execute(entryChunk(result));
    assert.equal(value.answer, 42);
    assert.equal(value.twice(13), 26);
  }
  const es = await import('data:text/javascript;base64,' + Buffer.from(entryChunk(second).code).toString('base64'));
  assert.equal(es.answer, 42);
  assert.equal(es.twice(9), 18);
} finally { await build.close(); }
''').value == {'type': 'boolean', 'value': True}


def test_F04_T02():
    assert delivery_probe(r'''
const g = graph({
  'main.mjs': `import {kept} from './dep.mjs'; import {basename} from 'node:path';
    export const value = kept + basename('/x/leaf').length;
    export async function later() { return (await import('./lazy.mjs')).lazy; }`,
  'dep.mjs': 'export const kept = 31; export const discarded = 99;',
  'lazy.mjs': 'export const lazy = 73;'
});
const build = await velora({input: g.id('main.mjs'), external: ['node:path']});
try {
  const result = await build.generate({format: 'es', entryFileNames: '[name].mjs', chunkFileNames: '[name]-[hash].mjs'});
  const chunks = result.output.filter(o => o.type === 'chunk');
  const entry = entryChunk(result);
  assert.deepEqual(new Set(entry.exports), new Set(['value', 'later']));
  assert.ok(entry.imports.includes('node:path'));
  const lazyChunks = chunks.filter(c => Object.hasOwn(c.modules, g.id('lazy.mjs')));
  assert.equal(lazyChunks.length, 1);
  assert.ok(entry.dynamicImports.includes(lazyChunks[0].fileName));
  const included = new Set(chunks.flatMap(c => Object.keys(c.modules)));
  assert.deepEqual(included, new Set(['main.mjs', 'dep.mjs', 'lazy.mjs'].map(g.id)));
  const dep = chunks.find(c => Object.hasOwn(c.modules, g.id('dep.mjs'))).modules[g.id('dep.mjs')];
  assert.deepEqual(new Set(dep.renderedExports), new Set(['kept']));
  assert.deepEqual(new Set(dep.removedExports), new Set(['discarded']));
  for (const chunk of chunks) {
    for (const reference of [...chunk.imports, ...chunk.dynamicImports]) {
      assert.ok(reference === 'node:path' || chunks.some(c => c.fileName === reference));
    }
  }
  const runtime = await executeDelivered(result, join(g.root, 'run'));
  assert.equal(runtime.value, 35);
  assert.equal(await runtime.later(), 73);
  for (const chunk of chunks) {
    const namespace = await import(pathToFileURL(join(g.root, 'run', chunk.fileName)).href);
    assert.deepEqual(new Set(chunk.exports), new Set(Object.keys(namespace)));
  }
} finally { await build.close(); }
''').value == {'type': 'boolean', 'value': True}


def test_F04_T03():
    assert delivery_probe(r'''
const g = graph({
  'main.mjs': 'export const answer = 23;',
  'split.mjs': `export const load = () => import('./lazy.mjs');`,
  'lazy.mjs': 'export const value = 61;'
});
const build = await velora({input: g.id('main.mjs'), plugins: [{name: 'asset', generateBundle() {
  this.emitFile({type: 'asset', fileName: 'data/note.txt', source: 'delivered payload'});
}}]});
try {
  const file = join(g.root, 'new', 'nested', 'result.cjs');
  const single = await build.write({format: 'cjs', file});
  assertDelivered(single, dirname(file));
  assert.equal(execute(entryChunk(single)).answer, 23);
  assert.equal(readFileSync(join(dirname(file), 'data/note.txt'), 'utf8'), 'delivered payload');
  const dir = join(g.root, 'another', 'directory');
  const directory = await build.write({format: 'cjs', dir});
  assertDelivered(directory, dir);
  assert.equal(execute(entryChunk(directory)).answer, 23);
  await requestFailure(() => build.write({format: 'es'}), 'MISSING_OPTION');
  await requestFailure(() => build.write({format: 'es', file, dir}), 'INVALID_OPTION');
} finally { await build.close(); }
const split = await velora({input: g.id('split.mjs')});
try {
  const result = await split.write({format: 'es', dir: join(g.root, 'split-out'), entryFileNames: '[name].mjs', chunkFileNames: '[name]-[hash].mjs'});
  assertDelivered(result, join(g.root, 'split-out'));
  const runtime = await import(pathToFileURL(join(g.root, 'split-out', entryChunk(result).fileName)).href);
  assert.equal((await runtime.load()).value, 61);
  await requestFailure(() => split.write({format: 'es', file: join(g.root, 'single.js')}), 'INVALID_OPTION');
} finally { await split.close(); }
const named = await velora({input: {public: g.id('main.mjs')}});
try {
  const result = await named.write({format: 'cjs', dir: join(g.root, 'named')});
  assertDelivered(result, join(g.root, 'named'));
  assert.equal(execute(entryChunk(result)).answer, 23);
  await requestFailure(() => named.write({format: 'cjs', file: join(g.root, 'named.js')}), 'INVALID_OPTION');
} finally { await named.close(); }
''').value == {'type': 'boolean', 'value': True}


def test_F04_T04():
    assert delivery_probe(r'''
const root = join(temporary, 'virtual-only');
const main = join(root, 'main.mjs'), dep = join(root, 'dep.mjs'), note = join(root, 'note.txt');
const {files, fs: filesystem} = suppliedFilesystem([[main, `import {value} from './dep.mjs'; export const answer = value + 8;`],
  [dep, 'export const value = 46;'], [note, 'plugin supplied storage']]);
let pluginContent;
const build = await velora({input: main, fs: filesystem, plugins: [{name: 'filesystem-consumer',
  async buildStart() { pluginContent = await this.fs.readFile(note, 'utf8'); }
}]});
try {
  assert.equal(pluginContent, 'plugin supplied storage');
  const directory = join(root, 'output', 'nested');
  const result = await build.write({format: 'cjs', dir: directory});
  for (const chunk of result.output) assert.equal(files.get(join(directory, chunk.fileName)), chunk.code);
  assert.equal(execute(entryChunk(result)).answer, 54);
  assert.equal(execute({code: files.get(join(directory, entryChunk(result).fileName))}).answer, 54);
  assert.equal(existsSync(root), false);
} finally { await build.close(); }
''').value == {'type': 'boolean', 'value': True}


def test_F04_T05():
    assert delivery_probe(r'''
const g = graph({'main.mjs': 'export const value = 57;'});
const build = await velora({input: g.id('main.mjs')});
assert.equal(build.closed, false);
assert.equal(execute(entryChunk(await build.generate({format: 'cjs'}))).value, 57);
await build.close();
assert.equal(build.closed, true);
await build.close();
assert.equal(build.closed, true);
await requestFailure(() => build.generate({format: 'es'}), 'ALREADY_CLOSED');
await requestFailure(() => build.write({format: 'es', dir: join(g.root, 'out')}), 'ALREADY_CLOSED');
assert.equal(build.closed, true);
''').value == {'type': 'boolean', 'value': True}


def test_F04_T06():
    assert delivery_probe(r'''
await requestFailure(() => velora());
await requestFailure(() => velora({}));
const g = graph({'main.mjs': 'export const value = 19;'});
const build = await velora({input: g.id('main.mjs')});
try {
  assert.equal(execute(entryChunk(await build.generate({format: 'cjs'}))).value, 19);
  await requestFailure(() => build.generate());
  await requestFailure(() => build.write());
  const result = await build.write({format: 'cjs', dir: join(g.root, 'valid')});
  assertDelivered(result, join(g.root, 'valid'));
  assert.equal(execute(entryChunk(result)).value, 19);
} finally { await build.close(); }
const supplied = await velora({plugins: [{name: 'entry-provider',
  buildStart() { this.emitFile({type: 'chunk', id: g.id('main.mjs')}); }
}]});
try { assert.equal(execute(entryChunk(await supplied.generate({format: 'cjs'}))).value, 19); }
finally { await supplied.close(); }
''').value == {'type': 'boolean', 'value': True}


def test_F04_T07():
    assert delivery_probe(r'''
const g = graph({'main.mjs': `export {value} from './dep.mjs';`, 'dep.mjs': 'export const value = 27;'});
const metadata = {origin: {label: 'earlier module', numbers: [3, 8]}, enabled: true};
let inspected;
function plugin(seed) { return {name: 'metadata',
  transform(code, id) { if (seed && id === g.id('dep.mjs')) return {code, meta: metadata}; },
  buildEnd(error) { if (!error) inspected = this.getModuleInfo(g.id('dep.mjs')).meta; }
}; }
const first = await velora({input: g.id('main.mjs'), plugins: [plugin(true)]});
assert.ok(first.cache && typeof first.cache === 'object');
assert.equal(execute(entryChunk(await first.generate({format: 'cjs'}))).value, 27);
assert.deepEqual(inspected, metadata);
const cache = first.cache;
await first.close();
const next = await velora({input: g.id('main.mjs'), cache, plugins: [plugin(false)]});
try {
  assert.deepEqual(inspected, metadata);
  assert.equal(execute(entryChunk(await next.generate({format: 'cjs'}))).value, 27);
} finally { await next.close(); }
const disabled = await velora({input: g.id('main.mjs'), cache: false});
try {
  assert.equal(disabled.cache, undefined);
  assert.equal(execute(entryChunk(await disabled.generate({format: 'cjs'}))).value, 27);
} finally { await disabled.close(); }
''').value == {'type': 'boolean', 'value': True}


def test_F04_T08():
    assert delivery_probe(r'''
const g = graph({'main.mjs': `import {base} from './dep.mjs'; export const answer = base * 3;`,
  'dep.mjs': 'export const base = 5;'});
function transformPlugin() { return {name: 'source-only', transform(code) {
  return {code: code.replace('base * 3', 'base * 3 + 2'), map: null};
}}; }
async function revision(cache) {
  const build = await velora({input: g.id('main.mjs'), cache, plugins: [transformPlugin()]});
  try { return {cache: build.cache, value: execute(entryChunk(await build.generate({format: 'cjs'}))).answer}; }
  finally { await build.close(); }
}
const first = await revision();
assert.equal(first.value, 17);
writeFileSync(g.id('dep.mjs'), 'export const base = 14;');
const transferred = await revision(first.cache), fresh = await revision();
assert.equal(transferred.value, 44);
assert.equal(fresh.value, 44);
writeFileSync(g.id('main.mjs'), `import {base} from './dep.mjs'; export const answer = base * 3 + 10;`);
const again = await revision(transferred.cache), freshAgain = await revision();
assert.equal(again.value, 54);
assert.equal(freshAgain.value, 54);
''').value == {'type': 'boolean', 'value': True}
