# feature: F11
"""Acceptance tests for shared and deferred ESM output graphs."""

from F11_helpers import f11_project


def test_f11_t01_shared_chunks_and_single_module_state():
    f11_project({
        "src/left.js": 'export {next, state} from "./shared.js";',
        "src/right.js": 'import {next,state} from "./shared.js"; export {next,state};',
        "src/shared.js": '''
globalThis.sharedLoads=(globalThis.sharedLoads||0)+1;
export const state={value:10};
export function next(step) { return state.value+=step; }
''',
    }, r'''
const result=await f11Build({entryPoints:['src/left.js','src/right.js']});
const graph=f11Graph(result);
const left=path.join(project,'out/left.mjs'), right=path.join(project,'out/right.mjs');
const leftTargets=f11StaticClosure(graph,left), rightTargets=f11StaticClosure(graph,right);
assert.ok(leftTargets.size>0 && rightTargets.size>0,'Entries must reference shared output');
assert.ok([...leftTargets].some(target=>rightTargets.has(target) && target!==left && target!==right),
  'Both entries must reference a separate common chunk');
f11Deliver(result);
fs.rmSync(path.join(project,'src'),{recursive:true});
const a=await f11Import('out/left.mjs'), b=await f11Import('out/right.mjs');
assert.equal(globalThis.sharedLoads,1);
assert.equal(a.state,b.state);
assert.equal(a.next(3),13);
assert.equal(b.next(7),20);
assert.equal(a.state.value,20);
assert.equal(b.state.value,20);
''')


def test_f11_t02_dynamic_imports_defer_with_and_without_splitting():
    f11_project({
        "src/main.js": '''
globalThis.events.push('entry');
export function load() { return import('./lazy.js'); }
''',
        "src/lazy.js": '''
globalThis.events.push('lazy');
let count=30;
export function next() { return ++count; }
export const value=6*9;
''',
    }, r'''
const builds=[];
for (const splitting of [true,false]) {
  const outdir=splitting?'split':'whole';
  const result=await f11Build({entryPoints:['src/main.js'],splitting,outdir});
  const graph=f11Graph(result);
  const main=path.join(project,outdir,'main.mjs');
  if (splitting) {
    assert.ok(graph.edges.get(main).some(e=>e.kind==='dynamic' && e.target!==main),
      'A literal dynamic import must reach separate output');
  }
  f11Deliver(result);
  builds.push(outdir);
}
fs.rmSync(path.join(project,'src'),{recursive:true});
for (const outdir of builds) {
  globalThis.events=[];
  const entry=await f11Import(outdir+'/main.mjs');
  assert.deepEqual(globalThis.events,['entry']);
  const pending=entry.load();
  assert.deepEqual(globalThis.events,['entry'],'Dynamic evaluation must be deferred');
  const lazy=await pending;
  assert.deepEqual(globalThis.events,['entry','lazy']);
  assert.equal(lazy.value,54);
  assert.equal(lazy.next(),31);
  const again=await entry.load();
  assert.equal(again.next(),32);
  assert.deepEqual(globalThis.events,['entry','lazy']);
}
''')


def test_f11_t03_chunk_naming_content_identity_and_cross_directory_urls():
    f11_project({
        "src/left/main.js": 'export {read} from "../shared.js"; export function load() {return import("../payload.js");}',
        "src/right/main.js": 'export {read} from "../shared.js";',
        "src/shared.js": 'let n=4; export function read() {return ++n;}',
        "src/payload.js": 'export const value=73;',
    }, r'''
const outdir='published';
const prefix=pathToFileURL(path.join(project,outdir)).href+'/';
const options={entryPoints:['src/left/main.js','src/right/main.js'],outbase:'src',
  outdir,chunkNames:'pieces/[name]-[hash]',publicPath:prefix};
async function snapshot() {
  const result=await f11Build(options), graph=f11Graph(result);
  const main=path.join(project,outdir,'left/main.mjs');
  assert.ok(graph.files.has(path.join(project,outdir,'right/main.mjs')));
  for (const edges of graph.edges.values()) for (const edge of edges) {
    assert.ok(edge.value.startsWith(prefix),'Missing public URL prefix');
    assert.ok(edge.target.startsWith(path.join(project,outdir,'pieces')+path.sep));
  }
  const lazy=graph.edges.get(main).filter(e=>e.kind==='dynamic');
  assert.equal(lazy.length,1);
  const basename=path.basename(lazy[0].target,'.mjs');
  assert.ok(basename.startsWith('payload-') && basename.length>'payload-'.length,
    'Chunk basename and content identity must both be present');
  return {result,chunk:lazy[0].target};
}
// Without a public prefix, references between entries and chunks in different
// directories must still resolve (checked by f11Graph and executed below).
const relativeBuild=await f11Build({...options,outdir:'relative',publicPath:undefined});
const relativeGraph=f11Graph(relativeBuild);
for (const edges of relativeGraph.edges.values()) for (const edge of edges) {
  assert.ok(edge.target.startsWith(path.join(project,'relative','pieces')+path.sep));
}
const before=await snapshot(), repeated=await snapshot();
assert.equal(repeated.chunk,before.chunk);
f06Put('src/payload.js','export const value=91;');
const changed=await snapshot();
assert.notEqual(changed.chunk,before.chunk,'Content identity must respond to changed bytes');
assert.equal((await snapshot()).chunk,changed.chunk);
f06Put('src/payload.js','export const value=73;');
assert.equal((await snapshot()).chunk,before.chunk);
fs.rmSync(path.join(project,'src'),{recursive:true});
// Run every version with no original sources available.
for (const [build,wanted,root] of [[before,73,outdir],[changed,91,outdir],[{result:relativeBuild},73,'relative']]) {
  f11Deliver(build.result);
  // Reload the entry in a fresh process so Node's URL cache cannot hide stale references.
  const {spawnSync}=require('node:child_process');
  const probe=spawnSync(process.execPath,['--input-type=module','-e',
    `import {read,load} from ${JSON.stringify(pathToFileURL(path.join(project,root,'left/main.mjs')).href)};
     import {read as other} from ${JSON.stringify(pathToFileURL(path.join(project,root,'right/main.mjs')).href)};
     console.log(JSON.stringify([read(),other(),(await load()).value]));`],{encoding:'utf8',timeout:20000});
  assert.equal(probe.status,0,probe.stderr);
  assert.deepEqual(JSON.parse(probe.stdout),[5,6,wanted]);
}
''')


def test_f11_t04_invalid_splitting_and_identical_code_path_collisions():
    f11_project({
        "src/main.js": 'export function first(){return import("./a.js")} export function second(){return import("./b.js")}',
        "src/a.js": 'let n=0; export function next(){return ++n}',
        "src/b.js": 'let n=0; export function next(){return ++n}',
        "src/solo.js": 'export function only(){return import("./a.js")}',
    }, r'''
const options={entryPoints:['src/main.js'],minify:true};
const valid=await f11Build(options);
const graph=f11Graph(valid), main=path.join(project,'out/main.mjs');
const targets=graph.edges.get(main).filter(e=>e.kind==='dynamic').map(e=>e.target);
assert.equal(new Set(targets).size,2,'Distinct dynamic modules must remain separate');
// The original generates byte-identical chunks here (verified during authoring).
// Other valid emitters can choose different bytes: the refusal still applies.
f11Deliver(valid);
const entry=await f11Import('out/main.mjs');
const first=await entry.first(), second=await entry.second();
assert.equal(first.next(),1);
assert.equal(first.next(),2);
assert.equal(second.next(),1,'Distinct modules must have independent state');
// Positive control: a fixed chunk name is valid while only one chunk occupies it,
// so the refusal below is caused by the two distinct chunks sharing one path.
const single=await f11Build({entryPoints:['src/solo.js'],minify:true,chunkNames:'one-path',outdir:'single'});
const singleGraph=f11Graph(single), solo=path.join(project,'single/solo.mjs');
assert.deepEqual(singleGraph.edges.get(solo).filter(e=>e.kind==='dynamic').map(e=>e.target),
  [path.join(project,'single/one-path.mjs')]);
f11Deliver(single);
assert.equal((await (await f11Import('single/solo.mjs')).only()).next(),1);
for (const incompatible of [
  {outdir:undefined}, {outdir:undefined,outfile:'single.mjs'},
  {format:'cjs'}, {format:'iife'}, {chunkNames:'one-path'},
]) {
  await rejected(()=>f11Build({...options,...incompatible}));
}
''')
