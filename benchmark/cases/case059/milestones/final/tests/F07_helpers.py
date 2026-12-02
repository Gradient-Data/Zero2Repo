# feature: F07
"""Runtime execution of format outputs, reusing earlier graph/build helpers."""
import json

from _helpers import support_file
from F04_helpers import delivery_probe


def format_probe(body):
    return delivery_probe('const {System: systemPrototype} = oracleRequire(' +
                   json.dumps(str(support_file('F07_system_node.cjs'))) + ');\n' + r'''
const legacy = ['cjs', 'amd', 'iife', 'umd'];
const formats = ['es', ...legacy, 'system'];
let runNumber = 0;
async function render(source, options = {}, settings = {}) {
  const files = typeof source === 'string' ? {'main.mjs': source} : source;
  const g = graph(files);
  return externalOutput(g, {external: ['dep', 'other'], ...settings}, options);
}
async function runFormat(record, format, deps = {}, initial = {}) {
  const sandbox = {...initial};
  if (format === 'es' || format === 'system') {
    const root = join(temporary, 'execution-' + runNumber++);
    mkdirSync(root);
    writeFileSync(join(root, 'package.json'), JSON.stringify({type: 'module'}));
    deliver(record.chunks, root);
    const url = pathToFileURL(join(root, record.chunk.fileName)).href;
    if (format === 'es') return {value: await import(url), sandbox: globalThis};
    const loader = new systemPrototype.constructor();
    const originalResolve = loader.resolve.bind(loader);
    loader.resolve = (id, parent) => Object.hasOwn(deps, id) ? 'external:' + id : originalResolve(id, parent);
    for (const [id, value] of Object.entries(deps)) loader.set('external:' + id, value);
    return {value: await loader.import(url), sandbox: globalThis};
  }
  let value;
  if (format === 'cjs') {
    sandbox.exports = {}; sandbox.module = {exports: sandbox.exports};
    sandbox.require = id => { assert.ok(Object.hasOwn(deps, id), id); return deps[id]; };
  } else if (format === 'amd') {
    sandbox.define = (ids, factory) => {
      if (typeof ids === 'function') { factory = ids; ids = []; }
      const exports = {};
      const returned = factory(...ids.map(id => id === 'exports' ? exports :
        (assert.ok(Object.hasOwn(deps, id), id), deps[id])));
      value = returned === undefined ? exports : returned;
    };
    sandbox.define.amd = {};
  } else {
    for (const [id, dependency] of Object.entries(deps)) sandbox['External_' + id] = dependency;
  }
  vm.runInNewContext(record.chunk.code, sandbox, {timeout: 2000});
  if (format === 'cjs') value = sandbox.module.exports;
  if (format === 'iife' || format === 'umd') value = sandbox.Library;
  assert.notEqual(value, undefined, format + ': ' + record.chunk.code);
  return {value, sandbox};
}
function outputOptions(format, extra = {}) {
  return {format, ...(legacy.includes(format) ? {name: 'Library', globals: {dep: 'External_dep', other: 'External_other'}} : {}), ...extra};
}
''' + body)
