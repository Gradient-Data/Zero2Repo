# feature: F12
from F12_helpers import emission_probe


def test_F12_T01():
    assert emission_probe(r'''
const text='emitted text π\n', bytes=new Uint8Array([0,255,37,128,10]);
for (const naming of ['pattern','callback']) {
 let refs, names;
 const {result}=await emissionBuild({name:'content', buildStart(){
   refs=[this.emitFile({type:'asset',name:'note.txt',source:text}),
     this.emitFile({type:'asset',name:'raw.bin'}),
     this.emitFile({type:'asset',fileName:'fixed/data.txt',source:'fixed payload'})];
 }, renderStart(){this.setAssetSource(refs[1],bytes);},
 generateBundle(){names=refs.map(r=>this.getFileName(r));}}, undefined, {}, {
 assetFileNames:naming==='pattern'?'payload/[name][extname]':info=>{
   assert.ok(info.names.includes('note.txt') || info.names.includes('raw.bin'));
   return 'chosen/[name][extname]';
 }});
 assert.equal(names[0],(naming==='pattern'?'payload/':'chosen/')+'note.txt');
 assert.equal(names[1],(naming==='pattern'?'payload/':'chosen/')+'raw.bin');
 assert.equal(names[2],'fixed/data.txt');
 assert.equal(assetAt(result,names[0]).source,text);
 assert.deepEqual(Buffer.from(assetAt(result,names[1]).source),Buffer.from(bytes));
 assert.equal(assetAt(result,names[2]).source,'fixed payload');
 const runtime=await emissionRuntime(result);
 assert.equal((await runtime.load(entryChunk(result))).control,17);
 for(const name of names) assert.deepEqual(readFileSync(join(runtime.root,name)),Buffer.from(assetAt(result,name).source));
}
const identities=[];
for(const source of ['hashed original','hashed original','hashed revision']) {
 let ref;
 const {result}=await emissionBuild({name:'hashed-content',buildStart(){
   ref=this.emitFile({type:'asset',name:'payload.txt',source});
 },transform(code,id){if(id==='entry')return code+`\nexport const url=import.meta.VELORA_FILE_URL_${ref};`;}
 },undefined,{}, {assetFileNames:'content/[name]-[hash][extname]'});
 const assets=result.output.filter(f=>f.type==='asset');assert.equal(assets.length,1);
 const asset=assets[0];assert.equal(asset.source,source);
 assert.ok(asset.fileName.startsWith('content/payload-') && asset.fileName.endsWith('.txt'));
 const runtime=await emissionRuntime(result),ns=await runtime.load(entryChunk(result));
 assert.equal(ns.control,17);assert.equal(ns.url,pathToFileURL(join(runtime.root,asset.fileName)).href);
 assert.equal(readFileSync(new URL(ns.url),'utf8'),source);identities.push(asset.fileName);
}
assert.equal(identities[0],identities[1]);assert.notEqual(identities[0],identities[2]);
await requestFailure(()=>emissionBuild({name:'missing',buildStart(){this.emitFile({type:'asset',name:'absent.txt'});}}),'ASSET_SOURCE_MISSING');
''').value == {'type': 'boolean', 'value': True}


def test_F12_T02():
    assert emission_probe(r'''
let refs, names;
const shared='one shared payload';
const {result}=await emissionBuild({name:'duplicates',buildStart(){
 refs=[this.emitFile({type:'asset',name:'first.txt',source:shared}),
 this.emitFile({type:'asset',name:'second.txt',source:new Uint8Array(Buffer.from(shared))}),
 this.emitFile({type:'asset',fileName:'explicit/a.txt',source:shared}),
 this.emitFile({type:'asset',fileName:'explicit/b.txt',source:shared})];
 this.emitFile({type:'chunk',id:'other'});
},transform(code,id){if(id==='entry'||id==='other')return 'export const urls=['+refs.map(r=>'import.meta.VELORA_FILE_URL_'+r).join(',')+'];';},
 generateBundle(){names=refs.map(r=>this.getFileName(r));}}, {entry:'',other:''});
assert.equal(names[0],names[1]); assert.equal(names[2],'explicit/a.txt');assert.equal(names[3],'explicit/b.txt');
assert.equal(result.output.filter(o=>o.type==='asset').length,3);
const runtime=await emissionRuntime(result);
for(const chunk of result.output.filter(o=>o.type==='chunk'&&o.isEntry)) {
 const ns=await runtime.load(chunk);
 assert.deepEqual(ns.urls,names.map(n=>pathToFileURL(join(runtime.root,n)).href));
 for(const url of ns.urls) assert.equal(readFileSync(new URL(url),'utf8'),shared);
}
const collision='conflict.txt';
const conflict=await emissionBuild({name:'conflict',buildStart(){
 this.emitFile({type:'asset',fileName:collision,source:'first'});
 this.emitFile({type:'asset',fileName:collision,source:'second'});
}});
assert.equal((await (await emissionRuntime(conflict.result)).load(entryChunk(conflict.result))).control,17);
const warning=conflict.warnings.find(w=>w.code==='FILE_NAME_CONFLICT');
assert.ok(warning); assert.ok(warning.message.includes(collision));
assert.ok(['first','second'].includes(assetAt(conflict.result,collision).source));
''').value == {'type': 'boolean', 'value': True}


def test_F12_T03():
    assert emission_probe(r'''
for(const pluginOnly of [false,true]) {
 let refs,names;
 const {result}=await emissionBuild({name:'entries',buildStart(){
 refs=[this.emitFile({type:'chunk',id:'added',name:'added'})];
 if(pluginOnly) refs.push(this.emitFile({type:'chunk',id:'entry'}));
 refs.push(this.emitFile({type:'chunk',id:'after',implicitlyLoadedAfterOneOf:['entry']}));
 },generateBundle(){names=refs.map(r=>this.getFileName(r));}}, {
 entry:'globalThis.F12base=23; export const base=23;',
 added:"import {n} from 'dep'; export const value=n+4;",dep:'export const n=31;',
 after:'export const value=globalThis.F12base+6;'
 },pluginOnly?{input:[]}:{});
 const chunks=result.output.filter(o=>o.type==='chunk');
 const entry=chunks.find(c=>c.facadeModuleId==='entry'), added=chunks.find(c=>c.fileName===names[0]);
 const after=chunks.find(c=>c.fileName===names.at(-1));
 assert.ok(entry&&entry.isEntry); assert.ok(added&&added.isEntry); assert.ok(after);
 assert.ok(entry.implicitlyLoadedBefore.includes(after.fileName));
 const runtime=await emissionRuntime(result);delete globalThis.F12base;
 assert.equal((await runtime.load(entry)).base,23);
 assert.equal((await runtime.load(added)).value,35);
 assert.equal((await runtime.load(after)).value,29);delete globalThis.F12base;
}
await requestFailure(()=>emissionBuild({name:'unreachable',buildStart(){
 this.emitFile({type:'chunk',id:'after',implicitlyLoadedAfterOneOf:['orphan']});
}}, {entry:'export const x=1;',after:'export const y=2;',orphan:'export const z=3;'}),'MISSING_IMPLICIT_DEPENDANT');
''').value == {'type': 'boolean', 'value': True}


def test_F12_T04():
    assert emission_probe(r'''
const code='// prebuilt bytes retained\nexport const answer = 71;\n';
const map={version:3,file:'ready.js',sources:['source.js'],sourcesContent:['export const answer=71;'],names:[],mappings:'AAAA'};
let ref,name;
const {result}=await emissionBuild({name:'prebuilt',buildStart(){
 ref=this.emitFile({type:'prebuilt-chunk',fileName:'ready.js',code,exports:['answer'],map});
},generateBundle(){name=this.getFileName(ref);}});
assert.equal(name,'ready.js');
const prebuilt=result.output.find(o=>o.type==='chunk'&&o.fileName===name);
assert.ok(prebuilt);assert.equal(prebuilt.code,code);assert.deepEqual(prebuilt.exports,['answer']);assert.deepEqual(prebuilt.map,map);
assert.equal((await (await emissionRuntime(result)).load(prebuilt)).answer,71);
for(const descriptor of [{type:'prebuilt-chunk',code}, {type:'prebuilt-chunk',fileName:'bad.js',code:new Uint8Array([1,2])}]) {
 let hookThrew=false;
 const error=await requestFailure(()=>emissionBuild({name:'bad-prebuilt',buildStart(){
   try{this.emitFile(descriptor);}catch(error){hookThrew=true;throw error;}
 }}));
 if(hookThrew){assert.equal(error.code,'PLUGIN_ERROR');assert.equal(error.pluginCode,'VALIDATION_ERROR');
   assert.equal(error.plugin,'bad-prebuilt');assert.equal(error.hook,'buildStart');}
 else assert.equal(error.code,'VALIDATION_ERROR');
}
''').value == {'type': 'boolean', 'value': True}


def test_F12_T05():
    assert emission_probe(r'''
for(const custom of [false,true]) {
 let ref,name;const calls=[];
 const {result}=await emissionBuild({name:'urls',buildStart(){ref=this.emitFile({type:'asset',fileName:'media/data.bin',source:new Uint8Array([1,9,255])});},
 transform(code,id){if(id==='entry')return `export const string=import.meta.VELORA_FILE_URL_${ref}; export const object=import.meta.VELORA_FILE_URL_OBJ_${ref};`;},
 resolveFileUrl(info){calls.push(info);if(custom)return JSON.stringify('custom:'+info.fileName);},
 generateBundle(){name=this.getFileName(ref);}}, {entry:''},{},{entryFileNames:'nested/entries/[name].js'});
 const chunk=entryChunk(result),runtime=await emissionRuntime(result),ns=await runtime.load(chunk);
 assert.ok(calls.length>0);
 for(const call of calls){assert.equal(call.referenceId,ref);assert.equal(call.fileName,name);assert.equal(call.chunkId,chunk.fileName);assert.equal(call.moduleId,'entry');assert.equal(call.format,'es');assert.equal(resolve('/out',dirname(chunk.fileName),call.relativePath),resolve('/out',name));}
 if(custom){assert.equal(ns.string,'custom:'+name);assert.equal(ns.object,'custom:'+name);}
 else {assert.equal(typeof ns.string,'string');assert.ok(ns.object instanceof URL);assert.equal(ns.string,pathToFileURL(join(runtime.root,name)).href);assert.equal(ns.object.href,ns.string);assert.deepEqual(readFileSync(ns.object),Buffer.from([1,9,255]));}
}
await requestFailure(()=>emissionBuild({name:'unknown'}, {entry:'export const x=import.meta.VELORA_FILE_URL_unknownIdentity;'}),'FILE_NOT_FOUND');
''').value == {'type': 'boolean', 'value': True}


def test_F12_T06():
    assert emission_probe(r'''
for(const usage of ['live','absent','removed']) {
 let ref;
 const {result}=await emissionBuild({name:'conditional',buildStart(){ref=this.emitFile({type:'asset',fileName:'conditional.txt',source:'retained payload',needsCodeReference:true});},
 transform(code,id){if(id==='entry')return 'export const control=43;'+(usage==='live'?`export const url=import.meta.VELORA_FILE_URL_${ref};`:usage==='removed'?`const discarded=import.meta.VELORA_FILE_URL_${ref};`:'');}}, {entry:''});
 const runtime=await emissionRuntime(result),ns=await runtime.load(entryChunk(result));
 assert.equal(ns.control,43);
 const assets=result.output.filter(o=>o.type==='asset');
 if(usage==='live'){assert.equal(assets.length,1);assert.equal(assetAt(result,'conditional.txt').source,'retained payload');assert.equal(readFileSync(new URL(ns.url),'utf8'),'retained payload');}
 else assert.deepEqual(assets,[]);
}
''').value == {'type': 'boolean', 'value': True}


def test_F12_T07():
    assert emission_probe(r'''
let ref;
const good=await emissionBuild({name:'valid-source',buildStart(){ref=this.emitFile({type:'asset',name:'valid.txt'});this.setAssetSource(ref,'valid content');}});
assert.equal(good.result.output.find(o=>o.type==='asset').source,'valid content');
assert.equal((await (await emissionRuntime(good.result)).load(entryChunk(good.result))).control,17);
for(const kind of ['emit-invalid','set-invalid','unknown','chunk','repeat']) {
 let hookThrew=false;
 const error=await requestFailure(()=>emissionBuild({name:'invalid-source',buildStart(){
 try {
 if(kind==='emit-invalid')this.emitFile({type:'asset',name:'invalid.txt',source:{payload:1}});
 else if(kind==='unknown')this.setAssetSource('unknownIdentity','data');
 else if(kind==='chunk')this.setAssetSource(this.emitFile({type:'chunk',id:'entry'}),'data');
 else {const id=this.emitFile({type:'asset',name:'invalid.txt',...(kind==='repeat'?{source:'first'}:{})});this.setAssetSource(id,kind==='repeat'?'second':42);}
 } catch(error){hookThrew=true;throw error;}
 }}));
 const cause=kind==='repeat'?'ASSET_SOURCE_ALREADY_SET':kind==='unknown'?'ASSET_NOT_FOUND':'VALIDATION_ERROR';
 if(hookThrew){assert.equal(error.code,'PLUGIN_ERROR');assert.equal(error.pluginCode,cause);
   assert.equal(error.plugin,'invalid-source');assert.equal(error.hook,'buildStart');}
 else assert.equal(error.code,cause);
}
''').value == {'type': 'boolean', 'value': True}
