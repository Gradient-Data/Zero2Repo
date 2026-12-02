# feature: F03
"""Acceptance tests for external dependency selection and generated references."""

from F03_helpers import external_probe


def test_F03_T01():
    assert external_probe(r'''
for (const external of [['outside'], /^outside$/, id => id === 'outside']) {
  const g = graph({
    'main.mjs': `import {value} from 'outside'; import {local} from './local.mjs';
      export const result = value + local; export {bonus} from 'outside';`,
    'local.mjs': `export const local = 13;`
  });
  const resolved = [];
  const {chunk} = await externalOutput(g, {external, plugins: [{name: 'substitute', resolveId(id) {
    resolved.push(id); if (id === 'outside') return '\0substitute';
  }, load(id) { if (id === '\0substitute') return 'export const value=-999, bonus=-999;'; }}]},
    {format: 'cjs', exports: 'named'});
  assert.deepEqual(chunk.imports, ['outside']);
  assert.ok(!resolved.includes('outside'), 'unresolved external declaration precedes plugin resolution');
  assert.deepEqual(Object.keys(chunk.modules).sort(), [g.id('main.mjs'), g.id('local.mjs')].sort());
  const calls = [];
  const actual = execute(chunk, {require(id) { calls.push(id); assert.equal(id, 'outside'); return {value: 37, bonus: 81}; }});
  assert.equal(actual.result, 50); assert.equal(actual.bonus, 81); assert.ok(calls.length);
}
const g = graph({
  'main.mjs': `export {kept} from './keep.mjs'; export {inlined} from './other/inline.mjs';`,
  'keep.mjs': `import {value} from './kept-dep.mjs'; export const kept=value;`,
  'other/inline.mjs': `import {value} from './kept-dep.mjs'; export const inlined=value;`,
  'kept-dep.mjs': `export const value=-999;`,
  'other/kept-dep.mjs': `export const value=17;`
});
const {chunk} = await externalOutput(g, {external(id, importer, resolved) {
  return resolved && id.endsWith('/kept-dep.mjs') && importer === g.id('keep.mjs');
}}, {format: 'cjs', exports: 'named'});
const actual = execute(chunk, {require() { return {value: 63}; }});
assert.equal(actual.kept, 63); assert.equal(actual.inlined, 17);
assert.equal(chunk.imports.length, 1);
''').value == {'type': 'boolean', 'value': True}


def test_F03_T02():
    assert external_probe(r'''
const g = graph({'main.mjs': `import {value} from 'missing-package'; export const result=value+9;`,
  'local.mjs': `import {value} from './missing.mjs'; export {value};`});
const {chunk, warnings} = await externalOutput(g, {}, {format: 'cjs', exports: 'named'});
const warning = warnings.find(w => w.code === 'UNRESOLVED_IMPORT');
assert.ok(warning); assert.equal(warning.exporter, 'missing-package'); assert.equal(warning.id, g.id('main.mjs'));
assert.deepEqual(chunk.imports, ['missing-package']);
assert.equal(execute(chunk, {require(id) { assert.equal(id, 'missing-package'); return {value: 24}; }}).result, 33);
const error = await rejected(g, 'local.mjs');
assert.equal(error.code, 'UNRESOLVED_IMPORT'); assert.equal(error.exporter, './missing.mjs');
assert.equal(error.id, g.id('local.mjs'));
''').value == {'type': 'boolean', 'value': True}


def test_F03_T03():
    assert external_probe(r'''
for (const paths of [{original: 'replacement'}, id => id === 'original' ? 'replacement' : id]) {
  const g = graph({'main.mjs': `import {value} from 'original'; export const result=value*3;`});
  const {chunk} = await externalOutput(g, {external: ['original']}, {format: 'es', paths});
  assert.deepEqual(specifiers(chunk), ['replacement']);
  const cjs = await externalOutput(g, {external: ['original']}, {format: 'cjs', paths});
  assert.equal(execute(cjs.chunk, {require(id) { assert.equal(id, 'replacement'); return {value: 14}; }}).result, 42);
}
for (const policy of [undefined, 'ifRelativeSource', true, false]) {
  const g = graph({'vendor/relative.mjs': 'export const relativeValue=21;',
    'vendor/absolute.mjs': 'export const absoluteValue=34;'});
  writeFileSync(g.id('shared.mjs'), `import {relativeValue} from './vendor/relative.mjs';
    import {absoluteValue} from ${JSON.stringify(g.id('vendor/absolute.mjs'))};
    export const result=relativeValue+absoluteValue;`);
  for (const entry of ['a', 'b']) {
    mkdirSync(g.id('entries/'+entry), {recursive:true});
    writeFileSync(g.id('entries/'+entry+'/main.mjs'), `export {result} from '../../shared.mjs';`);
  }
  const settings = {input: [g.id('entries/a/main.mjs'), g.id('entries/b/main.mjs')],
    external: (id, importer, resolved) => resolved && id.startsWith(g.id('vendor/'))};
  if (policy !== undefined) settings.makeAbsoluteExternalsRelative = policy;
  const {chunks} = await externalOutput(g, settings, {format:'es', entryFileNames:'[name]-[hash].mjs', chunkFileNames:'nested/[name]-[hash].mjs'});
  const references = chunks.flatMap(c => specifiers(c).map(id => ({chunk:c, id})))
    .filter(r => r.id.endsWith('/relative.mjs') || r.id.endsWith('/absolute.mjs'));
  assert.ok(references.some(r => r.id.endsWith('/relative.mjs')));
  assert.ok(references.some(r => r.id.endsWith('/absolute.mjs')));
  for (const {chunk, id} of references) {
    const relativeOrigin = id.endsWith('/relative.mjs');
    const converted = policy === true || (policy !== false && relativeOrigin);
    assert.equal(isAbsolute(id), !converted);
    const expected = g.id('vendor/'+(relativeOrigin ? 'relative' : 'absolute')+'.mjs');
    assert.equal(resolve(dirname(join(g.id('entries'), chunk.fileName)), id), expected);
  }
  deliver(chunks, g.id('entries'));
  for (const chunk of chunks.filter(c => c.isEntry)) {
    assert.equal((await import(pathToFileURL(join(g.id('entries'), chunk.fileName)).href)).result, 55);
  }
}
''').value == {'type': 'boolean', 'value': True}


def test_F03_T04():
    assert external_probe(r'''
const g = graph({'main.mjs': `import source binary from 'binary-module'; export function read() {return binary;}`,
  'local.mjs': `import source binary from './binary.mjs'; export function read() {return binary;}`,
  'binary.mjs': 'export default 7;'});
const settings = {input:g.id('main.mjs'), external:['binary-module'], onwarn() {}};
const bundle = await velora(settings);
try {
  const {output} = await bundle.generate({format:'es'});
  const imports = nodes(syntax(output.find(c => c.type === 'chunk').code), 'ImportDeclaration');
  assert.equal(imports.length, 1); assert.equal(imports[0].phase, 'source');
  assert.equal(imports[0].source.value, 'binary-module');
  assert.ok(output.find(c => c.type === 'chunk').exports.includes('read'));
  // Adapt only the unsupported host import phase, keeping the generated
  // binding and expressions intact so the imported value must reach read().
  const code = output.find(c => c.type === 'chunk').code;
  const dependency = 'data:text/javascript;base64,' + Buffer.from(
    'export default Object.freeze({kind:"source-value", bytes:[13,71,29]});').toString('base64');
  const expected = (await import(dependency)).default;
  const local = imports[0].specifiers[0].local.name;
  const runnable = code.slice(0, imports[0].start) +
    `import ${local} from ${JSON.stringify(dependency)};` + code.slice(imports[0].end);
  const namespace = await import('data:text/javascript;base64,' + Buffer.from(runnable).toString('base64'));
  assert.equal(namespace.read(), expected);
  for (const format of ['cjs', 'amd', 'iife', 'umd', 'system']) {
    await outputFailure(bundle, {format, name:'Example', globals:{'binary-module':'binary'}}, 'SOURCE_PHASE_FORMAT_UNSUPPORTED');
  }
} finally { await bundle.close(); }
assert.equal((await rejected(g, 'local.mjs')).code, 'NON_EXTERNAL_SOURCE_PHASE_IMPORT');
''').value == {'type': 'boolean', 'value': True}


def test_F03_T05():
    assert external_probe(r'''
const g = graph({
  'main.mjs': `import data from 'data-module' with {type:'json', mode:'strict'}; export function read() {return data;}`,
  'dynamic.mjs': `export function load() { return import('data-module', {with:{type:'json', mode:'strict'}}); }`
});
for (const enabled of [undefined, true, false]) {
  const output = {importAttributesKey:'with', ...(enabled === undefined ? {} : {externalImportAttributes:enabled})};
  const es = await externalOutput(g, {external:['data-module']}, {format:'es', ...output});
  const declarations = nodes(syntax(es.chunk.code), 'ImportDeclaration')
    .filter(node => node.source.value === 'data-module');
  assert.ok(declarations.length > 0);
  for (const declaration of declarations)
    assert.deepEqual(attributes(declaration.attributes ?? []), enabled === false ? {} : {type:'json', mode:'strict'});
  const dependency = 'data:text/javascript;base64,' + Buffer.from('export default Object.freeze({token:37});').toString('base64');
  const expected = (await import(dependency)).default;
  let runnable = es.chunk.code;
  for (const declaration of [...declarations].sort((a,b)=>b.start-a.start))
    runnable = runnable.slice(0,declaration.source.start) + JSON.stringify(dependency) + ';' + runnable.slice(declaration.end);
  const namespace = await import('data:text/javascript;base64,' + Buffer.from(runnable).toString('base64'));
  assert.equal(namespace.read(), expected);
  const cjs = await externalOutput(g, {external:['data-module']}, {format:'cjs', ...output}, 'dynamic.mjs');
  const sentinel = 'native-result-' + String(enabled);
  const actual = await dynamicNamespace(cjs.chunk, 'data-module', true,
    enabled === false ? {} : {type:'json', mode:'strict'}, 'export default '+JSON.stringify(sentinel)+';');
  assert.equal(actual.default, sentinel);
}
''').value == {'type': 'boolean', 'value': True}


def test_F03_T06():
    assert external_probe(r'''
for (const inconsistent of [false, true]) {
  const g = graph({'main.mjs': `export {a} from './a.mjs'; export {b} from './b.mjs';`,
    'a.mjs': `import data from 'data-module' with {type:'json'}; export const a=data.value;`,
    'b.mjs': `import data from 'data-module' with {type:'${inconsistent ? 'other' : 'json'}'}; export const b=data.value+1;`});
  const {chunk, warnings} = await externalOutput(g, {external:['data-module']}, {format:'cjs'});
  assert.equal(warnings.some(w => w.code === 'INCONSISTENT_IMPORT_ATTRIBUTES'), inconsistent);
  const actual = execute(chunk, {require(id) { assert.equal(id, 'data-module'); return {value:28}; }});
  assert.equal(actual.a, 28); assert.equal(actual.b, 29);
}
''').value == {'type': 'boolean', 'value': True}


def test_F03_T07():
    assert external_probe(r'''
const g = graph({'esm.mjs': `export default await Promise.resolve(71); export const value=29;`,
  'common.cjs': `module.exports={value:43};`,
  'marked.cjs': `exports.__esModule=true; exports.default=67; exports.value=89;`});
writeFileSync(g.id('main.mjs'), `export function load() {return import(${JSON.stringify(g.id('esm.mjs'))});}`);
const nativeOutput = await externalOutput(g, {external:id => id === g.id('esm.mjs')}, {format:'cjs'});
const ns = await dynamicNamespace(nativeOutput.chunk, g.id('esm.mjs'), true);
assert.equal(ns.default, 71); assert.equal(ns.value, 29);
for (const [file, interop, expectedDefault, expectedValue] of [
  ['common.cjs', 'default', {value:43}, 43],
  ['marked.cjs', 'auto', 67, 89],
  ['marked.cjs', 'esModule', 67, 89]
]) {
  const fixture = graph({[file]: file === 'common.cjs' ? 'module.exports={value:43};' :
    'exports.__esModule=true; exports.default=67; exports.value=89;'});
  writeFileSync(fixture.id('main.mjs'), `export function load() {return import(${JSON.stringify(fixture.id(file))});}`);
  const {chunk} = await externalOutput(fixture, {external:id => id === fixture.id(file)}, {format:'cjs', dynamicImportInCjs:false, interop});
  const actual = await dynamicNamespace(chunk, fixture.id(file), false);
  assert.deepEqual(plain(actual.default), expectedDefault); assert.equal(actual.value, expectedValue);
}
''').value == {'type': 'boolean', 'value': True}
