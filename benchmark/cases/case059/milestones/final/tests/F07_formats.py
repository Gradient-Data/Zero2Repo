# feature: F07
"""Acceptance tests for output formats and runtime interoperability."""
from F07_helpers import format_probe


def test_F07_T01():
    assert format_probe(r'''
for (const format of formats) {
  globalThis.F07_effect = 0;
  const r = await render('globalThis.F07_effect++; export const answer = 37; export default x => x + 4;', outputOptions(format));
  const {value, sandbox} = await runFormat(r, format, {}, {F07_effect: 0});
  assert.equal(value.answer, 37); assert.equal(value.default(8), 12);
  assert.equal(sandbox.F07_effect, 1);
}
const omitted = await render('export const result = 29;', {});
assert.equal((await runFormat(omitted, 'es')).value.result, 29);
await requestFailure(() => render('export const result = 29;', {format: 'unavailable'}), 'INVALID_OPTION');
delete globalThis.F07_effect;
''').value == {'type': 'boolean', 'value': True}


def test_F07_T02():
    assert format_probe(r'''
for (const format of ['iife', 'umd']) {
  const r = await render("import {value} from 'dep'; export const answer = value * 3;", outputOptions(format));
  assert.equal((await runFormat(r, format, {dep: {value: 17}})).value.answer, 51);
  const nested = await render('export const answer = 23;', {format, name: 'Chosen.Nested'});
  const sandbox = {}; vm.runInNewContext(nested.chunk.code, sandbox);
  assert.equal(sandbox.Chosen.Nested.answer, 23);
  const inferred = await render("import {value} from 'dep'; export const answer = value;", {format, name: 'Library'});
  assert.ok(inferred.warnings.some(w => w.code === 'MISSING_GLOBAL_NAME'));
}
await requestFailure(() => render('export const answer = 1;', {format: 'umd'}), 'MISSING_NAME_OPTION_FOR_IIFE_EXPORT');
const unnamed = await render('export const answer = 1;', {format: 'iife'});
assert.ok(unnamed.warnings.some(w => w.code === 'MISSING_NAME_OPTION_FOR_IIFE_EXPORT'));
''').value == {'type': 'boolean', 'value': True}


def test_F07_T03():
    assert format_probe(r'''
for (const format of ['iife', 'umd']) {
  for (const extend of [undefined, true]) {
    const r = await render('export const fresh = 31;', outputOptions(format, extend === undefined ? {} : {extend}));
    const {value} = await runFormat(r, format, {}, {Library: {old: 19}});
    assert.equal(value.fresh, 31);
    assert.equal(Object.hasOwn(value, 'old'), extend === true);
    if (extend) assert.equal(value.old, 19);
  }
}
const r = await render('export const fresh = 47;', outputOptions('umd', {noConflict: true}));
const previous = {old: 13};
const {value, sandbox} = await runFormat(r, 'umd', {}, {Library: previous});
assert.equal(value.fresh, 47); assert.notEqual(sandbox.Library, previous);
assert.equal(value.noConflict(), value); assert.equal(sandbox.Library, previous);
''').value == {'type': 'boolean', 'value': True}


def test_F07_T04():
    assert format_probe(r'''
const source = "import d, {named} from 'dep'; export const values = [d, named];";
for (const format of legacy) {
  for (const mode of [undefined, 'default', 'esModule', 'auto', 'compat']) {
    const cases = [
      [{default: 11, named: 21, __esModule: 'marked'}, mode === 'default' || mode === undefined ? 'self' : 11],
      [{default: 0, named: 22, __esModule: 0}, mode === 'esModule' || mode === 'compat' ? 0 : 'self'],
      [Object.assign(Object.create({default: 14}), {named: 23}), mode === 'esModule' || mode === 'compat' ? 14 : 'self']
    ];
    for (const [dep, expected] of cases) {
      const r = await render(source, outputOptions(format, mode === undefined ? {} : {interop: mode}));
      const values = (await runFormat(r, format, {dep})).value.values;
      assert.equal(values[0], expected === 'self' ? dep : expected); assert.equal(values[1], dep.named);
    }
  }
  // Compatibility tests an object predicate, not merely a truthy default.
  for (const dep of [null, 0, 'text', Object.assign(() => 1, {default: 99})]) {
    const r = await render("import d from 'dep'; export const value = d;", outputOptions(format, {interop: 'compat'}));
    assert.equal((await runFormat(r, format, {dep})).value.value, dep);
  }
  const r = await render("import a from 'dep'; import b from 'other'; export const values = [a,b];",
    outputOptions(format, {interop: id => id === 'dep' ? 'esModule' : 'defaultOnly'}));
  const other = {default: 9};
  assert.deepEqual(plain((await runFormat(r, format, {dep: {default: 7}, other})).value.values), [7, other]);
}
''').value == {'type': 'boolean', 'value': True}


def test_F07_T05():
    assert format_probe(r'''
for (const format of formats) {
  await requestFailure(() => render("import {named} from 'dep'; export const value = named;",
    outputOptions(format, {interop: 'defaultOnly'})), 'UNEXPECTED_NAMED_IMPORT');
  const stars = await render("export * from 'dep'; export const local = 8;", outputOptions(format, {interop: 'defaultOnly'}));
  assert.ok(stars.warnings.some(w => w.code === 'UNEXPECTED_NAMED_IMPORT'));
  // ES external modules are ordinary native files; SystemJS uses its registry.
  const dep = {default: 12, named: 24};
  const namespace = await render("import * as ns from 'dep'; export {ns};", outputOptions(format, {interop: 'defaultOnly'}));
  if (format === 'es') {
    for (const record of [stars, namespace]) {
      const root = join(temporary, 'native-dep-' + runNumber++); mkdirSync(root);
      writeFileSync(join(root, 'package.json'), JSON.stringify({type: 'module'}));
      const folder = join(root, 'node_modules', 'dep'); mkdirSync(folder, {recursive: true});
      writeFileSync(join(folder, 'package.json'), JSON.stringify({type: 'module', exports: './index.mjs'}));
      writeFileSync(join(folder, 'index.mjs'), 'export default 12; export const named = 24;');
      deliver(record.chunks, root);
      const value = await import(pathToFileURL(join(root, record.chunk.fileName)).href);
      if (record === stars) { assert.equal(value.named, 24); assert.equal(value.local, 8); }
      else { assert.equal(value.ns.default, 12); assert.equal(value.ns.named, 24); }
    }
  } else {
    const starValue = (await runFormat(stars, format, {dep})).value;
    assert.equal(starValue.named, 24); assert.equal(starValue.local, 8);
    const ns = (await runFormat(namespace, format, {dep})).value.ns;
    if (format === 'system') { assert.equal(ns.named, 24); assert.equal(ns.default, 12); }
    else { assert.deepEqual(Object.keys(ns), ['default']); assert.equal(ns.default, dep); }
  }
}
''').value == {'type': 'boolean', 'value': True}


def test_F07_T06():
    assert format_probe(r'''
for (const format of legacy) {
  for (const live of [undefined, false]) {
    const r = await render("import {named} from 'dep'; export {named}; export const read = () => named;",
      outputOptions(format, live === undefined ? {} : {externalLiveBindings: live}));
    const dep = {named: 16}; const {value} = await runFormat(r, format, {dep});
    assert.equal(value.named, 16); assert.equal(value.read(), 16);
    if (live === undefined) { dep.named = 35; assert.equal(value.named, 35); assert.equal(value.read(), 35); }
  }
}
''').value == {'type': 'boolean', 'value': True}


def test_F07_T07():
    assert format_probe(r'''
for (const format of legacy) {
  for (const freeze of [undefined, false]) {
    const r = await render("import * as ns from 'dep'; export {ns};", outputOptions(format, freeze === undefined ? {} : {freeze}));
    const dep = {named: 26}; const ns = (await runFormat(r, format, {dep})).value.ns;
    assert.equal(ns.named, 26); assert.equal(ns.default, dep);
    assert.equal(Object.isFrozen(ns), freeze === undefined);
    if (freeze === false) { ns.extra = 18; assert.equal(ns.extra, 18); }
  }
}
''').value == {'type': 'boolean', 'value': True}


def test_F07_T08():
    assert format_probe(r'''
for (const format of ['es', 'system']) {
  for (const chain of [false, true]) {
    const files = chain ? {
      'first.mjs': "globalThis.F07_trace.push('first:start'); await Promise.resolve(); globalThis.F07_trace.push('first:end'); export const value = 13;",
      'middle.mjs': "import {value} from './first.mjs'; globalThis.F07_trace.push('middle:start'); export const next = await Promise.resolve(value + 5); globalThis.F07_trace.push('middle:end');",
      'main.mjs': "import {next} from './middle.mjs'; globalThis.F07_trace.push('main'); export const result = await Promise.resolve(next * 2);"
    } : {'main.mjs': "globalThis.F07_trace.push('start'); export const result = await Promise.resolve(36); globalThis.F07_trace.push('end');"};
    const oracle = graph(files); globalThis.F07_trace = [];
    const expected = await native(oracle); const trace = [...globalThis.F07_trace];
    // Preserve module boundaries to exercise loader dependency-await scheduling.
    const r = await render(files, outputOptions(format, {preserveModules: chain}));
    globalThis.F07_trace = [];
    const {value} = await runFormat(r, format);
    assert.equal(value.result, expected.result); assert.deepEqual(globalThis.F07_trace, trace);
  }
  for (const chain of [false, true]) {
  const rejectedSource = "globalThis.F07_trace.push('before'); await Promise.reject(new Error('F07 rejection')); globalThis.F07_trace.push('after'); export const value = 1;";
  const files = chain ? {
    'first.mjs': rejectedSource,
    'middle.mjs': "import {value} from './first.mjs'; globalThis.F07_trace.push('middle'); export const next = value + 2;",
    'main.mjs': "import {next} from './middle.mjs'; globalThis.F07_trace.push('main'); export const result = next;"
  } : {'main.mjs': rejectedSource};
  const oracle = graph(files); globalThis.F07_trace = [];
  await assert.rejects(() => native(oracle), e => e.message === 'F07 rejection');
  const expectedTrace = [...globalThis.F07_trace];
  const r = await render(files, outputOptions(format, {preserveModules: chain})); globalThis.F07_trace = [];
  await assert.rejects(() => runFormat(r, format), e => e.message === 'F07 rejection');
  assert.deepEqual(globalThis.F07_trace, expectedTrace);
  }
}
delete globalThis.F07_trace;
''').value == {'type': 'boolean', 'value': True}


def test_F07_T09():
    assert format_probe(r'''
for (const format of legacy) {
  const control = await render('export const value = 19;', outputOptions(format));
  assert.equal((await runFormat(control, format)).value.value, 19);
  for (const source of ['export const value = await Promise.resolve(19);',
    'for await (const item of [1, 2]) globalThis.F07_item = item; export const value = 19;']) {
    await requestFailure(() => render(source, outputOptions(format)), 'INVALID_TLA_FORMAT');
  }
}
''').value == {'type': 'boolean', 'value': True}


def test_F07_T10():
    assert format_probe(r'''
for (const format of legacy) {
  for (const esModule of [undefined, true, false]) {
    for (const hasDefault of [false, true]) {
      const r = await render('export const named = 27;' + (hasDefault ? 'export default 15;' : ''),
        outputOptions(format, {exports: 'named', ...(esModule === undefined ? {} : {esModule})}));
      const {value} = await runFormat(r, format);
      assert.equal(value.named, 27); if (hasDefault) assert.equal(value.default, 15);
      assert.equal(value.__esModule === true, esModule === true || (esModule === undefined && hasDefault));
    }
    const r = await render('export default {value: 33};', outputOptions(format, esModule === undefined ? {} : {esModule}));
    const {value} = await runFormat(r, format); assert.equal(value.value, 33);
    assert.equal(Object.hasOwn(value, '__esModule'), false);
  }
}
''').value == {'type': 'boolean', 'value': True}
