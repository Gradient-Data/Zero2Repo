# feature: F04
"""Output-delivery observations built on earlier feature fixtures."""

from F03_helpers import external_probe


# The source uses web platform primitives only, so the same fixture can be
# evaluated in Node and in an actual browser without a Node filesystem.
SUPPLIED_FILESYSTEM = r'''
function suppliedFilesystem(entries) {
  const files = new Map(entries), directories = new Set();
  function addParents(path) {
    for (let parent = path.slice(0, path.lastIndexOf('/')); parent; parent = parent.slice(0, parent.lastIndexOf('/'))) {
      directories.add(parent);
    }
    directories.add('/');
  }
  for (const path of files.keys()) addParents(path);
  const missing = path => Object.assign(new Error('fixture path absent'), {code: 'ENOENT', path});
  const fs = {
    async readFile(path, encoding) {
      if (!files.has(path)) throw missing(path);
      return encoding ? files.get(path) : new TextEncoder().encode(files.get(path));
    },
    async realpath(path) {
      if (!files.has(path) && !directories.has(path)) throw missing(path);
      return path;
    },
    async lstat(path) {
      if (!files.has(path) && !directories.has(path)) throw missing(path);
      return {isFile: () => files.has(path), isDirectory: () => directories.has(path), isSymbolicLink: () => false};
    },
    async readdir(path) {
      if (!directories.has(path)) throw missing(path);
      const prefix = path.endsWith('/') ? path : path + '/';
      return [...new Set([...files.keys(), ...directories].filter(p => p !== path && p.startsWith(prefix))
        .map(p => p.slice(prefix.length).split('/')[0]))];
    },
    async mkdir(path) { addParents(path); directories.add(path); },
    async writeFile(path, data) {
      files.set(path, typeof data === 'string' ? data : new TextDecoder().decode(data));
    }
  };
  return {files, fs};
}
'''


def delivery_probe(body):
    return external_probe(SUPPLIED_FILESYSTEM + r'''
const {readFileSync, existsSync, readdirSync} = await import('node:fs');
async function requestFailure(action, code) {
  let outcome;
  try { outcome = {value: await action()}; }
  catch (error) { outcome = {error}; }
  assert.ok(outcome.error instanceof Error, 'request must fail rather than return an output');
  if (code !== undefined) assert.equal(outcome.error.code, code);
  return outcome.error;
}
function entryChunk(result) {
  const entries = result.output.filter(o => o.type === 'chunk' && o.isEntry);
  assert.equal(entries.length, 1);
  return entries[0];
}
async function executeDelivered(result, root) {
  deliver(result.output.filter(o => o.type === 'chunk'), root);
  return import(pathToFileURL(join(root, entryChunk(result).fileName)).href);
}
function assertDelivered(result, root) {
  assert.ok(result.output.length > 0);
  for (const output of result.output) {
    const expected = output.type === 'chunk' ? output.code : output.source;
    const actual = readFileSync(join(root, output.fileName));
    assert.deepEqual(actual, Buffer.from(expected));
  }
}
''' + body)
