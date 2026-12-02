# feature: F02
"""File-graph fixtures and executable public API probes for bundling."""

from _helpers import run_observation


def bundling_probe(body):
    imports = r'''
import assert from 'node:assert/strict';
import { velora } from 'velora';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync, symlinkSync, chmodSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import vm from 'node:vm';
import { createRequire as createCommonJsRequire } from 'node:module';
const temporary = mkdtempSync(join(tmpdir(), 'F02-'));
let graphCount = 0;
function graph(files) {
  const root = join(temporary, String(graphCount++));
  mkdirSync(root);
  for (const [name, source] of Object.entries(files)) {
    const id = join(root, name);
    mkdirSync(dirname(id), { recursive: true });
    writeFileSync(id, source);
  }
  return { root, id: name => join(root, name) };
}
async function bundled(g, entry = 'main.mjs', settings = {}) {
  const warnings = [];
  const bundle = await velora({ input: g.id(entry), ...settings, onwarn: w => warnings.push(w) });
  try {
    const result = await bundle.generate({ format: 'cjs', exports: 'named' });
    const chunks = result.output.filter(item => item.type === 'chunk' && item.isEntry);
    assert.equal(chunks.length, 1, 'single-entry fixture returns one entry chunk');
    return { chunk: chunks[0], warnings };
  } finally { await bundle.close(); }
}
function execute(chunk, globals = {}) {
  const exports = {};
  const fileName = join(temporary, chunk.fileName ?? 'bundle.cjs');
  const sandbox = { URL, __filename: fileName, require: createCommonJsRequire(fileName),
    ...globals, exports, module: { exports } };
  vm.runInNewContext(chunk.code, sandbox, { timeout: 2000 });
  return sandbox.module.exports;
}
// Normalize values across VM realms without losing undefined or numeric values.
function plain(value) {
  if (Array.isArray(value)) return Array.from(value, plain);
  if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([k,v]) => [k, plain(v)]));
  return value;
}
async function rejected(g, entry, settings = {}) {
  let error;
  try {
    const bundle = await velora({ input: g.id(entry), ...settings, onwarn() {} });
    await bundle.close();
  } catch (caught) { error = caught; }
  assert.ok(error, 'build must reject');
  return error;
}
async function native(g, entry = 'main.mjs') {
  return import(pathToFileURL(g.id(entry)).href);
}
'''
    result = run_observation('node', 'try {\n' + body + r'''
return success(true);
} finally { rmSync(temporary, { recursive: true, force: true }); }
''', imports=imports, timeout=40)
    assert result.status == 'success'
    assert result.value == {'type': 'boolean', 'value': True}
    # Reached only after the caller-authored JavaScript assertions finish.
    return result
