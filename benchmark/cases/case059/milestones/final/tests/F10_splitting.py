# feature: F10
"""Acceptance tests for linked entries, dynamic loading and manual grouping."""
from F10_helpers import splitting_probe


def test_F10_T01():
    assert splitting_probe(r'''
const g = graph({
  'shared.mjs': 'export const state = {count: 0}; export function bump() { return ++state.count; }',
  'a.mjs': "import {state,bump} from './shared.mjs'; export {state}; export const step = () => bump();",
  'b.mjs': "import {state,bump} from './shared.mjs'; export {state}; export const step = () => bump() * 10;"
});
for (const write of [false, true]) {
  const r = await splitBuild(g, [g.id('a.mjs'), g.id('b.mjs')], {}, {}, write);
  const a = splitEntry(r, g.id('a.mjs')), b = splitEntry(r, g.id('b.mjs'));
  const owners = moduleOwners(r, g.id('shared.mjs'));
  assert.equal(owners.length, 1, 'retained dependency is not copied between entries');
  assert.ok(linkedChunks(r, a).has(owners[0]));
  assert.ok(linkedChunks(r, b).has(owners[0]));
  for (const entry of [a,b]) {
    for (const source of specifiers(entry)) {
      assert.ok(r.chunks.some(c => resolve(dirname(entry.fileName), source) === resolve(c.fileName)));
    }
  }
  const load = await splitRuntime(r);
  const av = await load(a), bv = await load(b);
  assert.equal(av.state, bv.state);
  assert.equal(av.step(), 1); assert.equal(bv.step(), 20);
  assert.equal(av.state.count, 2);
}
''').value == {'type': 'boolean', 'value': True}


def test_F10_T02():
    assert splitting_probe(r'''
const g = graph({
  'main.mjs': `export const literal = () => import('./lazy.mjs');
    export const chosen = target => import(target);
    export const runtime = target => import(target + '');`,
  'lazy.mjs': "globalThis.F10_trace.push('literal'); export const value = 43; export default 'lazy';",
  'selected.mjs': "globalThis.F10_trace.push('selected'); export const value = 67;"
});
const plugin = {name: 'choose-dynamic', resolveDynamicImport(specifier, importer) {
  if (typeof specifier !== 'string' && specifier.type === 'Identifier') return {id: g.id('selected.mjs')};
}};
const r = await splitBuild(g, g.id('main.mjs'), {inlineDynamicImports: false}, {plugins: [plugin]});
const entry = splitEntry(r, g.id('main.mjs'));
for (const name of ['lazy.mjs', 'selected.mjs']) {
  const owner = moduleOwners(r, g.id(name)); assert.equal(owner.length, 1);
  assert.notEqual(owner[0], entry);
  assert.ok(linkedChunks(r, entry, true).has(owner[0]));
}
const expressions = nodes(syntax(entry.code), 'ImportExpression');
assert.ok(expressions.some(n => n.source.type !== 'StringLiteral'), 'unknown targets remain runtime imports');
globalThis.F10_trace = [];
const load = await splitRuntime(r); const value = await load(entry);
assert.deepEqual(globalThis.F10_trace, []);
let settled = false; const promise = value.literal().then(ns => {settled = true; return ns;});
assert.equal(settled, false);
const lazy = await promise;
assert.equal(lazy.value, 43); assert.equal(lazy.default, 'lazy');
assert.deepEqual(globalThis.F10_trace, ['literal']);
assert.equal(await value.literal(), lazy);
assert.equal((await value.chosen('ignored')).value, 67);
assert.deepEqual(globalThis.F10_trace, ['literal', 'selected']);
const runtime = graph({'outside.mjs': 'export const value = 89;'});
assert.equal((await value.runtime(pathToFileURL(runtime.id('outside.mjs')).href)).value, 89);
delete globalThis.F10_trace;
''').value == {'type': 'boolean', 'value': True}


def test_F10_T03():
    assert splitting_probe(r'''
const g = graph({
  'main.mjs': "export const load = () => import('./lazy.mjs'); export const value = 11;",
  'lazy.mjs': 'globalThis.F10_eager++; export const value = 71;',
  'other.mjs': 'export const other = 9;'
});
for (const inline of [false, true]) {
  const r = await splitBuild(g, g.id('main.mjs'), {inlineDynamicImports: inline});
  if (inline) assert.equal(r.chunks.length, 1);
  globalThis.F10_eager = 0;
  const load = await splitRuntime(r); const entry = await load(splitEntry(r, g.id('main.mjs')));
  assert.equal(entry.value, 11); assert.equal(globalThis.F10_eager, inline ? 1 : 0);
  assert.equal((await entry.load()).value, 71); assert.equal(globalThis.F10_eager, 1);
}
await requestFailure(() => splitBuild(g, [g.id('main.mjs'),g.id('other.mjs')], {inlineDynamicImports: true}), 'INVALID_OPTION');
delete globalThis.F10_eager;
''').value == {'type': 'boolean', 'value': True}


def test_F10_T04():
    assert splitting_probe(r'''
const g = graph({
  'shared.mjs': 'export const state = {n: 4}; export const add = x => state.n += x;',
  'a.mjs': "import {state,add} from './shared.mjs'; export {state}; export const step = () => add(3);",
  'b.mjs': "import {state,add} from './shared.mjs'; export {state}; export const step = () => add(5);"
});
for (const format of ['es','cjs','amd','system']) {
  const r = await splitBuild(g, [g.id('a.mjs'),g.id('b.mjs')], {format});
  assert.ok(r.chunks.length > 1);
  const a = splitEntry(r,g.id('a.mjs')), b = splitEntry(r,g.id('b.mjs'));
  assert.ok(a.imports.length + b.imports.length > 0);
  const load = await splitRuntime(r,format); const av = await load(a), bv = await load(b);
  assert.equal(av.state, bv.state); assert.equal(av.step(), 7); assert.equal(bv.step(), 12);
  assert.equal(av.state.n, 12);
}
for (const format of ['iife','umd']) {
  await requestFailure(() => splitBuild(g, [g.id('a.mjs'),g.id('b.mjs')], {format,name:'Library'}), 'INVALID_OPTION');
}
''').value == {'type': 'boolean', 'value': True}


def test_F10_T05():
    assert splitting_probe(r'''
const g = graph({
  'main.mjs': "import {value} from './feature.mjs'; export const answer = value * 2;",
  'feature.mjs': "import {seed} from './dependency.mjs'; export const value = seed + 7;",
  'dependency.mjs': 'export const seed = globalThis.F10_seed;'
});
for (const mode of ['object','function','explicit','separate']) {
  let infoRead = false;
  const manualChunks = mode === 'object' ? {selected:[g.id('feature.mjs')]} :
    mode === 'separate' ? {selected:[g.id('feature.mjs')], base:[g.id('dependency.mjs')]} :
    (id, {getModuleInfo,getModuleIds}) => {
      if (id === g.id('feature.mjs')) {
        const info = getModuleInfo(id);
        assert.ok([...getModuleIds()].includes(g.id('dependency.mjs')));
        infoRead = true;
        if (info.importedIds.includes(g.id('dependency.mjs'))) return 'selected';
      }
    };
  const r = await splitBuild(g,g.id('main.mjs'), {manualChunks,
    ...(mode === 'explicit' ? {onlyExplicitManualChunks:true} : {})});
  const feature = moduleOwners(r,g.id('feature.mjs')); assert.equal(feature.length,1);
  assert.equal(feature[0].name,'selected');
  const dep = moduleOwners(r,g.id('dependency.mjs')); assert.equal(dep.length,1);
  if (mode === 'explicit' || mode === 'separate') assert.notEqual(dep[0], feature[0]);
  else assert.equal(dep[0], feature[0]);
  if (mode === 'separate') assert.equal(dep[0].name,'base');
  if (mode === 'function' || mode === 'explicit') assert.equal(infoRead,true);
  globalThis.F10_seed = 19;
  const load = await splitRuntime(r);
  assert.equal((await load(splitEntry(r,g.id('main.mjs')))).answer,52);
}
delete globalThis.F10_seed;
''').value == {'type': 'boolean', 'value': True}


def test_F10_T06():
    assert splitting_probe(r'''
const g = graph({
  'main.mjs': "import {value} from './dep.mjs'; export const result = value + 1;",
  'dep.mjs': 'export const value = 23;'
});
const valid = await splitBuild(g,g.id('main.mjs'),{manualChunks:{chosen:[g.id('dep.mjs')]}});
assert.equal(moduleOwners(valid,g.id('dep.mjs'))[0].name,'chosen');
const load = await splitRuntime(valid);
assert.equal((await load(splitEntry(valid,g.id('main.mjs')))).result,24);
await requestFailure(() => splitBuild(g,g.id('main.mjs'),
  {manualChunks:{first:[g.id('dep.mjs')],second:[g.id('dep.mjs')]}}), 'INVALID_CHUNK');
await requestFailure(() => splitBuild(g,g.id('main.mjs'),
  {manualChunks:{chosen:[g.id('dep.mjs')]}}, {external:[g.id('dep.mjs')]}), 'EXTERNAL_MODULES_CANNOT_BE_TRANSFORMED_TO_MODULES');
''').value == {'type': 'boolean', 'value': True}


def test_F10_T07():
    assert splitting_probe(r'''
const g = graph({
  'main.mjs': "import {value} from './dep.mjs'; export const result = value; export const load = () => import('./lazy.mjs');",
  'dep.mjs': 'export const value = 37;',
  'lazy.mjs': 'export const lazy = 59;'
});
const manualChunks = {selected:[g.id('dep.mjs')]};
for (const options of [{manualChunks}, {inlineDynamicImports:true}, {preserveModules:true}]) {
  const r = await splitBuild(g,g.id('main.mjs'),options);
  const load = await splitRuntime(r); const value = await load(splitEntry(r,g.id('main.mjs')));
  assert.equal(value.result,37); assert.equal((await value.load()).lazy,59);
}
for (const incompatible of [{inlineDynamicImports:true},{preserveModules:true}]) {
  await requestFailure(() => splitBuild(g,g.id('main.mjs'),{manualChunks,...incompatible}), 'INVALID_OPTION');
}
''').value == {'type': 'boolean', 'value': True}
