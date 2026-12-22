# feature: F11
from F10_helpers import splitting_probe


def test_F11_T01():
    assert splitting_probe(r'''
const g = graph({
  'a.mjs': "import {n} from './shared.mjs'; export const value = n + 2; export const later = () => import('./lazy.mjs');",
  'b.mjs': "import {n} from './shared.mjs'; export const value = n + 5;",
  'shared.mjs': 'export const n = 31;',
  'lazy.mjs': 'export const answer = 73;'
});
for (const callbacks of [false, true]) {
  const reserved = 'parts/shared.js';
  const plugin = {name: 'reserve', buildStart() {this.emitFile({type:'asset', fileName:reserved, source:'reserved data'});}};
  const entryPattern = 'entries/[name].js';
  const chunkPattern = 'parts/shared.js';
  const record = await splitBuild(g, {alpha:g.id('a.mjs'), beta:g.id('b.mjs')}, {
    entryFileNames: callbacks ? info => {assert.ok(info.isEntry); return 'entries/' + info.name + '.js';} : entryPattern,
    chunkFileNames: callbacks ? info => {assert.equal(info.isEntry, false); return 'parts/' + info.name + '.js';} : chunkPattern
  }, {plugins:[plugin]}, true);
  const a = splitEntry(record, g.id('a.mjs')), b = splitEntry(record, g.id('b.mjs'));
  assert.equal(a.fileName, 'entries/alpha.js'); assert.equal(b.fileName, 'entries/beta.js');
  assert.equal(new Set(record.chunks.map(c=>c.fileName)).size, record.chunks.length);
  for (const c of record.chunks.filter(c=>!c.isEntry)) {
    assert.equal(dirname(c.fileName), 'parts'); assert.notEqual(c.fileName, reserved);
  }
  const names = new Set(record.chunks.map(c=>c.fileName));
  for (const c of record.chunks) {
    const tree = syntax(c.code);
    const refs = [...specifiers(c), ...nodes(tree, 'ImportExpression').map(n=>n.source.value)];
    for (const ref of refs) assert.ok(names.has(relative('/out', resolve('/out', dirname(c.fileName), ref))));
    for (const ref of [...c.imports, ...c.dynamicImports]) assert.ok(names.has(ref));
  }
  const load = await splitRuntime(record);
  assert.equal((await load(a)).value, 33); assert.equal((await load(b)).value, 36);
  assert.equal((await (await load(a)).later()).answer, 73);
}
''').value == {'type': 'boolean', 'value': True}


def test_F11_T02():
    assert splitting_probe(r'''
const g = graph({'main.mjs':"export const own = 11; export const later = () => import('./lazy.mjs');", 'lazy.mjs':'export const value = 19;'});
async function identities(own, dependency, contribution, assetContent = 'asset first') {
  let reference; const assets = [];
  writeFileSync(g.id('main.mjs'), `export const own = ${own}; export const later = () => import('./lazy.mjs');`);
  writeFileSync(g.id('lazy.mjs'), `export const value = ${dependency};`);
  const r = await splitBuild(g, g.id('main.mjs'), {entryFileNames:'[name]-[hash].js', chunkFileNames:'[name]-[hash].js', assetFileNames:'assets/[name]-[hash][extname]'}, {
    plugins:[{name:'identity',
      buildStart(){reference=this.emitFile({type:'asset',name:'payload.txt',source:assetContent});},
      transform(code,id){if(id===g.id('main.mjs'))return code+`\nexport const assetUrl=import.meta.VELORA_FILE_URL_${reference};`;},
      renderChunk(code,chunk){if(chunk.facadeModuleId===g.id('lazy.mjs'))return `export const value = ${dependency};`;},
      generateBundle(options, files){assets.push(...Object.values(files).filter(f=>f.type==='asset'));},
      augmentChunkHash(chunk) {return chunk.isEntry ? contribution : '';}}]
  });
  const entry = splitEntry(r, g.id('main.mjs'));
  const lazy = r.chunks.find(c=>c.facadeModuleId === g.id('lazy.mjs'));
  assert.ok(lazy);
  const load = await splitRuntime(r); const ns = await load(entry);
  assert.equal(ns.own, own); assert.equal((await ns.later()).value, dependency);
  assert.equal(assets.length,1); assert.equal(assets[0].source,assetContent);
  // Resolve the actual emitted URL to the exact content-named asset identity.
  assert.ok(decodeURIComponent(new URL(ns.assetUrl).pathname).endsWith('/'+assets[0].fileName));
  return {entry:entry.fileName, lazy:lazy.fileName, lazyCode:lazy.code, asset:assets[0].fileName};
}
const base = await identities(11,19,'first');
assert.deepEqual(await identities(11,19,'first'), base);
const own = await identities(12,19,'first'); assert.notEqual(own.entry, base.entry);
assert.equal(own.lazyCode,base.lazyCode); assert.equal(own.lazy,base.lazy);
assert.equal(own.asset,base.asset);
const dep = await identities(11,23,'first'); assert.notEqual(dep.lazy, base.lazy); assert.notEqual(dep.entry, base.entry);
const plugin = await identities(11,19,'second'); assert.notEqual(plugin.entry, base.entry);
assert.equal(plugin.lazyCode,base.lazyCode); assert.equal(plugin.lazy,base.lazy);
assert.equal(plugin.asset,base.asset);
const asset = await identities(11,19,'first','asset revised');
assert.notEqual(asset.asset,base.asset); assert.notEqual(asset.entry,base.entry);
assert.equal(asset.lazyCode,base.lazyCode); assert.equal(asset.lazy,base.lazy);
''').value == {'type': 'boolean', 'value': True}


def test_F11_T03():
    assert splitting_probe(r'''
const g = graph({
 'src/main.mjs':"import './dead.mjs'; import {used} from './lib/value.mjs'; import {external} from '../outside.mjs'; export const result = used + external;",
 'src/lib/value.mjs':'export const used = 17; export const unused = 900;',
 'src/dead.mjs':'export const dead = 999;',
 'outside.mjs':'export const external = 29;'
});
for (const strip of [false,true]) {
 const r = await splitBuild(g, g.id('src/main.mjs'), {preserveModules:true, ...(strip ? {preserveModulesRoot:g.id('src')} : {})}, {external:[g.id('outside.mjs')]});
 assert.equal(moduleOwners(r,g.id('src/dead.mjs')).length,0);
 const main = splitEntry(r,g.id('src/main.mjs'));
 const dep = r.chunks.find(c=>Object.hasOwn(c.modules,g.id('src/lib/value.mjs')));
 assert.ok(dep); assert.notEqual(main,dep);
 assert.deepEqual(Object.keys(main.modules),[g.id('src/main.mjs')]);
 assert.deepEqual(Object.keys(dep.modules),[g.id('src/lib/value.mjs')]);
 assert.equal(relative(dirname(main.fileName),dep.fileName),'lib/value.js');
 if(strip) assert.equal(main.fileName,'main.js');
 assert.deepEqual(dep.exports,['used']);
 assert.ok(dep.modules[g.id('src/lib/value.mjs')].removedExports.includes('unused'));
 assert.ok(!dep.modules[g.id('src/lib/value.mjs')].renderedExports.includes('unused'));
 assert.ok(specifiers(main).some(reference =>
   resolve('/out',dirname(main.fileName),reference) === resolve('/out','../outside.mjs')));
 const root = join(temporary,'preserved-'+runNumber++); mkdirSync(root);
 writeFileSync(join(root,'package.json'),JSON.stringify({type:'module'}));
 const out = join(root,'out'); mkdirSync(out); deliver(r.chunks,out);
 writeFileSync(join(root,'outside.mjs'),'export const external = 29;');
 assert.equal((await import(pathToFileURL(join(out,main.fileName)).href)).result,46);
}
// With an additional retained module above src, removing src changes the root.
const h = graph({'src/main.mjs':"export {x} from '../support/x.mjs';", 'support/x.mjs':'export const x = 5;'});
const normal = await splitBuild(h,h.id('src/main.mjs'),{preserveModules:true});
const main = splitEntry(normal,h.id('src/main.mjs'));
const support = moduleOwners(normal,h.id('support/x.mjs'));
assert.equal(support.length,1);
assert.equal(relative(dirname(main.fileName),support[0].fileName),'../support/x.js');
const load = await splitRuntime(normal);
assert.equal((await load(main)).x,5);
const stripped = await splitBuild(h,h.id('src/main.mjs'),{preserveModules:true,preserveModulesRoot:h.id('src')});
assert.equal(splitEntry(stripped,h.id('src/main.mjs')).fileName,'main.js');
''').value == {'type': 'boolean', 'value': True}


def test_F11_T04():
    assert splitting_probe(r'''
const g = graph({'main.mjs':'export const value = 41;'});
const good = await splitBuild(g,g.id('main.mjs'),{preserveModules:true});
assert.equal((await (await splitRuntime(good))(splitEntry(good,g.id('main.mjs')))).value,41);
for (const choice of ['inline','signature','file']) {
 let bundle;
 const error = await requestFailure(async()=>{
   bundle = await velora({input:g.id('main.mjs'), ...(choice==='signature'?{preserveEntrySignatures:false}:{})});
   return await bundle.generate({format:'es',preserveModules:true,
     ...(choice==='inline'?{inlineDynamicImports:true}:{}),
     ...(choice==='file'?{file:join(temporary,'single.js')}:{})});
 },'INVALID_OPTION');
 if (bundle) await bundle.close();
}
''').value == {'type': 'boolean', 'value': True}


def test_F11_T05():
    assert splitting_probe(r'''
for (const hasExports of [true,false]) {
 const g = graph({
  'entry.mjs': 'globalThis.F11effect = 37;' + (hasExports ? 'export const visible = 47;' : ''),
  'consumer.mjs':"import './entry.mjs'; globalThis.F11consumer = 53; export const consumer = 53;"
 });
 for (const mode of ['strict','allow-extension','exports-only',false,undefined]) {
  const settings = mode===undefined ? {} : {preserveEntrySignatures:mode};
  const r = await splitBuild(g,{entry:g.id('entry.mjs'),consumer:g.id('consumer.mjs')},{},settings);
  const entry = splitEntry(r,g.id('entry.mjs')); const load = await splitRuntime(r);
  delete globalThis.F11effect;
  const ns = await load(entry); assert.equal(globalThis.F11effect,37);
  const keys = Object.keys(ns).sort(); assert.deepEqual([...entry.exports].sort(),keys);
  if (mode === false) assert.ok(!keys.includes('visible'));
  else if (hasExports) {
   assert.equal(ns.visible,47);
   if (mode !== 'allow-extension') assert.deepEqual(keys,['visible']);
  } else if (mode === 'strict') assert.deepEqual(keys,[]);
  const other = await load(splitEntry(r,g.id('consumer.mjs')));
  assert.equal(globalThis.F11consumer,53);
  if (mode !== false) assert.equal(other.consumer,53);
  delete globalThis.F11consumer;
 }
}
// A shared binding forces extension/facade decisions, without pinning extra names.
const shared = graph({'entry.mjs':'export const visible = 61; export const shared = 67;',
 'consumer.mjs':"import {shared} from './entry.mjs'; globalThis.F11consumer = shared + 1; export const value = shared + 1;"});
for (const mode of ['strict','allow-extension',false]) {
 const r = await splitBuild(shared,{entry:shared.id('entry.mjs'),consumer:shared.id('consumer.mjs')},{},{preserveEntrySignatures:mode});
 const load=await splitRuntime(r), e=splitEntry(r,shared.id('entry.mjs'));
 const ns=await load(e); const other=await load(splitEntry(r,shared.id('consumer.mjs')));
 assert.equal(globalThis.F11consumer,68); delete globalThis.F11consumer;
 if(mode!==false) assert.equal(other.value,68);
 if(mode==='strict') assert.deepEqual(Object.keys(ns).sort(),['shared','visible']);
 if(mode==='allow-extension') {assert.equal(ns.visible,61);assert.equal(ns.shared,67);}
 if(mode===false) assert.ok(!Object.hasOwn(ns,'visible'));
}
''').value == {'type': 'boolean', 'value': True}


def test_F11_T06():
    assert splitting_probe(r'''
for (const format of legacy) {
 for (const exports of [undefined,'auto','default','named']) {
  const rec=await render('export default 79;',outputOptions(format,exports===undefined?{}:{exports}));
  assert.deepEqual(rec.chunk.exports,['default']);
  const value=(await runFormat(rec,format)).value;
  if(exports==='named') assert.equal(value.default,79); else assert.equal(value,79);
 }
 for (const exports of [undefined,'auto','named']) {
  const rec=await render('export const n=83;',outputOptions(format,exports===undefined?{}:{exports}));
  assert.deepEqual(rec.chunk.exports,['n']); assert.equal((await runFormat(rec,format)).value.n,83);
 }
 const mixed=await render('export default 89; export const n=97;',outputOptions(format));
 assert.deepEqual([...mixed.chunk.exports].sort(),['default','n']);
 const value=(await runFormat(mixed,format)).value;
 assert.equal(value.default,89); assert.equal(value.n,97);
 assert.ok(mixed.warnings.some(w=>w.code==='MIXED_EXPORTS'));
 const named=await render('export default 89; export const n=97;',outputOptions(format,{exports:'named'}));
 assert.deepEqual([...named.chunk.exports].sort(),['default','n']);
 const namedValue=(await runFormat(named,format)).value;
 assert.equal(namedValue.default,89); assert.equal(namedValue.n,97);
 for (const exports of [undefined,'auto','none']) {
  const rec=await render('globalThis.F11empty=101;',outputOptions(format,exports===undefined?{}:{exports}));
  assert.deepEqual(rec.chunk.exports,[]);
  const sandbox={}; if(format==='cjs'){sandbox.exports={};sandbox.module={exports:sandbox.exports};}
  if(format==='amd') sandbox.define=(ids,factory)=>{if(typeof ids==='function') ids(); else factory();};
  vm.runInNewContext(rec.chunk.code,sandbox,{timeout:2000}); assert.equal(sandbox.F11empty,101);
 }
}
for(const [source,exports] of [['export const n=1;','default'],['export default 2; export const n=3;','default'],['globalThis.F11empty=1;','default'],['export default 4;','none'],['export const n=5;','none']]) {
 const g=graph({'main.mjs':source}); const bundle=await velora({input:g.id('main.mjs')});
 try {await outputFailure(bundle,{format:'cjs',exports},'INVALID_EXPORT_OPTION');} finally {await bundle.close();}
}
''').value == {'type': 'boolean', 'value': True}


def test_F11_T07():
    assert splitting_probe(r'''
const g=graph({'main.mjs':'export const value=107;'});
const parent=join(temporary,'destination'); mkdirSync(parent);
const outside=join(parent,'outside.js'); writeFileSync(outside,'unchanged sentinel');
for(const kind of ['chunk','asset']) {
 for(const bad of [outside,'../outside.js','nested/../../outside.js']) {
  const dir=join(parent,'out-'+runNumber++);
  let bundle; let hookThrew = false;
  const error=await requestFailure(async()=>{
   bundle=await velora({input:g.id('main.mjs'),plugins:kind==='asset'?[{name:'bad-name',buildStart(){try {this.emitFile({type:'asset',fileName:bad,source:'bad'});} catch(error){hookThrew=true;throw error;}}}]:[]});
   return await bundle.write({format:'es',dir,...(kind==='chunk'?{entryFileNames:bad}:{})});
  });
  const cause=bad.startsWith('nested/')?'FILE_NAME_OUTSIDE_OUTPUT_DIRECTORY':'VALIDATION_ERROR';
  if(hookThrew){assert.equal(error.code,'PLUGIN_ERROR');assert.equal(error.pluginCode,cause);
    assert.equal(error.plugin,'bad-name');assert.equal(error.hook,'buildStart');}
  else assert.equal(error.code,cause);
  assert.ok(error.message.includes(bad),'refusal identifies the requested name without fixing prose');
  if(bundle) await bundle.close();
  assert.equal(readFileSync(outside,'utf8'),'unchanged sentinel');
 }
}
const dir=join(parent,'valid');
const bundle=await velora({input:g.id('main.mjs'),plugins:[{name:'valid-name',buildStart(){this.emitFile({type:'asset',fileName:'data/info.txt',source:'asset content'});}}]});
try {
 const result=await bundle.write({format:'es',dir,entryFileNames:'nested/entry.js'}); assertDelivered(result,dir);
 assert.equal(readFileSync(join(dir,'data/info.txt'),'utf8'),'asset content');
 writeFileSync(join(dir,'package.json'),JSON.stringify({type:'module'}));
 assert.equal((await import(pathToFileURL(join(dir,'nested/entry.js')).href)).value,107);
} finally {await bundle.close();}
''').value == {'type': 'boolean', 'value': True}
