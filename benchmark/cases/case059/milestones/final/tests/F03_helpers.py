# feature: F03
"""External-dependency probes using F02 fixtures and an independent Babel parser."""

import json

from _helpers import support_file
from F02_helpers import bundling_probe


def external_probe(body):
    prelude = r'''
const { createRequire, registerHooks } = await import('node:module');
const { relative, isAbsolute } = await import('node:path');
const oracleRequire = createRequire(import.meta.url);
'''
    prelude += 'const babel = oracleRequire(' + json.dumps(str(support_file('F03_babel_parser.cjs'))) + ');\n'
    prelude += r'''
function syntax(code) {
  return babel.parse(code, {sourceType: 'module', plugins: ['sourcePhaseImports', 'deprecatedImportAssert'], createImportExpressions: true}).program;
}
function nodes(tree, type) {
  const found = [];
  function visit(value) {
    if (!value || typeof value !== 'object') return;
    if (value.type === type) found.push(value);
    for (const child of Object.values(value)) {
      if (Array.isArray(child)) child.forEach(visit);
      else if (child && typeof child === 'object') visit(child);
    }
  }
  visit(tree);
  return found;
}
function specifiers(chunk) {
  const tree = syntax(chunk.code);
  return [...nodes(tree, 'ImportDeclaration'), ...nodes(tree, 'ExportNamedDeclaration'),
    ...nodes(tree, 'ExportAllDeclaration')].filter(n => n.source).map(n => n.source.value);
}
async function externalOutput(g, settings = {}, output = {format: 'es'}, entry = 'main.mjs') {
  const warnings = [];
  const bundle = await velora({input: g.id(entry), ...settings, onwarn: w => warnings.push(w)});
  try {
    const result = await bundle.generate(output);
    const chunks = result.output.filter(o => o.type === 'chunk');
    assert.ok(chunks.length);
    return {chunks, chunk: chunks.find(c => c.isEntry), warnings};
  } finally { await bundle.close(); }
}
async function outputFailure(bundle, output, code) {
  await assert.rejects(async () => { await bundle.generate(output); }, e => e.code === code);
}
function attributes(list) {
  return Object.fromEntries(list.map(a => [a.key.name ?? a.key.value, a.value.value]));
}
function deliver(chunks, root) {
  for (const chunk of chunks) {
    const file = join(root, chunk.fileName);
    mkdirSync(dirname(file), {recursive: true});
    writeFileSync(file, chunk.code);
  }
}
// Observe the selected host loader and its real result, without editing code.
async function dynamicNamespace(chunk, specifier, native, expectedAttributes = {}, source) {
  const dependencyFile = 'node_modules/' + specifier + '/index.mjs';
  const host = graph({'loader.cjs': chunk.code, ...(source === undefined ? {} : {
    [dependencyFile]: source,
    ['node_modules/' + specifier + '/package.json']: JSON.stringify({type:'module', main:'index.mjs'})
  })});
  const fixtureUrl = pathToFileURL(host.id(dependencyFile)).href;
  const targetUrl = source === undefined ? pathToFileURL(specifier).href : fixtureUrl;
  const calls = [];
  let calling = true;
  const hooks = registerHooks({
    resolve(id, context, next) {
      if (source === undefined || id !== specifier) return next(id, context);
      return {url: fixtureUrl, shortCircuit: true};
    },
    load(url, context, next) {
      if (url !== targetUrl) return next(url, context);
      assert.equal(context.conditions.includes('import'), native, 'selected runtime loader');
      assert.equal(context.conditions.includes('require'), !native, 'selected runtime loader');
      if (!native) assert.equal(calling, false, 'CommonJS loading is asynchronous');
      assert.deepEqual({...context.importAttributes}, expectedAttributes);
      calls.push(url);
      // The test dependency accepts custom attributes; unrelated modules use
      // the ordinary host. Its supplied exports remain the result oracle.
      if (source !== undefined)
        return {format:'module', source, shortCircuit:true};
      return next(url, context);
    }
  });
  try {
    const loader = createRequire(host.id('loader.cjs'))(host.id('loader.cjs'));
    assert.deepEqual(calls, [], 'dependency loading waits for load()');
    const request = loader.load(); calling = false;
    assert.equal(typeof request?.then, 'function');
    const namespace = await request;
    assert.ok(calls.length > 0, 'the selected host loader supplies the result');
    return namespace;
  } finally { hooks.deregister(); }
}
'''
    return bundling_probe(prelude + body)
