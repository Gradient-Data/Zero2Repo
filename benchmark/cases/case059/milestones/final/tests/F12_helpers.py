# feature: F12
"""File-emission observations reuse the public plugin and delivery fixtures."""
from F05_helpers import plugin_probe


def emission_probe(body):
    return plugin_probe(r'''
let emissionRun = 0;
async function emissionBuild(plugin, sources = {entry:'export const control = 17;'}, settings = {}, output = {}) {
  const warnings = [];
  const bundle = await velora({input:'entry', ...settings,
    plugins:[virtual(sources), plugin], onwarn:w=>warnings.push(w)});
  try {
    const result = await bundle.generate({format:'es', ...output});
    return {result, warnings};
  } finally { await bundle.close(); }
}
async function emissionRuntime(result) {
  const root = join(temporary, 'emitted-' + emissionRun++);
  mkdirSync(root);
  writeFileSync(join(root,'package.json'), '{"type":"module"}');
  deliver(result.output.filter(o=>o.type==='chunk'),root);
  for (const asset of result.output.filter(o=>o.type==='asset')) {
    const path=join(root,asset.fileName); mkdirSync(dirname(path),{recursive:true});
    writeFileSync(path,asset.source);
  }
  return {root, load:chunk=>import(pathToFileURL(join(root,chunk.fileName)).href)};
}
function assetAt(result, name) {
  const found=result.output.filter(o=>o.type==='asset' && o.fileName===name);
  assert.equal(found.length,1); return found[0];
}
''' + body)
