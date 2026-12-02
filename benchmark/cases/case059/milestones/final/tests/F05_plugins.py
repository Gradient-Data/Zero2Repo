# feature: F05
from F05_helpers import plugin_probe


def test_F05_T01():
    assert plugin_probe(r'''
const loaded = await pluginBuild([false, null, undefined, [Promise.resolve({name:'async-resolve',
  async resolveId(id) { await Promise.resolve(); if(id === 'entry') return '\0entry'; }}),
  [Promise.resolve({name:'async-source', async load(id) { await Promise.resolve();
    if(id === '\0entry') return 'export const value = 7'; },
    async transform(code) { await Promise.resolve(); return code.replace('7', '19'); }})]]]);
assert.equal(execute(loaded.chunk).value, 19);
''').value == {'type': 'boolean', 'value': True}


def test_F05_T02():
    assert plugin_probe(r'''
for (const hook of ['resolveId', 'load', 'transform']) {
  const order = [['post','Z'], [undefined,'N'], ['pre','A'], ['pre','B'], [undefined,'M'], ['post','Y']];
  if(hook === 'transform') {
    const plugins = order.map(([order, token]) => ({name:token, transform:{order,
      handler(code) { return code.replace(/"([A-Z]*)"/, (_, s) => JSON.stringify(s+token)); }}}));
    const built = await pluginBuild([virtual({entry:'export const value = ""'}), ...plugins]);
    assert.equal(execute(built.chunk).value, 'ABNMZY');
  } else {
    // Every possible winner proves all preceding groups and within-group order.
    const sorted = ['A','B','N','M','Z','Y'];
    for(let winner=0; winner<sorted.length; winner++) {
      const calls = [];
      const plugins = order.map(([order, token]) => ({name:token, [hook]:{order,
        handler(id) {
          calls.push(token);
          if(sorted.indexOf(token)<winner) return null;
          return hook === 'resolveId' ? 'chosen-'+token : 'export const value = '+JSON.stringify(token);
        }}}));
      plugins.push({name:'fallback', resolveId(id) {if(hook==='load')return id},
        load:{order:'post',handler(id) { return 'export const value = '+JSON.stringify(id); }}});
      const built = await pluginBuild(plugins);
      assert.equal(execute(built.chunk).value, hook === 'resolveId' ? 'chosen-'+sorted[winner] : sorted[winner]);
      // Repeated resolution requests may repeat a callback; the first accepting
      // decision still prevents any later plugin from being invoked.
      assert.deepEqual([...new Set(calls)], sorted.slice(0, winner + 1),
        'a decision stops later callbacks for that request');
    }
    const g=graph({'main.mjs':'export const value=41'});
    const {chunk}=await bundled(g, 'main.mjs', {plugins:[{name:'decline', [hook]() { return null; }}]});
    assert.equal(execute(chunk).value,41);
  }
}
''').value == {'type': 'boolean', 'value': True}


def test_F05_T03():
    assert plugin_probe(r'''
const cases = [[{},true],[{include:[]},true],[{include:/entry$/},true],
  [{include:/other$/},false],[{exclude:/entry$/},false],
  [{include:[/other$/, /entry$/],exclude:[/entry$/]},false]];
for(const hook of ['resolveId','load','transform']) for(const [idFilter, match] of cases) {
  let calls = 0;
  const filtered={name:'filtered', [hook]:{filter:{id:idFilter}, handler(codeOrId) {
    calls++;
    return hook==='resolveId' ? 'selected' : 'export const value=29';
  }}};
  const fallback=virtual({entry:'export const value=11',selected:'export const value=29'});
  const built=await pluginBuild([filtered,fallback]);
  assert.equal(execute(built.chunk).value,match?29:11,hook+String(idFilter));
  assert.equal(calls > 0, match, 'identity filters control callback invocation');
}
''').value == {'type': 'boolean', 'value': True}


def test_F05_T04():
    assert plugin_probe(r'''
const g=graph({'one.mjs':'export const value=3', 'deep/two.mjs':'export const value=3'});
const rel=relative(process.cwd(),g.root).split('\\').join('/');
for(const hook of ['load','transform']) for(const [pattern, first, second] of [
  [rel+'/*.mjs',true,false], [rel+'/**/*.mjs',true,true],
  ['**/deep/*.mjs',false,true], [rel+'/deep/*.mjs',false,true],
  ['unrelated/**/*.mjs',false,false]]) {
  let calls;
  const p={name:'glob', [hook]:{filter:{id:pattern},handler(){calls++;return 'export const value=17'}}};
  for(const [file,match] of [['one.mjs',first],['deep/two.mjs',second]]) {
    calls = 0;
    const {chunk}=await bundled(g,file,{plugins:[p]});
    assert.equal(execute(chunk).value,match?17:3,hook+pattern+file);
    assert.equal(calls > 0, match, 'path filters control callback invocation');
  }
}
''').value == {'type': 'boolean', 'value': True}


def test_F05_T05():
    assert plugin_probe(r'''
const cases=[['MARK',true], [/MARK/,true], [{include:['MARK']},true],
 [{include:[]},true], [{include:'absent'},false], [{exclude:'MARK'},false],
 [{include:/MARK/,exclude:/BLOCK/},false]];
for(const [content,match] of cases) for(const idMatch of [true,false]) {
  let calls = 0;
  const built=await pluginBuild([virtual({entry:'/* MARK BLOCK */ export const value=5'}),
    {name:'content',transform:{filter:{id:idMatch?/entry$/:/other$/,code:content},
      handler(code){calls++;return code.replace('=5','=23')}}}]);
  assert.equal(execute(built.chunk).value,match&&idMatch?23:5);
  assert.equal(calls > 0, match && idMatch, 'identity and content jointly restrict invocation');
}
''').value == {'type': 'boolean', 'value': True}


def test_F05_T06():
    assert plugin_probe(r'''
const g=graph({'main.mjs':'import {value} from "dep"; export const result=value+1'});
const absolute=g.id('external.mjs');
for(const [answer, shared, expected] of [[false,true,'dep'],
 [{id:'replacement',external:true},true,'replacement'],
 [{id:'./near.mjs',external:true},true,'./near.mjs'],
 [{id:absolute,external:'absolute'},true,absolute],
 [{id:absolute,external:'relative'},false,'./external.mjs']]) {
  const b=await velora({input:g.id('main.mjs'),makeAbsoluteExternalsRelative:shared,
    plugins:[{name:'externalizer',resolveId(id){if(id==='dep')return answer;}}]});
  try {
    const result=await b.generate({format:'cjs',exports:'named',file:g.id('out.mjs')});
    const chunk=entryChunk(result);
    const converted = answer?.external === 'relative';
    if (converted) {
      assert.equal(chunk.imports.length, 1);
      assert.equal(typeof chunk.imports[0], 'string');
      assert.equal(resolve(g.root, chunk.imports[0]), absolute);
    } else assert.deepEqual(chunk.imports, [expected]);
    assert.equal(execute(chunk,{require(id){
      if (converted) {
        assert.ok(id.startsWith('./') || id.startsWith('../'), 'relative module reference');
        assert.equal(resolve(g.root, id), absolute);
      } else assert.equal(id,expected);
      return {value:30};
    }}).result,31);
  } finally {await b.close()}
}
''').value == {'type': 'boolean', 'value': True}


def test_F05_T07():
    assert plugin_probe(r'''
for(const lastChoice of ['bag',true]) {
let importerAttributes, dependencyAttributes, info;
const built=await pluginBuild([{name:'resolver',resolveId(id,importer,options){
  if(id==='entry')return {id,attributes:{entryType:'root'}};
  if(id==='dep') {dependencyAttributes=options.attributes;
    importerAttributes=options.importerAttributes;
    return {id,attributes:{stage:'resolve'},syntheticNamedExports:'missing'};}
},load(id){
  if(id==='entry')return 'import {answer} from "dep" with { kind:"sample" }; export {answer}';
  if(id==='dep')return {code:'export default {answer:37}; export const bag={answer:43}',
    syntheticNamedExports:true};
}}, {name:'first',transform(code,id){if(id==='dep')return {code,syntheticNamedExports:'bag'}}},
{name:'last',transform(code,id){if(id==='dep' && lastChoice===true)return {code,syntheticNamedExports:true}},
 buildEnd(){info=this.getModuleInfo('dep')}}]);
assert.deepEqual(dependencyAttributes,{kind:'sample'});
assert.deepEqual(importerAttributes,{entryType:'root'});
assert.deepEqual(info.attributes,{stage:'resolve'});
assert.equal(info.syntheticNamedExports,lastChoice);
assert.equal(execute(built.chunk).answer,lastChoice===true?37:43);
}
// Source supply overrides resolution even when no transform contributes.
const loaded=await pluginBuild([{name:'load-choice',resolveId(id){return {id,syntheticNamedExports:'missing'}},
 load(id){return id==='entry'?'export {answer} from "dep"':{code:'export default {answer:61}',syntheticNamedExports:true}}}]);
assert.equal(execute(loaded.chunk).answer,61);
''').value == {'type': 'boolean', 'value': True}


def test_F05_T08():
    assert plugin_probe(r'''
let resolutions=[], sourceInfo, unresolved;
const built=await pluginBuild([{name:'delegator',async resolveId(id,importer,options){
 if(id==='entry') {
   const skipped=await this.resolve('alias',undefined); resolutions.push(skipped.id);
   const included=await this.resolve('alias',undefined,{skipSelf:false,custom:{participate:true}});
   resolutions.push(included.id);
   unresolved=await this.resolve('not-found-unique');
   sourceInfo=await this.load({id:skipped.id});
   return 'entry';
 }
 if(id==='alias')return options.custom?.participate?'own':'wrong-self';
}, load(id){if(id==='entry')return 'export {value} from "target"'}},
 {name:'delegate',resolveId(id){if(id==='alias'||id==='target')return 'target'},
 load(id){if(id==='target')return 'export const value=47'}}]);
assert.deepEqual(resolutions,['target','own']);assert.equal(unresolved,null);
assert.equal(sourceInfo.id,'target');assert.equal(sourceInfo.code,'export const value=47');
assert.equal(execute(built.chunk).value,47);
''').value == {'type': 'boolean', 'value': True}


def test_F05_T09():
    assert plugin_probe(r'''
const g=graph({'main.mjs':'import {n} from "./dep.mjs"; import {x} from "outside"; export const value=n+x; export const later=()=>import("./lazy.mjs")',
 'dep.mjs':'export const n=6; export const unused=99', 'lazy.mjs':'export const delayed=13', 'watch.txt':'watch'});
let infos, missing, watch, ast;
const b=await velora({input:g.id('main.mjs'),external:['outside'],plugins:[{name:'inspect',
 buildStart(){this.addWatchFile(g.id('watch.txt')); ast=this.parse('export const parsed=73');},
 buildEnd(){infos=Object.fromEntries([...this.getModuleIds()].map(id=>[id,this.getModuleInfo(id)]));
 missing=this.getModuleInfo('undiscovered');watch=this.getWatchFiles();}}]});
try {
 assert.equal(missing,null);assert.deepEqual(new Set(Object.keys(infos)),new Set([g.id('main.mjs'),g.id('dep.mjs'),g.id('lazy.mjs'),'outside']));
 const main=infos[g.id('main.mjs')], dep=infos[g.id('dep.mjs')], lazy=infos[g.id('lazy.mjs')], ext=infos.outside;
 assert.equal(main.code,readFileSync(g.id('main.mjs'),'utf8'));
 assert.deepEqual(new Set(main.exports),new Set(['value','later']));
 assert.equal(dep.code,readFileSync(g.id('dep.mjs'),'utf8'));
 assert.equal(lazy.code,readFileSync(g.id('lazy.mjs'),'utf8'));
 assert.deepEqual(new Set(dep.exports),new Set(['n','unused']));
 assert.deepEqual(lazy.exports,['delayed']);
 assert.deepEqual(new Set(main.importedIds),new Set([g.id('dep.mjs'),'outside']));
 assert.deepEqual(main.dynamicallyImportedIds,[g.id('lazy.mjs')]);
 assert.deepEqual(dep.importers,[g.id('main.mjs')]);assert.deepEqual(lazy.dynamicImporters,[g.id('main.mjs')]);
 assert.equal(main.isEntry,true);assert.equal(dep.isEntry,false);
 for(const info of [main,dep,lazy]) {assert.equal(info.isExternal,false);assert.equal(info.isIncluded,true)}
 assert.equal(ext.id,'outside');assert.equal(ext.isExternal,true);assert.deepEqual(ext.importers,[g.id('main.mjs')]);
 for(const key of ['code','exports','isIncluded'])assert.equal(ext[key],null,key);
 for(const file of ['main.mjs','dep.mjs','lazy.mjs','watch.txt']) {assert.ok(watch.includes(g.id(file)));assert.ok(b.watchFiles.includes(g.id(file)))}
 assert.equal(ast.type,'Program');assert.equal(ast.body[0].type,'ExportNamedDeclaration');
 assert.equal(ast.body[0].declaration.declarations[0].id.name,'parsed');
 assert.equal(ast.body[0].declaration.declarations[0].init.value,73);
 const result=await b.generate({format:'cjs',exports:'named',inlineDynamicImports:true});
 const values=execute(entryChunk(result),{require(){return {x:4}}});
 assert.equal(values.value,10);assert.equal((await values.later()).delayed,13);
} finally {await b.close()}
''').value == {'type': 'boolean', 'value': True}


def test_F05_T10():
    assert plugin_probe(r'''
let metadata, received;
const built=await pluginBuild([{name:'meta-resolve',async resolveId(id,importer,options){
 if(id==='entry')return {id,meta:{keep:1,replace:{old:2},collision:'resolve'}};
 if(id==='request')return this.resolve('actual',importer,{skipSelf:false,custom:{token:57}});
 if(id==='actual'){received=options.custom;return 'actual'};
},load(id){if(id==='entry')return {code:'export {value} from "request"',meta:{replace:{new:3},collision:'load'}};
 if(id==='actual')return 'export const value='+received.token;
},transform(code,id){if(id==='entry')return {code,meta:{collision:'transform',extra:4}}},
 buildEnd(){metadata=this.getModuleInfo('entry').meta}}]);
assert.deepEqual(metadata,{keep:1,replace:{new:3},collision:'transform',extra:4});
assert.deepEqual(received,{token:57});assert.equal(execute(built.chunk).value,57);
''').value == {'type': 'boolean', 'value': True}


def test_F05_T11():
    assert plugin_probe(r'''
for(const chosen of [true,'bag']) {
 const source=chosen===true?'export default {a:8,explicit:90}; export const explicit=12':
   'export const bag={a:8,explicit:90}; export const explicit=12';
 const provider={name:'synthetic',resolveId(id){return id},load(id){return id==='entry'?
   'export {a,explicit} from "dep"':{code:source,syntheticNamedExports:chosen}}};
 const built=await pluginBuild([provider]);assert.deepEqual(plain(execute(built.chunk)),{a:8,explicit:12});
 const entry=await pluginBuild([{...provider,load(){return {code:source,syntheticNamedExports:chosen}}}]);
 assert.deepEqual(new Set(entry.chunk.exports),new Set(chosen===true?['default','explicit']:['explicit']));
 const failure=await requestFailure(()=>velora({input:'entry',plugins:[{...provider,
   load(id){return id==='entry'?'export {a} from "dep"':{code:'export const other=1',syntheticNamedExports:chosen}}}]}));
 assert.equal(failure.code,'SYNTHETIC_NAMED_EXPORTS_NEED_NAMESPACE_EXPORT');
}
''').value == {'type': 'boolean', 'value': True}


def test_F05_T12():
    assert plugin_probe(r'''
let cache;
for(const value of [21,34]) {
 const notifications=[]; let started=false, ended=false, closed=false;
 const built=await pluginBuild([virtual({entry:'export {value} from "dep"',dep:'export const value=0'}),
 {name:'observe',buildStart(){started=true},transform(code,id){if(id==='dep')return {code:'export const value='+value,meta:{version:value}}},
 moduleParsed(info){notifications.push(info)},buildEnd(error){assert.equal(error,undefined);ended=true},
 closeBundle(){closed=true}}],{cache});
 // Unchanged cached source retains its prior transformed contribution.
 const expected=cache?21:value;
 assert.equal(started,true);assert.equal(ended,true);assert.equal(closed,true);
 assert.deepEqual(new Set(notifications.map(i=>i.id)),new Set(['entry','dep']));
 const dep=notifications.find(i=>i.id==='dep'),entry=notifications.find(i=>i.id==='entry');
 assert.equal(dep.code,'export const value='+expected);assert.deepEqual(dep.meta,{version:expected});
 assert.equal(dep.ast.body[0].declaration.declarations[0].init.value,expected);
 assert.deepEqual(entry.importedIds,['dep']);assert.equal(execute(built.chunk).value,expected);
 cache=built.cache;
}
''').value == {'type': 'boolean', 'value': True}


def test_F05_T13():
    assert plugin_probe(r'''
const control=await pluginBuild([virtual({entry:'export const value=9'})]);assert.equal(execute(control.chunk).value,9);
for(const hook of ['resolveId','load','transform']) {
 let ended,closed;
 const failure=await requestFailure(()=>velora({input:'entry',plugins:[
   {name:'responsible', [hook](){this.error({code:'CUSTOM_FAILURE',message:'caller supplied failure'})},
     buildEnd(error){ended=error;throw new Error('secondary cleanup')},closeBundle(error){closed=error}},
   virtual({entry:'export const value=9'})]}));
 assert.equal(failure.code,'PLUGIN_ERROR');assert.equal(failure.plugin,'responsible');
 assert.equal(failure.pluginCode,'CUSTOM_FAILURE');assert.equal(failure.hook,hook);
 if(hook==='transform')assert.equal(failure.id,'entry');
 assert.equal(ended.code,'PLUGIN_ERROR');assert.equal(ended.pluginCode,'CUSTOM_FAILURE');
 assert.equal(closed.code,'PLUGIN_ERROR');assert.equal(closed.pluginCode,'CUSTOM_FAILURE');
}
''').value == {'type': 'boolean', 'value': True}


def test_F05_T14():
    assert plugin_probe(r'''
const seen=[];
const built=await pluginBuild([{name:'amend',options(options){options.input='middle';options.treeshake=false;seen.push(options.input)}},
 {name:'replace',options(options){assert.equal(options.input,'middle');assert.equal(options.treeshake,false);
   return {...options,input:'final'};}},
 {name:'receive',options(options){seen.push(options.input)}},
 virtual({entry:'export const value=1',middle:'export const value=2',final:'export const value=63'})]);
assert.deepEqual(seen,['middle','final']);assert.equal(execute(built.chunk).value,63);
''').value == {'type': 'boolean', 'value': True}


def test_F05_T15():
    assert plugin_probe(r'''
let cache;
for(const [dependency,value] of [['first',14],['second',28]]) {
 const built=await pluginBuild([virtual({entry:'export {value} from "alias"',first:'export const value=14',second:'export const value=28'}),
 {name:'renew',shouldTransformCachedModule(){return true},
 transform(code,id){if(id==='entry')return code+';export const revised='+value},
 resolveId(id){if(id==='alias')return dependency}}],{cache});
 assert.deepEqual(plain(execute(built.chunk)),{value,revised:value});cache=built.cache;
}
''').value == {'type': 'boolean', 'value': True}


def test_F05_T16():
    assert plugin_probe(r'''
let cache;
for(const round of [0,1]) {
 let isolated,shared;
 const built=await pluginBuild([virtual({entry:'export const value=0'}),
 {name:'owner',buildStart(){assert.equal(this.cache.has('value'),round===1);
   assert.equal(this.cache.get('value'),round===1?16:undefined);
   this.cache.set('value',16+round);assert.equal(this.cache.get('value'),16+round);
   this.cache.set('remove',7);assert.equal(this.cache.delete('remove'),true);
   assert.equal(this.cache.has('remove'),false);assert.equal(this.cache.get('remove'),undefined)}},
 {name:'isolated',buildStart(){assert.equal(this.cache.has('value'),round===1);
   assert.equal(this.cache.get('value'),round===1?81:undefined);this.cache.set('value',81)},
   transform(code){isolated=this.cache.get('value');return code.replace('=0','='+isolated)}},
 {name:'writer',cacheKey:'shared',buildStart(){
   assert.equal(this.cache.get('shared'),round===1?25:undefined);this.cache.set('shared',25+round)}},
 {name:'reader',cacheKey:'shared',transform(code){shared=this.cache.get('shared');return code+';export const shared='+shared}}],{cache});
 assert.equal(isolated,81);assert.equal(shared,25+round);
 assert.deepEqual(plain(execute(built.chunk)),{value:81,shared:25+round});cache=built.cache;
}
''').value == {'type': 'boolean', 'value': True}


def test_F05_T17():
    assert plugin_probe(r'''
for(const kind of ['unnamed','duplicate']) {
 let firstStored;
 const storage={...(kind==='duplicate'?{name:'same'}:{}),buildStart(){this.cache.get('key')}};
 const error=await requestFailure(()=>velora({input:'entry',plugins:[virtual({entry:'export const value=1'}),
  ...(kind==='duplicate'?[{name:'same',buildStart(){
    this.cache.set('key',31); firstStored=this.cache.get('key');
  }}]:[]),storage]}));
 assert.equal(error.code,'PLUGIN_ERROR');
 assert.equal(error.pluginCode,kind==='unnamed'?'ANONYMOUS_PLUGIN_CACHE':'DUPLICATE_PLUGIN_NAME');
 if(kind==='duplicate')assert.equal(firstStored,31, 'the first implicit storage identity remains usable');
}
const explicit=await pluginBuild([virtual({entry:'export const value=0'}),
 {cacheKey:'identity',buildStart(){this.cache.set('key',42)},transform(){return 'export const value='+this.cache.get('key')}},
 {name:'same',cacheKey:'duplicate-explicit',buildStart(){this.cache.set('key',56)}},
 {name:'same',cacheKey:'duplicate-explicit',transform(code){return code+';export const shared='+this.cache.get('key')}}]);
assert.deepEqual(plain(execute(explicit.chunk)),{value:42,shared:56});
const disabled=await pluginBuild([virtual({entry:'export const value=0'}),{name:'disabled',
 buildStart(){this.cache.set('key',42);assert.equal(this.cache.has('key'),false);assert.equal(this.cache.get('key'),undefined)},
 transform(){return 'export const value=15'}}],{cache:false});
assert.equal(execute(disabled.chunk).value,15);
''').value == {'type': 'boolean', 'value': True}


def test_F05_T18():
    assert plugin_probe(r'''
let cache;
for(const value of [18,72]) {
 const built=await pluginBuild([virtual({entry:'export const value=0'}),{name:'stateful',
 buildStart(){this.cache.set('current',value)},transform(code){return code.replace('=0','='+this.cache.get('current'))}}],{cache});
 assert.equal(execute(built.chunk).value,value);cache=built.cache;
}
''').value == {'type': 'boolean', 'value': True}
