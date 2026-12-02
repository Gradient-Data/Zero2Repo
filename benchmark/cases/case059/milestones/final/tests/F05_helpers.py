# feature: F05
"""Plugin probes reuse earlier public build, graph and execution fixtures."""

from F04_helpers import delivery_probe


def plugin_probe(body):
    return delivery_probe(r'''
function virtual(sources) {
  return {name: 'virtual-source', resolveId(id) { if (Object.hasOwn(sources, id)) return id; },
    load(id) { return sources[id] ?? null; }};
}
async function pluginBuild(plugins, settings = {}, output = {format: 'cjs', exports: 'named'}) {
  const bundle = await velora({input: 'entry', onwarn() {}, ...settings, plugins});
  try {
    const result = await bundle.generate(output);
    return {result, chunk: entryChunk(result), cache: bundle.cache, watchFiles: bundle.watchFiles};
  } finally { await bundle.close(); }
}
''' + body)
