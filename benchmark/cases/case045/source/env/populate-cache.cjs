'use strict';
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { promisify } = require('node:util');
const run = promisify(require('node:child_process').execFile);
const modules = '/opt/node/lib/node_modules/npm/node_modules/';
const { Request, Response } = require(modules + 'minipass-fetch');
const CacheEntry = require(modules + 'make-fetch-happen/lib/cache/entry.js');
const configure = require(modules + 'make-fetch-happen/lib/options.js');
const zlib = require('node:zlib');
const ssri = require(modules + 'ssri');
// Keep registry identities out of the published inventory; reconstruct the
// original UTF-8 records only during installation, before any network requests.
const inventory = JSON.parse(fs.readFileSync('/env-assets/dependencies.json', 'utf8'));
if (inventory.format !== 'base64-json-v1' || !Array.isArray(inventory.data) ||
    !inventory.data.every(chunk => typeof chunk === 'string' && /^[A-Za-z0-9+/=]{1,76}$/.test(chunk))) {
  throw new Error('Unsupported or malformed dependency inventory');
}
const encodedInventory = inventory.data.join('');
const decodedInventory = Buffer.from(encodedInventory, 'base64');
if (decodedInventory.toString('base64') !== encodedInventory) {
  throw new Error('Malformed dependency inventory encoding');
}
if (require('node:crypto').createHash('sha256').update(decodedInventory).digest('hex') !== inventory.sha256) {
  throw new Error('Dependency inventory checksum mismatch');
}
const deps = JSON.parse(decodedInventory.toString('utf8'));
if (!Array.isArray(deps)) throw new Error('Dependency inventory must decode to an array');
const cache = '/opt/npm-cache/_cacache';
const metadata = new Map();
const npa = require(modules + 'npm-package-arg');
let next = 0;
let complete = 0;

function responseHeaders(raw) {
  const block = raw.trim().split(/\r?\n\r?\n/).filter(b => /^HTTP\//.test(b)).at(-1);
  if (!block) throw new Error('Missing HTTP response headers');
  const lines = block.split(/\r?\n/);
  const status = Number(lines.shift().split(' ')[1]);
  const headers = {};
  for (const line of lines) {
    const colon = line.indexOf(':');
    if (colon > 0) headers[line.slice(0, colon).toLowerCase()] = line.slice(colon + 1).trim();
  }
  return { status, headers };
}
async function parallelArchive(url, dep) {
  const result = await run('curl', ['--silent','--show-error','--fail','--location','--head','--retry','4',
    '--connect-timeout','20','--max-time','120',url]).catch(err => {
    if (err.stdout) err.statusCode = responseHeaders(err.stdout).status;
    throw err;
  });
  const head = responseHeaders(result.stdout);
  const size = Number(head.headers['content-length']);
  if (head.status !== 200 || !Number.isSafeInteger(size) || size <= 0) throw new Error(`Invalid archive headers: ${url}`);
  if (head.headers['accept-ranges'] !== 'bytes') throw new Error(`Archive does not advertise byte ranges: ${url}`);
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'npm-ranges-'));
  try {
    const parts = await Promise.all(Array.from({length:4}, async (_, part) => {
      const start = Math.floor(size * part / 4);
      const end = Math.floor(size * (part + 1) / 4) - 1;
      const filename = path.join(directory, String(part));
      fs.writeFileSync(filename, '');
      for (let attempt = 0; ; attempt++) {
        const offset = fs.statSync(filename).size;
        if (offset === end - start + 1) break;
        if (offset > end - start + 1) throw new Error(`Range overflow: ${url}`);
        const headerFile = path.join(directory, `${part}.headers`);
        const args = ['--silent','--show-error','--fail','--location','--range',`${start+offset}-${end}`,
          '--connect-timeout','20','--max-time','300','--speed-limit','1024','--speed-time','30',
          '--dump-header',headerFile,url];
        let error;
        try {
          await new Promise((resolve,reject) => {
            const descriptor = fs.openSync(filename, 'a');
            const child = require('node:child_process').spawn('curl', args, {stdio:['ignore',descriptor,'pipe']});
            fs.closeSync(descriptor);
            let stderr = '';
            child.stderr.on('data', b => { stderr += b; });
            child.on('error', reject);
            child.on('close', code => code === 0 ? resolve() : reject(new Error(`curl exit ${code}: ${stderr.trim()}`)));
          });
        } catch (err) { error = err; }
        if (fs.existsSync(headerFile) && fs.readFileSync(headerFile,'utf8').includes('HTTP/')) {
          const response = responseHeaders(fs.readFileSync(headerFile,'utf8'));
          if (response.status >= 400) throw Object.assign(new Error(`HTTP ${response.status}: ${url}`), {statusCode:response.status});
          if (response.status === 206) {
            if (response.headers['content-range'] !== `bytes ${start+offset}-${end}/${size}`) throw new Error(`Unexpected range response: ${url}`);
            if (head.headers.etag && response.headers.etag !== head.headers.etag) throw new Error(`Archive changed during range download: ${url}`);
          } else if (fs.statSync(filename).size > offset) throw new Error(`Server ignored byte range: ${url}`);
        }
        if (!error) continue;
        if (attempt === 29) throw error;
        console.error(`Resuming range ${part+1}/4 ${url}: ${error.message}`);
      }
      return fs.readFileSync(filename);
    }));
    const data = Buffer.concat(parts);
    if (data.length !== size || !ssri.checkData(data, dep.integrity, {error:true})) throw new Error(`Archive integrity mismatch: ${url}`);
    const {Readable} = require('node:stream');
    const entry = new CacheEntry({request:new Request(url),
      response:new Response(Readable.from([data]),{url,status:200,headers:head.headers}),
      options:configure({cachePath:cache,integrity:dep.integrity})});
    await (await entry.store('miss')).buffer();
  } finally { fs.rmSync(directory,{recursive:true,force:true}); }
}

async function cacheArchive(url, dep, headers = {}) {
  if (dep?.downloadSize >= 262144) return parallelArchive(url, dep);
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'npm-download-'));
  const filename = path.join(directory, 'archive');
  try {
    const headerFile = path.join(directory, 'headers');
    let original;
    let expected;
    for (let attempt = 0; ; attempt++) {
      if (!dep) original = undefined;
      let failure;
      try {
        await run('curl', [...Object.entries(dep ? headers : { ...headers, 'accept-encoding': 'gzip' }).flatMap(([name, value]) => ['--header', `${name}: ${value}`]),
          '--silent', '--show-error', '--fail', '--location', ...(dep ? ['--continue-at', '-'] : []),
          '--connect-timeout', '20', '--max-time', dep ? '300' : '1800', '--speed-limit', '1024', '--speed-time', dep ? '30' : '120',
          '--dump-header', headerFile, '--output', filename, url]);
      } catch (err) { failure = err; }
      const blocks = fs.existsSync(headerFile) ? fs.readFileSync(headerFile, 'utf8').trim().split(/\r?\n\r?\n/) : [];
      const block = blocks.filter(b => /^HTTP\//.test(b)).at(-1);
      if (block) {
        const lines = block.split(/\r?\n/);
        const status = Number(lines.shift().split(' ')[1]);
        const actual = {};
        for (const line of lines) {
          const colon = line.indexOf(':');
          if (colon > 0) actual[line.slice(0, colon).toLowerCase()] = line.slice(colon + 1).trim();
        }
        if (status >= 400) throw Object.assign(new Error(`HTTP ${status}: ${url}`), { statusCode: status });
        if ([200, 206].includes(status)) {
          if (original?.etag && actual.etag !== original.etag) throw new Error(`Representation changed during download: ${url}`);
          if (!original) original = actual;
          expected = status === 206 ? Number(actual['content-range']?.split('/')[1]) : Number(actual['content-length']);
        }
      }
      if (!failure) break;
      if (attempt === 29) throw failure;
      console.error(`Resuming ${url}: ${failure.stderr || failure.message}`);
    }
    if (!original || (dep && (!Number.isSafeInteger(expected) || expected <= 0))) throw new Error(`Missing response size: ${url}`);
    const wire = fs.readFileSync(filename);
    if (Number.isSafeInteger(expected) && expected > 0 && wire.length !== expected) throw new Error(`Archive size mismatch: ${url}: ${wire.length} != ${expected}`);
    const data = original['content-encoding'] === 'gzip' ? zlib.gunzipSync(wire) : wire;
    if (dep && !ssri.checkData(data, dep.integrity, { error: true })) throw new Error(`Archive integrity mismatch: ${url}`);
    // Use npm's own cache writer and the real server's representation headers.
    // npm stores decoded response bodies. The wire length applies only before
    // decompression and is omitted from the decoded representation.
    const responseHeaders = { ...original };
    if (original['content-encoding'] === 'gzip') delete responseHeaders['content-length'];
    const { Readable } = require('node:stream');
    const response = new Response(Readable.from([data]), { url, status: 200, headers: responseHeaders });
    const entry = new CacheEntry({ request: new Request(url, { headers }), response,
      options: configure({ cachePath: cache, integrity: dep?.integrity }) });
    const stored = await entry.store('miss');
    if (stored.headers.get('x-local-cache-status') === 'skip') throw new Error(`Archive is not cacheable: ${url}`);
    await stored.buffer();
    return dep ? undefined : JSON.parse(data.toString('utf8'));
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
}
async function cacheMetadata(dep) {
  const escaped = npa(dep.name).escapedName;
  const url = `https://registry.npmmirror.com/${escaped}/${dep.version}`;
  let manifest;
  try {
    manifest = await cacheArchive(url, null, { accept: 'application/json' });
  } catch (err) {
    if (![403, 404, 410].includes(err.statusCode)) throw err;
    console.log(`${dep.name}@${dep.version}: mirror metadata returned ${err.statusCode}; using official registry`);
    manifest = await cacheArchive(url.replace('registry.npmmirror.com', 'registry.npmjs.org'), null, { accept: 'application/json' });
  }
  if (manifest.name !== dep.name || manifest.version !== dep.version) throw new Error(`Version metadata mismatch: ${dep.name}@${dep.version}`);
  if (manifest.dist?.integrity && !ssri.parse(dep.integrity).match(manifest.dist.integrity)) throw new Error(`Version metadata integrity mismatch: ${dep.name}@${dep.version}`);
  dep.downloadSize = manifest.dist?.size;
  if (!metadata.has(dep.name)) metadata.set(dep.name, {});
  metadata.get(dep.name)[dep.version] = manifest;
}
async function writeLocalIndex() {
  // This is an explicitly local index of authentic, pinned version records,
  // not a cached claim about the upstream registry's complete version history.
  // npm's offline mode resolves this reserved hostname only from its cache.
  const { Readable } = require('node:stream');
  for (const [name, versions] of metadata) {
    const data = Buffer.from(JSON.stringify({ name, versions }));
    const url = `https://offline.invalid/${npa(name).escapedName}`;
    for (const accept of ['application/vnd.npm.install-v1+json; q=1.0, application/json; q=0.8, */*', 'application/json']) {
      const response = new Response(Readable.from([data]), {url, status:200, headers: {
        'content-type': 'application/json', 'cache-control': 'public, max-age=31536000', vary: 'Accept',
      }});
      const entry = new CacheEntry({request: new Request(url, {headers:{accept}}), response,
        options: configure({cachePath:cache})});
      await (await entry.store('miss')).buffer();
    }
  }
}
async function worker() {
  while (next < deps.length) {
    const dep = deps[next++];
    await cacheMetadata(dep);
    const url = dep.resolved.replace(/^https:\/\/registry\.npmjs\.org\//, 'https://registry.npmmirror.com/');
    try {
      await cacheArchive(url, dep);
    } catch (err) {
      if (![403, 404, 410].includes(err.statusCode)) throw err;
      console.log(`${dep.name}@${dep.version}: mirror returned ${err.statusCode}; using official archive`);
      await cacheArchive(dep.resolved.replace(/^https:\/\/registry\.npmmirror\.com\//, 'https://registry.npmjs.org/'), dep);
    }
    if (++complete % 100 === 0) console.log(`Cached ${complete}/${deps.length} pinned packages`);
  }
}
Promise.all(Array.from({ length: 12 }, worker)).then(async () => {
  await writeLocalIndex();
  console.log(`Cached all ${complete} pinned packages`);
}).catch(err => {
  console.error(err);
  process.exitCode = 1;
});
