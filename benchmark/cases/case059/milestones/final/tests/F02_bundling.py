# feature: F02
from F02_helpers import bundling_probe


def test_F02_T01():
    bundling_probe(r'''
const g = graph({
  'source.mjs': `export const named = 17; export default function(x) { return x * 3; }`,
  'barrel.mjs': `export { default as triple, named as renamed } from './source.mjs'; export * from './source.mjs';`,
  'effect.mjs': `globalThis.trace.push('effect');`,
  'main.mjs': `import primary, { named as number } from './source.mjs';
    import * as ns from './barrel.mjs'; import './effect.mjs';
    export const result = [primary(number), ns.renamed, ns.named, ns.triple(4)];
    export { number as visible }; export default ns.triple(5);`
});
const { chunk } = await bundled(g);
const trace = [];
const actual = execute(chunk, { trace });
assert.deepEqual(plain(actual.result), [51, 17, 17, 12]);
assert.equal(actual.visible, 17);
assert.equal(actual.default, 15);
assert.deepEqual(trace, ['effect']);
''')


def test_F02_T02():
    bundling_probe(r'''
const files = {
  'counter.mjs': `globalThis.trace.push('counter'); export let count = 2;
    export function add(n) { count += n; }`,
  'first.mjs': `import { count } from './counter.mjs'; globalThis.trace.push('first:' + count);`,
  'second.mjs': `globalThis.trace.push('second');`,
  'main.mjs': `import './first.mjs'; import './second.mjs';
    import {count, add} from './counter.mjs'; import * as ns from './counter.mjs';
    globalThis.trace.push('main');
    export function run(n) { const before = count; add(n);
      const a = [1, 2, 3].map(x => x * count);
      const record = { get value() { return count; } };
      let sum = 0; for (const x of a) sum += x;
      try { if (n < 0) throw n; } catch (e) { sum -= e; }
      return [before, count, ns.count, record.value, sum, (count > 3 ? 'large' : 'small')];
    }`
};
for (const reverse of [false, true]) {
  const source = { ...files };
  if (reverse) source['main.mjs'] = source['main.mjs'].replace("import './first.mjs'; import './second.mjs';", "import './second.mjs'; import './first.mjs';");
  const oracleGraph = graph(source), bundleGraph = graph(source);
  globalThis.trace = [];
  const expected = await native(oracleGraph);
  const expectedTrace = [...globalThis.trace];
  const { chunk } = await bundled(bundleGraph);
  const trace = [];
  const actual = execute(chunk, { trace });
  assert.deepEqual(trace, expectedTrace);
  for (const delta of [3, -2, 8]) assert.deepEqual(plain(actual.run(delta)), expected.run(delta));
  delete globalThis.trace;
}
''')


def test_F02_T03():
    bundling_probe(r'''
const g = graph({
  'nested/main.mjs': `import a from './exact'; import b from './module'; import c from './script'; export const result = [a,b,c];`,
  'nested/exact': `export default 'exact';`,
  'nested/exact.mjs': `export default 'wrong extension';`,
  'nested/exact.js': `export default 'wrong js';`,
  'nested/module.mjs': `export default 'module';`,
  'nested/module.js': `export default 'wrong module';`,
  'nested/script.js': `export default 'script';`,
  'exact': `export default 'wrong cwd';`,
  'module.mjs': `export default 'wrong cwd';`,
  'script.js': `export default 'wrong cwd';`
});
const previous = process.cwd();
try {
  process.chdir(g.root);
  const { chunk } = await bundled({ id: x => x }, 'nested/main');
  assert.deepEqual(plain(execute(chunk).result), ['exact', 'module', 'script']);
  assert.deepEqual(new Set(Object.keys(chunk.modules)), new Set([
    g.id('nested/main.mjs'), g.id('nested/exact'), g.id('nested/module.mjs'), g.id('nested/script.js')
  ]));
} finally { process.chdir(previous); }
''')


def test_F02_T04():
    bundling_probe(r'''
const g = graph({
  'main.mjs': `import value from './links/linked.mjs'; export { value };`,
  'target/linked.mjs': `import value from './dep.mjs'; export default value + ' linked';`,
  'target/dep.mjs': `export default 'target dependency';`,
  'links/dep.mjs': `export default 'link dependency';`
});
symlinkSync(g.id('target/linked.mjs'), g.id('links/linked.mjs'));
for (const preserve of [false, true]) {
  const { chunk } = await bundled(g, 'main.mjs', preserve ? { preserveSymlinks: true } : {});
  const directory = preserve ? 'links' : 'target';
  assert.equal(execute(chunk).value, preserve ? 'link dependency linked' : 'target dependency linked');
  assert.deepEqual(new Set(Object.keys(chunk.modules)), new Set([
    g.id('main.mjs'), g.id(directory + '/linked.mjs'), g.id(directory + '/dep.mjs')
  ]));
}
''')


def test_F02_T05():
    bundling_probe(r'''
const g = graph({
  'left.mjs': `const shared = 23; const outside = 91; export function read() { return [shared, outside]; }`,
  'right.mjs': `const shared = 47; export function read() { return [shared, outside]; }`,
  'main.mjs': `import {read as left} from './left.mjs'; import {read as right} from './right.mjs';
    const shared = 5; export function run() { return [left(), right(), shared, outside]; }`
});
const { chunk } = await bundled(g);
for (const outside of [101, -13]) {
  assert.deepEqual(plain(execute(chunk, { outside }).run()), [[23, 91], [47, outside], 5, outside]);
}
''')


def test_F02_T06():
    bundling_probe(r'''
const g = graph({
  'a.mjs': `import { readB } from './b.mjs'; export let value = 4;
    export function change(n) { value = n; } export function read() { return readB(); }`,
  'b.mjs': `import { value } from './a.mjs'; export function readB() { return value + 1; }`,
  'main.mjs': `export { change, read } from './a.mjs';`
});
const { chunk, warnings } = await bundled(g);
const cycles = warnings.filter(w => w.code === 'CIRCULAR_DEPENDENCY');
assert.ok(cycles.length > 0);
assert.ok(cycles.some(w => {
  assert.ok(Array.isArray(w.ids));
  return w.ids.length === 3 && w.ids[0] === w.ids[2] &&
    new Set(w.ids).size === 2 && w.ids.includes(g.id('a.mjs')) && w.ids.includes(g.id('b.mjs'));
}));
const actual = execute(chunk);
assert.equal(actual.read(), 5);
actual.change(19);
assert.equal(actual.read(), 20);
''')


def test_F02_T07():
    bundling_probe(r'''
const g = graph({
  'main.mjs': `export const value = 31;`,
  'unresolved.mjs': `import value from './absent.mjs'; export { value };`,
  'unreadable.mjs': `export default 9;`,
  'reader.mjs': `import value from './unreadable.mjs'; export { value };`,
  'syntax.mjs': `export const value = ;`
});
assert.equal(execute((await bundled(g)).chunk).value, 31);
const missing = await rejected(g, 'missing.mjs');
assert.equal(missing.code, 'UNRESOLVED_ENTRY');
assert.ok(missing.message.includes('missing.mjs'), 'diagnostic identifies the missing entry');
const external = await rejected(g, 'main.mjs', { plugins: [{ name: 'external-entry', resolveId(id) { return { id, external: true }; } }] });
assert.equal(external.code, 'UNRESOLVED_ENTRY');
assert.ok(external.message.includes('main.mjs'), 'diagnostic identifies the external entry');
const unresolved = await rejected(g, 'unresolved.mjs');
assert.equal(unresolved.code, 'UNRESOLVED_IMPORT');
assert.equal(unresolved.id, g.id('unresolved.mjs'));
assert.equal(unresolved.exporter, './absent.mjs');
chmodSync(g.id('unreadable.mjs'), 0);
try {
  const unreadable = await rejected(g, 'reader.mjs');
  assert.equal(unreadable.code, 'EACCES');
  assert.equal(unreadable.path, g.id('unreadable.mjs'));
} finally { chmodSync(g.id('unreadable.mjs'), 0o600); }
const syntax = await rejected(g, 'syntax.mjs');
assert.equal(syntax.code, 'PARSE_ERROR');
assert.equal(syntax.id, g.id('syntax.mjs'));
''')


def test_F02_T08():
    bundling_probe(r'''
const g = graph({
  'source.mjs': `export const present = 7;`,
  'main.mjs': `import {present} from './source.mjs'; export {present};`,
  'named.mjs': `import {absent} from './source.mjs'; export const value = absent;`,
  'default.mjs': `import absent from './source.mjs'; export const value = absent;`,
  'unused.mjs': `import absent, {missing} from './source.mjs'; export const value = 43;`
});
assert.equal(execute((await bundled(g)).chunk).present, 7);
for (const [entry, binding] of [['named.mjs', 'absent'], ['default.mjs', 'default']]) {
  const error = await rejected(g, entry);
  assert.equal(error.code, 'MISSING_EXPORT');
  assert.equal(error.binding, binding);
  assert.equal(error.exporter, g.id('source.mjs'));
  const compatible = await bundled(g, entry, { shimMissingExports: true });
  const actual = execute(compatible.chunk);
  assert.ok(Object.hasOwn(actual, 'value'));
  assert.equal(actual.value, undefined);
}
const unused = await bundled(g, 'unused.mjs');
assert.equal(execute(unused.chunk).value, 43);
for (const binding of ['default', 'missing']) {
  assert.ok(unused.warnings.some(w => w.code === 'MISSING_EXPORT' &&
    w.binding === binding && w.exporter === g.id('source.mjs')));
}
''')


def test_F02_T09():
    bundling_probe(r'''
const g = graph({
  'a.mjs': `export const receiverA = this;`,
  'b.mjs': `export const receiverB = this;`,
  'main.mjs': `export {receiverA} from './a.mjs'; export {receiverB} from './b.mjs'; export const receiverMain = this;`
});
const globals = { sharedReceiver: {tag: 'shared'}, individualReceiver: {tag: 'individual'} };
const initial = execute((await bundled(g)).chunk, globals);
for (const name of ['receiverA', 'receiverB', 'receiverMain']) {
  assert.ok(Object.hasOwn(initial, name));
  assert.equal(initial[name], undefined);
}
const shared = execute((await bundled(g, 'main.mjs', {context: 'sharedReceiver'})).chunk, globals);
for (const name of ['receiverA', 'receiverB', 'receiverMain']) assert.equal(shared[name], globals.sharedReceiver);
for (const moduleContext of [
  { [g.id('a.mjs')]: 'individualReceiver' },
  id => id === g.id('a.mjs') ? 'individualReceiver' : undefined
]) {
  const actual = execute((await bundled(g, 'main.mjs', {context: 'sharedReceiver', moduleContext})).chunk, globals);
  assert.equal(actual.receiverA, globals.individualReceiver);
  assert.equal(actual.receiverB, globals.sharedReceiver);
  assert.equal(actual.receiverMain, globals.sharedReceiver);
}
''')


def test_F02_T10():
    bundling_probe(r'''
const files = {
  'origin.mjs': `export let shared = 11; export function change(n) { shared = n; } export default 99;`,
  'left.mjs': `export * from './origin.mjs'; export const clash = 'left'; export const leftOnly = 2;`,
  'right.mjs': `export * from './origin.mjs'; export const clash = 'right'; export const rightOnly = 3;`,
  'barrel.mjs': `export * from './left.mjs'; export * from './right.mjs';`,
  'main.mjs': `import * as ns from './barrel.mjs'; export { ns };`,
  'explicit.mjs': `export * from './left.mjs'; export * from './right.mjs'; export {clash} from './right.mjs';`
};
const g = graph(files), oracle = graph(files);
const { chunk, warnings } = await bundled(g);
const actual = execute(chunk).ns, expected = (await native(oracle)).ns;
assert.deepEqual(Object.keys(actual).sort(), Object.keys(expected).sort());
for (const key of ['shared', 'leftOnly', 'rightOnly']) assert.equal(actual[key], expected[key]);
actual.change(29); expected.change(29);
assert.equal(actual.shared, expected.shared);
const conflict = warnings.find(w => w.code === 'NAMESPACE_CONFLICT' && w.binding === 'clash');
assert.ok(conflict);
assert.ok(Array.isArray(conflict.ids) &&
  [g.id('left.mjs'), g.id('right.mjs')].every(id => conflict.ids.includes(id)));
const explicit = execute((await bundled(g, 'explicit.mjs')).chunk);
assert.equal(explicit.clash, (await native(oracle, 'explicit.mjs')).clash);
const bad = graph({...files, 'main.mjs': `import {clash} from './barrel.mjs'; export const value = clash;`});
const error = await rejected(bad, 'main.mjs');
assert.equal(error.code, 'MISSING_EXPORT');
assert.equal(error.binding, 'clash');
assert.equal(error.exporter, bad.id('barrel.mjs'));
''')


def test_F02_T11():
    bundling_probe(r'''
const g = graph({
  'source.mjs': `export let value = 2;`,
  'main.mjs': `import {value} from './source.mjs'; let local = value; local += 5; export {local};`,
  'assignment.mjs': `import {value} from './source.mjs'; value = 8; export {value};`,
  'update.mjs': `import {value} from './source.mjs'; value++; export {value};`
});
assert.equal(execute((await bundled(g)).chunk).local, 7);
for (const entry of ['assignment.mjs', 'update.mjs']) {
  assert.equal((await rejected(g, entry)).code, 'ILLEGAL_REASSIGNMENT');
}
''')
