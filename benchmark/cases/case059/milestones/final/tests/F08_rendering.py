# feature: F08
"""Acceptance tests for output additions, hooks, compatibility and validation."""
from F08_helpers import rendering_probe


def test_F08_T01():
    assert rendering_probe(r'''
for (const mode of ['direct', 'callback', 'plugin']) {
  const additions = {};
  for (const key of ['banner', 'intro', 'outro', 'footer']) {
    const declaration = key === 'banner' ? "var placementScope = 'outside';" :
      key === 'intro' ? "var placementScope = 'inside';" : '';
    const code = declaration + `trace.push('${key}'); scopes.push(placementScope);`;
    additions[key] = mode === 'direct' ? code : async () => { await Promise.resolve(); return code; };
  }
  const r = await render("trace.push('body'); scopes.push(placementScope); export const answer = 41;",
    outputOptions('iife', mode === 'plugin' ? {} : additions),
    mode === 'plugin' ? {plugins: [{name: 'async-additions', ...additions}]} : {});
  const trace = [], scopes = [];
  assert.equal((await runFormat(r, 'iife', {}, {trace, scopes})).value.answer, 41);
  assert.deepEqual(scopes, ['outside', 'inside', 'inside', 'inside', 'outside']);
  assert.deepEqual(trace, ['banner', 'intro', 'body', 'outro', 'footer']);
}
''').value == {'type': 'boolean', 'value': True}


def test_F08_T02():
    assert rendering_probe(r'''
const g = graph({'main.mjs': `globalThis.F08_value = "seed";
  export const read = () => globalThis.F08_value;
  export const readExtra = () => globalThis.F08_extra;`});
const hooks = [];
const dir = join(g.root, 'delivered');
const bundle = await velora({input: g.id('main.mjs'), plugins: [
  {name: 'first', buildStart() { this.emitFile({type: 'asset', fileName: 'remove.txt', source: 'discard'}); },
   async renderChunk(code) { await Promise.resolve(); hooks.push('render-first'); return {code: code + '\nglobalThis.F08_value += "-first";', map: null}; },
   generateBundle(options, files) {
     const chunk = Object.values(files).find(f => f.type === 'chunk');
     assert.equal(execute(chunk).read(), 'seed-first-second');
     chunk.code += '\nglobalThis.F08_extra = 17;';
     assert.equal(files['remove.txt'].source, 'discard');
     delete files['remove.txt'];
     this.emitFile({type: 'asset', fileName: 'kept.txt', source: 'initial'});
   }},
  {name: 'second', renderChunk(code) { hooks.push('render-second'); assert.equal(execute({code}).read(), 'seed-first'); return code + '\nglobalThis.F08_value += "-second";'; },
   generateBundle(options, files) { assert.equal(files['kept.txt'].source, 'initial'); files['kept.txt'].source = 'revised';
     assert.equal(execute(Object.values(files).find(f => f.type === 'chunk')).readExtra(), 17); },
   async writeBundle(options, files) { await Promise.resolve();
     for (const file of Object.values(files)) assert.equal(readFileSync(join(dir, file.fileName), 'utf8'), file.type === 'chunk' ? file.code : file.source);
     hooks.push('written');
   }}]});
try {
  const generated = await bundle.generate({format: 'cjs', exports: 'named'});
  const written = await bundle.write({format: 'cjs', exports: 'named', dir});
  for (const result of [generated, written]) {
    assert.deepEqual(new Set(result.output.map(f => f.type)), new Set(['chunk', 'asset']));
    assert.equal(result.output.some(f => f.fileName === 'remove.txt'), false);
    assert.equal(result.output.find(f => f.fileName === 'kept.txt').source, 'revised');
    assert.equal(execute(entryChunk(result)).read(), 'seed-first-second');
    assert.equal(execute(entryChunk(result)).readExtra(), 17);
  }
  assert.deepEqual(hooks, ['render-first', 'render-second', 'render-first', 'render-second', 'written']);
  assert.equal(existsSync(join(dir, 'remove.txt')), false);
  assertDelivered(written, dir);
} finally { await bundle.close(); }
''').value == {'type': 'boolean', 'value': True}


def test_F08_T03():
    assert rendering_probe(r'''
const g = graph({'main.mjs': 'export const value = 13;'});
for (const hook of ['renderChunk']) {
  const cause = new Error('caller-owned failure'); cause.code = 'F08_CAUSE';
  const notices = [];
  const bundle = await velora({input: g.id('main.mjs'), plugins: [{name: 'failure-source',
    [hook]() { throw cause; }, renderError(error) { notices.push(error); }}]});
  try {
    const clean = await render('export const value = 13;', {format: 'cjs'});
    assert.equal(execute(clean.chunk).value, 13);
    const error = await requestFailure(() => bundle.generate({format: 'cjs'}));
    assert.equal(error.code, 'PLUGIN_ERROR'); assert.equal(error.plugin, 'failure-source');
    assert.equal(error.hook, hook); assert.equal(error.pluginCode, 'F08_CAUSE');
    assert.equal(notices.length, 1); assert.equal(notices[0].pluginCode, 'F08_CAUSE');
  } finally { await bundle.close(); }
}
''').value == {'type': 'boolean', 'value': True}


def test_F08_T04():
    assert rendering_probe(r'''
const warnings = [], buildCalls = [];
const g = graph({'main.mjs': `export const value = () => globalThis.F08_scoped || "base";`});
// Independent first-output control keeps generation count from explaining scoping.
const control = await velora({input: g.id('main.mjs'), onwarn: w => warnings.push(w)});
try {
  assert.equal(execute(entryChunk(await control.generate({format: 'cjs'}))).value(), 'base');
} finally { await control.close(); }
const bundle = await velora({input: g.id('main.mjs'), onwarn: w => warnings.push(w)});
try {
  for (const hook of ['resolveId', 'load', 'transform']) {
    warnings.length = 0;
    const plugin = {name: 'scoped-' + hook, [hook]() { buildCalls.push(hook); },
      renderChunk(code) { return code + '\nglobalThis.F08_scoped = "scoped";'; }};
    const a = await bundle.generate({format: 'cjs', plugins: [plugin]});
    assert.equal(execute(entryChunk(a)).value(), 'scoped');
    assert.ok(warnings.some(w => w.code === 'INPUT_HOOK_IN_OUTPUT_PLUGIN'), hook);
  }
  const b = await bundle.generate({format: 'cjs'});
  const c = await bundle.generate({format: 'cjs', plugins: [{name: 'other', renderChunk(code) { return code + '\nglobalThis.F08_scoped = "other";'; }}]});
  assert.equal(execute(entryChunk(b)).value(), 'base');
  assert.equal(execute(entryChunk(c)).value(), 'other');
  assert.deepEqual(buildCalls, []);
} finally { await bundle.close(); }
''').value == {'type': 'boolean', 'value': True}


def test_F08_T05():
    assert rendering_probe(r'''
const seen = [];
const r = await render("export const load = () => import('remote');", {format: 'cjs'}, {
  external: ['remote'], plugins: [{name: 'dynamic-customizer',
    renderDynamicImport(info) { seen.push([info.targetModuleId, info.format]); return {left: 'customLoad(', right: ')'}; }}]});
assert.deepEqual(seen, [['remote', 'cjs']]);
const calls = nodes(syntax(r.chunk.code), 'CallExpression').filter(n => n.callee.name === 'customLoad');
assert.equal(calls.length, 1); assert.equal(calls[0].arguments[0].value, 'remote');
const observed = [];
const value = execute(r.chunk, {customLoad: async id => { observed.push(id); return {answer: 61}; }});
assert.equal((await value.load()).answer, 61); assert.deepEqual(observed, ['remote']);
''').value == {'type': 'boolean', 'value': True}


def test_F08_T06():
    assert rendering_probe(r'''
for (const format of formats) {
  const custom = await render('export const values = [import.meta.url, import.meta.custom];', outputOptions(format), {
    plugins: [{name: 'metadata', resolveImportMeta(property) {
      return JSON.stringify(property === 'url' ? 'custom-location' : 'custom-value');
    }}]});
  assert.deepEqual(plain((await runFormat(custom, format, {module: {uri: 'file:///custom-runtime.js'}})).value.values), ['custom-location', 'custom-value']);
}
// Native ES and SystemJS use their actual delivered module location.
for (const format of ['es', 'system']) {
  const r = await render('export const values = [import.meta.url, import.meta.notPresent];', {format});
  const expected = pathToFileURL(join(temporary, 'execution-' + runNumber, r.chunk.fileName)).href;
  const values = (await runFormat(r, format)).value.values;
  assert.equal(new URL(values[0]).href, expected); assert.equal(values[1], undefined);
}
for (const format of legacy) {
  const r = await render('export const values = [import.meta.url, import.meta.notPresent];', outputOptions(format));
  const file = join(temporary, r.chunk.fileName), url = pathToFileURL(file).href;
  const sandbox = format === 'cjs' ? {URL, __filename: file} : format === 'amd' ? {URL, document: {baseURI: url}} :
    {URL, document: {currentScript: {src: url, tagName: 'SCRIPT'}, baseURI: url}};
  let value;
  if (format === 'cjs') { sandbox.exports = {}; sandbox.module = {exports: sandbox.exports}; sandbox.require = id => oracleRequire(id); }
  if (format === 'amd') { sandbox.define = (ids, factory) => {
    const exports = {}; factory(...ids.map(id => id === 'exports' ? exports : (assert.equal(id, 'module'), {uri: url})));
    value = exports;
  }; sandbox.define.amd = {}; }
  vm.runInNewContext(r.chunk.code, sandbox, {timeout: 2000});
  if (format === 'cjs') value = sandbox.module.exports;
  if (format === 'iife' || format === 'umd') value = sandbox.Library;
  assert.equal(new URL(value.values[0]).href, url); assert.equal(value.values[1], undefined);
}
''').value == {'type': 'boolean', 'value': True}


def test_F08_T07():
    assert rendering_probe(r'''
const source = "import * as dep from 'dep'; export var values = [dep.named, dep.default];";
for (const generatedCode of [undefined, 'es5', 'es2015']) {
  const options = outputOptions('iife', generatedCode === undefined ? {interop: 'auto'} : {generatedCode, interop: 'auto'});
  const r = await render(source, options);
  acorn.parse(r.chunk.code, {ecmaVersion: generatedCode === 'es2015' ? 6 : 5});
  assert.deepEqual(plain((await runFormat(r, 'iife', {dep: {named: 7, default: 8, __esModule: true}})).value.values), [7, 8]);
  const retained = await render('export const fn = (value = 4) => value ** 2;', options);
  const fn = (await runFormat(retained, 'iife')).value.fn;
  const authored = acorn.parse('(' + Function.prototype.toString.call(fn) + ')', {ecmaVersion: 2022}).body[0].expression;
  assert.equal(authored.type, 'ArrowFunctionExpression');
  assert.equal(authored.params.length, 1);
  const parameter = authored.params[0];
  assert.equal(parameter.type, 'AssignmentPattern'); assert.equal(parameter.right.value, 4);
  assert.ok(nodes(authored.body, 'BinaryExpression').some(n => n.operator === '**' &&
    n.left.name === parameter.left.name && n.right.value === 2));
  assert.equal(fn(), 16); assert.equal(fn(7), 49);
}
''').value == {'type': 'boolean', 'value': True}


def test_F08_T08():
    assert rendering_probe(r'''
const source = 'export function calc ( value ) { return value +  9; }\n';
for (const strict of [undefined, false]) {
  for (const format of [...legacy, 'system']) {
    const r = await render(source, outputOptions(format, strict === undefined ? {} : {strict}));
    const ast = syntax(r.chunk.code);
    assert.equal(nodes(ast, 'Directive').some(n => n.value.value === 'use strict'), strict !== false);
    assert.equal((await runFormat(r, format)).value.calc(4), 13);
  }
}
const normal = await render(source, outputOptions('iife'));
const compact = await render(source, outputOptions('iife', {compact: true}));
for (const r of [normal, compact]) {
  const fn = nodes(syntax(r.chunk.code), 'FunctionDeclaration')[0];
  const addition = nodes(fn.body, 'BinaryExpression').find(n => n.operator === '+');
  // Retained caller code stays spaced; readable reformatting is accepted.
  assert.match(r.chunk.code.slice(addition.left.end, addition.right.start), /\s+\+\s+/);
  assert.equal((await runFormat(r, 'iife')).value.calc(6), 15);
}
// Compare optional whitespace only in support code, excluding the retained function.
function supportSpaces(r) {
  const fn = nodes(syntax(r.chunk.code), 'FunctionDeclaration')[0];
  return (r.chunk.code.slice(0, fn.start) + r.chunk.code.slice(fn.end)).match(/\s/g)?.length ?? 0;
}
assert.ok(supportSpaces(compact) < supportSpaces(normal));
''').value == {'type': 'boolean', 'value': True}


def test_F08_T09():
    assert rendering_probe(r'''
const g = graph({'main.mjs': 'export const value = 29;'});
for (const promote of [false, true]) {
  const warnings = []; let promoted = false;
  const fileName = promote ? 'checked-promotion.mjs' : 'checked-warning.mjs';
  const settings = {input: g.id('main.mjs'), onwarn(w) {
    warnings.push(w); if (promote && w.code === 'CHUNK_INVALID') { promoted = true; throw new Error('caller promotion'); }
  }, plugins: [{name: 'malformed', renderChunk() { return 'const broken = ;'; }}]};
  const uncheckedBundle = await velora(settings);
  let unchecked;
  try { unchecked = await uncheckedBundle.generate({format: 'es', entryFileNames: fileName}); }
  finally { await uncheckedBundle.close(); }
  const bundle = await velora(settings);
  try {
    assert.equal(entryChunk(unchecked).code.trim(), 'const broken = ;');
    assert.equal(warnings.length, 0);
    if (promote) await requestFailure(() => bundle.generate({format: 'es', validate: true, entryFileNames: fileName}));
    else {
      const checked = await bundle.generate({format: 'es', validate: true, entryFileNames: fileName});
      assert.equal(entryChunk(checked).code, entryChunk(unchecked).code);
      assert.throws(() => acorn.parse(entryChunk(checked).code, {ecmaVersion: 2022, sourceType: 'module'}));
    }
    // FP-08.07 fixes which chunk is identified, not its diagnostic carrier.
    const escaped = fileName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const token = new RegExp('(^|[^A-Za-z0-9_$.-])' + escaped + '(?=$|[^A-Za-z0-9_$./-])');
    assert.ok(warnings.some(w => w.code === 'CHUNK_INVALID' &&
      ([w.loc?.file,w.id].some(id => typeof id === 'string' &&
        (id === fileName || id.replaceAll('\\','/').endsWith('/'+fileName))) || token.test(w.message ?? ''))));
    assert.equal(promoted, promote);
  } finally { await bundle.close(); }
}
const clean = await render('export const value = 29;', {format: 'cjs', validate: true});
assert.equal(execute(clean.chunk).value, 29); assert.equal(clean.warnings.length, 0);
''').value == {'type': 'boolean', 'value': True}


def test_F08_T10():
    assert rendering_probe(r'''
const seen = [];
const r = await render('export const value = 43;', {format: 'es'}, {plugins: [
  {name: 'amend', outputOptions(options) { seen.push(options.format); options.format = 'iife'; options.name = 'Intermediate'; return null; }},
  {name: 'replace', outputOptions(options) { seen.push([options.format, options.name]); return {...options, format: 'cjs', banner: 'globalThis.amended = 11;'}; }},
  {name: 'last', outputOptions(options) { seen.push([options.format, options.name]); options.footer = 'globalThis.finished = 19;'; }}
]});
assert.deepEqual(seen, ['es', ['iife', 'Intermediate'], ['cjs', 'Intermediate']]);
const {value, sandbox} = await runFormat(r, 'cjs');
assert.equal(value.value, 43); assert.equal(sandbox.amended, 11); assert.equal(sandbox.finished, 19);
''').value == {'type': 'boolean', 'value': True}
