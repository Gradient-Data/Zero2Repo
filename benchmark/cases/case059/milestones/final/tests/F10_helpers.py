# feature: F10
"""Linked-output graph traversal and shared runtime loading for splitting tests."""
from F07_helpers import format_probe


def splitting_probe(body):
    return format_probe(r'''
async function splitBuild(g, input, output = {}, settings = {}, write = false) {
  const bundle = await velora({input, ...settings, onwarn() {}});
  try {
    const options = {format: 'es', ...output};
    if (write) options.dir = join(temporary, 'written-' + runNumber++);
    const result = await bundle[write ? 'write' : 'generate'](options);
    if (write) assertDelivered(result, options.dir);
    return {chunks: result.output.filter(o => o.type === 'chunk')};
  } finally { await bundle.close(); }
}
function splitEntry(record, id) {
  const found = record.chunks.filter(c => c.isEntry && c.facadeModuleId === id);
  assert.equal(found.length, 1, 'one entry facade for the selected input');
  return found[0];
}
function moduleOwners(record, id) {
  return record.chunks.filter(c => Object.hasOwn(c.modules, id));
}
function linkedChunks(record, start, dynamic = false) {
  const byName = new Map(record.chunks.map(c => [c.fileName, c]));
  const seen = new Set();
  function visit(chunk) {
    if (seen.has(chunk)) return;
    seen.add(chunk);
    for (const name of [...chunk.imports, ...(dynamic ? chunk.dynamicImports : [])]) {
      assert.ok(byName.has(name), 'internal dependency must have a delivered chunk');
      visit(byName.get(name));
    }
  }
  visit(start);
  return seen;
}
async function splitRuntime(record, format = 'es') {
  const root = join(temporary, 'linked-runtime-' + runNumber++);
  mkdirSync(root);
  writeFileSync(join(root, 'package.json'), JSON.stringify({type: format === 'es' ? 'module' : 'commonjs'}));
  deliver(record.chunks, root);
  if (format === 'es') return chunk => import(pathToFileURL(join(root, chunk.fileName)).href);
  if (format === 'system') {
    const loader = new systemPrototype.constructor();
    return chunk => loader.import(pathToFileURL(join(root, chunk.fileName)).href);
  }
  // Existing format executors receive resolved dependencies; cache each linked
  // chunk once so multiple entry loads share the same dependency instance.
  const cache = new Map();
  const byName = new Map(record.chunks.map(c => [c.fileName, c]));
  async function load(chunk) {
    if (cache.has(chunk.fileName)) return cache.get(chunk.fileName);
    const pending = (async () => {
      const deps = {};
      for (const name of chunk.imports) {
        assert.ok(byName.has(name), name);
        const path = relative(dirname(chunk.fileName), name).replaceAll('\\', '/');
        const specifier = path.startsWith('.') ? path : './' + path;
        const value = await load(byName.get(name));
        deps[specifier] = value;
        if (format === 'amd' && specifier.endsWith('.js')) deps[specifier.slice(0, -3)] = value;
      }
      return (await runFormat({chunk, chunks: record.chunks}, format, deps)).value;
    })();
    cache.set(chunk.fileName, pending);
    return pending;
  }
  return load;
}
''' + body)
