const fs = require('fs')
const { createHash } = require('crypto')
const { execFile } = require('child_process')
const { promisify } = require('util')
const run = promisify(execFile)
const cacache = require('/opt/node26/lib/node_modules/npm/node_modules/cacache')
const entries = require('/env-assets/packages.json')
const cache = '/opt/npm-cache/_cacache'
let next = 0
async function worker () {
  while (next < entries.length) {
    const i = next++
    const { resolved, integrity, sha256 } = entries[i]
    const file = `/tmp/npm-package-${i}.tgz`
    const mirror = resolved.replace('https://registry.npmjs.org/', 'https://registry.npmmirror.com/')
    const download = url => run('curl', ['-sSL', '--retry', '5', '--retry-delay', '2', '--speed-limit', '1024', '--speed-time', '60', '-o', file, '-w', '%{http_code}', url])
    let result = await download(mirror)
    if (['403', '404', '410'].includes(result.stdout)) result = await download(resolved)
    if (result.stdout !== '200') throw new Error(`Download failed: ${resolved}: ${result.stdout} ${result.stderr}`)
    const bytes = fs.readFileSync(file)
    if (sha256 !== undefined && createHash('sha256').update(bytes).digest('hex') !== sha256) {
      throw new Error(`SHA-256 mismatch: ${resolved}`)
    }
    await cacache.put(cache, `package-${i}`, bytes, { integrity })
    fs.unlinkSync(file)
  }
}
Promise.all(Array.from({ length: 8 }, worker)).catch(error => { console.error(error); process.exitCode = 1 })
