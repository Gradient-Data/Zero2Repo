# feature: F18
"""Actual browser transport serving only the prepared browser distribution."""

import json
from _helpers import run_observation


def browser_probe(body):
    result = run_observation('node', r'''
const server = createServer(async (request, response) => {
  try {
    if (request.url === '/') {
      response.setHeader('Content-Type', 'text/html');
      response.end('<!doctype html><title>Browser bundle host</title>');
      return;
    }
    const pathname = decodeURIComponent(new URL(request.url, 'http://localhost').pathname);
    const root = resolve('browser/dist'), file = resolve(root, '.' + pathname);
    const local = relative(root, file);
    if (local === '..' || local.startsWith('../') || isAbsolute(local)) throw new Error('invalid resource');
    const data = await readFile(file);
    response.setHeader('Content-Type', pathname.endsWith('.wasm') ? 'application/wasm' :
      pathname.endsWith('.json') ? 'application/json' : /\.[cm]?js$/.test(pathname) ? 'text/javascript' : 'application/octet-stream');
    response.end(data);
  } catch (error) { response.writeHead(404); response.end(String(error)); }
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
let browser, socket;
const profile = await mkdtemp(join(tmpdir(), 'F18-browser-'));
const diagnostics = [], pending = new Map();
let sequence = 0, exited = false, browserOutput = '';
function command(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++sequence;
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error('Browser command timed out: ' + method));
    }, 30000);
    pending.set(id, {resolve, reject, timer});
    socket.send(JSON.stringify({id, method, params}));
  });
}
async function evaluate(expression) {
  const result = await command('Runtime.evaluate', {expression, awaitPromise: true, returnByValue: true});
  if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails));
  return result.result.value;
}
try {
  browser = spawn('/usr/local/bin/chromium', ['--headless=new', '--no-sandbox',
    '--disable-dev-shm-usage', '--remote-debugging-port=0', '--no-first-run',
    '--no-default-browser-check', '--user-data-dir=' + profile, 'about:blank'],
    {stdio: ['ignore', 'pipe', 'pipe']});
  browser.once('close', () => {exited = true;});
  browser.once('error', error => {browserOutput += String(error); exited = true;});
  for (const stream of [browser.stdout, browser.stderr])
    stream.on('data', data => {browserOutput = (browserOutput + data).slice(-100000);});
  const deadline = Date.now() + 30000;
  let port;
  while (!port) {
    if (exited || Date.now() > deadline) throw new Error('Browser startup failed: ' + browserOutput);
    try { port = Number((await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split('\n')[0]); }
    catch (error) { if (error.code !== 'ENOENT') throw error; }
    if (!port) await new Promise(resolve => setTimeout(resolve, 20));
  }
  const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const target = targets.find(target => target.type === 'page');
  if (!target) throw new Error('Browser did not provide a page');
  socket = new WebSocket(target.webSocketDebuggerUrl);
  socket.addEventListener('message', event => {
    const message = JSON.parse(event.data);
    if (message.id) {
      const request = pending.get(message.id);
      if (!request) return;
      pending.delete(message.id); clearTimeout(request.timer);
      if (message.error) request.reject(new Error(JSON.stringify(message.error)));
      else request.resolve(message.result);
    } else if (['Runtime.exceptionThrown', 'Runtime.consoleAPICalled', 'Network.loadingFailed'].includes(message.method)
      || (message.method === 'Network.responseReceived' && message.params.response.status >= 400)) {
      diagnostics.push([message.method, message.params]);
    }
  });
  socket.addEventListener('close', () => {
    for (const request of pending.values()) {
      clearTimeout(request.timer); request.reject(new Error('Browser connection closed'));
    }
    pending.clear();
  });
  await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('Browser connection timed out')), 30000);
    socket.addEventListener('open', () => {clearTimeout(timer); resolve();}, {once: true});
    socket.addEventListener('error', () => {clearTimeout(timer); reject(new Error('Browser connection failed'));}, {once: true});
  });
  await command('Runtime.enable'); await command('Network.enable');
  const url = `http://127.0.0.1:${server.address().port}/`;
  await command('Page.navigate', {url});
  // Navigation replaces the execution context; wait for the new document.
  while (true) {
    try {
      if (await evaluate(`location.href === ${JSON.stringify(url)} && document.readyState === 'complete'`)) break;
    } catch (error) {
      if (!error.message.includes('context') && !error.message.includes('Inspected target navigated')) throw error;
    }
    if (Date.now() > deadline) throw new Error('Browser page navigation timed out');
    await new Promise(resolve => setTimeout(resolve, 20));
  }
  await evaluate(`new Promise((resolve, reject) => {
    const script = document.createElement('script'); script.src = '/velora.browser.js';
    script.onload = () => resolve(true); script.onerror = () => reject(new Error('Browser script failed to load'));
    document.head.appendChild(script);
  })`);
  const expression = `(async () => {
    const velora = window.velora.velora;
    async function browserGenerate(settings) {
      const build = await velora(settings);
      try {
        const result = await build.generate({format: 'es'});
        const entries = result.output.filter(item => item.type === 'chunk' && item.isEntry);
        if (entries.length !== 1) throw new Error('Expected one generated entry');
        const url = URL.createObjectURL(new Blob([entries[0].code], {type: 'text/javascript'}));
        try { return await import(url); }
        finally { URL.revokeObjectURL(url); }
      } finally { await build.close(); }
    }
    return await new Function('velora', 'browserGenerate', 'return (async () => {' + ${JSON.stringify(''' + json.dumps(body) + r''')} + '\\n})()')(velora, browserGenerate);
  })()`;
  const value = await evaluate(expression);
  return success({value, diagnostics});
} catch (error) {
  throw new Error(String(error.stack || error) + '\nBrowser diagnostics: ' + JSON.stringify(diagnostics) + '\n' + browserOutput);
} finally {
  if (socket && socket.readyState === WebSocket.OPEN) {
    try { await command('Browser.close'); } catch (error) { if (!exited) diagnostics.push(['close', String(error)]); }
    socket.close();
  }
  if (browser && !exited) {
    browser.kill('SIGTERM');
    await Promise.race([new Promise(resolve => browser.once('close', resolve)),
      new Promise(resolve => setTimeout(resolve, 1500))]);
    if (!exited) browser.kill('SIGKILL');
  }
  await new Promise(resolve => server.close(resolve));
  await rm(profile, {recursive: true, force: true, maxRetries: 5, retryDelay: 50});
}
''', imports=r'''
import {createServer} from 'node:http';
import {readFile, mkdtemp, rm} from 'node:fs/promises';
import {resolve, relative, isAbsolute, join} from 'node:path';
import {tmpdir} from 'node:os';
import {spawn} from 'node:child_process';
''', timeout=50)
    assert result.status == 'success'
    return result.value['properties']['value']


def browser_value(node):
    """Decode the plain JSON subset returned by browser probes; reject other tags."""
    if node['type'] in ('string', 'number', 'boolean'):
        return node['value']
    if node['type'] == 'null':
        return None
    if node['type'] == 'array':
        return [browser_value(item) for item in node['items']]
    if node['type'] == 'object':
        return {key: browser_value(value) for key, value in node['properties'].items()}
    raise AssertionError(f'Unexpected browser observation: {node}')
