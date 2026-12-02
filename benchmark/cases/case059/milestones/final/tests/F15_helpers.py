# feature: F15
"""Configuration consumers using the existing graph/build execution probes."""

from F05_helpers import plugin_probe


def configuration_probe(body):
    return plugin_probe(r'''
const {loadConfigFile} = await import('velora/loadConfigFile');
const {spawnSync} = await import('node:child_process');
const cliPath = resolve('dist/bin/velora');
function configCli(g, args, environment = {}) {
  const result = spawnSync(process.execPath, [cliPath, ...args], {
    cwd: g.root, encoding: 'utf8', timeout: 15000,
    env: {...process.env, FORCE_COLOR: '0', NO_COLOR: '1', VELORA_FILTER_LOGS: '', ...environment}
  });
  if (result.error) throw result.error;
  assert.equal(result.signal, null, 'CLI must finish without a signal');
  return result;
}
function cliSuccess(result) {
  assert.equal(result.status, 0, result.stderr);
}
async function configuredValues(options) {
  const values = [];
  for (const option of options) {
    const bundle = await velora(option);
    try {
      for (const output of option.output) {
        const result = await bundle.generate(output);
        values.push(plain(execute(entryChunk(result))));
      }
    } finally { await bundle.close(); }
  }
  return values;
}
let deliveryNumber = 0;
async function deliveredValue(g, file) {
  if (file.endsWith('.cjs')) return plain(execute({code:readFileSync(g.id(file),'utf8')}));
  return import(pathToFileURL(g.id(file)).href+'?delivery='+deliveryNumber++);
}
''' + body)
