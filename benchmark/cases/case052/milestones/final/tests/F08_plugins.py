# feature: F08
"""Acceptance tests for plugin sources, participation, and public failures."""

import base64

from _helpers import run_command
from F02_helpers import F02_ROOT, f02_node
from F06_helpers import f06_go
from F08_helpers import f08_project


def test_virtual_sources_loaders_namespaces_and_resolution_directory():
    f08_project({
        'selected/offset.js': 'export default 37;',
        'offset.js': 'export default -100;',
    }, r'''
const result=await f06Build({entryPoints:['virtual-entry'],bundle:true,format:'cjs',
  plugins:[{name:'source-provider',setup(build) {
    build.onResolve({filter:/^virtual-entry$/},()=>({path:'root',namespace:'memory'}));
    build.onResolve({filter:/^(left|right)$/,namespace:'memory'},args=>({
      path:'shared',namespace:args.path}));
    build.onResolve({filter:/^(data|words)$/,namespace:'memory'},args=>({
      path:args.path,namespace:'memory'}));
    build.onLoad({filter:/^root$/,namespace:'memory'},()=>({loader:'ts',
      resolveDir:path.join(project,'selected'),contents:`
        import a from 'left'; import b from 'right'; import data from 'data';
        import words from 'words'; import offset from './offset.js';
        const values: unknown[]=[a,b,data.nested,words,offset]; globalThis.answer=values;
      `}));
    for(const [namespace,value] of [['left',11],['right',29]]) {
      build.onLoad({filter:/^shared$/,namespace},()=>({contents:`export default ${value}`}));
    }
    build.onLoad({filter:/^data$/,namespace:'memory'},()=>({
      loader:'json',contents:'{"nested":[true,19,"plugin"]}'}));
    build.onLoad({filter:/^words$/,namespace:'memory'},()=>({
      loader:'text',contents:new TextEncoder().encode('line one\nΩ\n')}));
  }}]});
assert.deepEqual(plain(f07Scope(result).answer),[11,29,[true,19,'plugin'],'line one\nΩ\n',37]);
''')


def test_handler_filters_precedence_fallthrough_and_async_results():
    f08_project({'ordinary.js':'export default 31;'}, r'''
const calls=[];
const plugins=[{name:'declining-participant',setup(build) {
  build.onResolve({filter:/^selected$/},()=>{calls.push('resolve-plugin-first')});
  build.onLoad({filter:/^value$/,namespace:'chosen'},()=>{calls.push('load-plugin-first');return null});
}},{name:'selection',setup(build) {
  const forbidden=()=>{throw new Error('An excluded or shadowed handler ran')};
  build.onResolve({filter:/^unrelated$/},forbidden);
  build.onResolve({filter:/^selected$/,namespace:'different'},forbidden);
  build.onResolve({filter:/^selected$/},()=>{calls.push('resolve-first');return null});
  build.onResolve({filter:/^selected$/},async()=>{
    await Promise.resolve();calls.push('resolve-second');return {path:'value',namespace:'chosen'};
  });
  build.onResolve({filter:/^selected$/},forbidden);
  build.onResolve({filter:/^other$/},()=>({path:'other',namespace:'chosen'}));
  build.onResolve({filter:/ordinary/},()=>{calls.push('ordinary');});
  build.onLoad({filter:/^unrelated$/,namespace:'chosen'},forbidden);
  build.onLoad({filter:/^value$/,namespace:'different'},forbidden);
  build.onLoad({filter:/^value$/,namespace:'chosen'},()=>{calls.push('load-first');});
  build.onLoad({filter:/^value$/,namespace:'chosen'},async()=>{
    await Promise.resolve();calls.push('load-second');return {contents:'export default 17'};
  });
  build.onLoad({filter:/^value$/,namespace:'chosen'},forbidden);
  build.onLoad({filter:/^other$/,namespace:'chosen'},()=>({contents:'export default 23'}));
  build.onLoad({filter:/ordinary/},()=>{calls.push('ordinary-load');return null});
}}];
assert.deepEqual(await f07Answer(`import a from 'selected';import b from 'other';
  import c from './ordinary.js';globalThis.answer=[a,b,c]`,{plugins}),[17,23,31]);
assert.deepEqual(calls.filter(x=>x.startsWith('resolve-')),
  ['resolve-plugin-first','resolve-first','resolve-second']);
assert.deepEqual(calls.filter(x=>x.startsWith('load-')),
  ['load-plugin-first','load-first','load-second']);
assert.equal(calls.filter(x=>x==='ordinary').length,1);
assert.equal(calls.filter(x=>x==='ordinary-load').length,1);
// Both handler kinds must explicitly reject unsupported filter constructs.
for(const filter of [/(a)\1/,/a(?=b)/,/a(?!b)/,/(?<=a)b/,/(?<!a)b/]) {
  for(const kind of ['onResolve','onLoad']) {
    await assert.rejects(()=>f07Build('globalThis.answer=1',{plugins:[{
      name:'invalid-filter',setup(build) {build[kind]({filter},()=>({}));}
    }]}),Error);
  }
}
''')


def test_import_context_metadata_configured_resolution_and_flags():
    f08_project({
        'disk/picked.js': 'export default 41;',
        'disk/decoy.js': 'export default -100;',
    }, r'''
for(const sideEffects of [true,false]) {
  const observed=new Map(), rootData={origin:'content'}, loadData={origin:'resolution'};
  const source=`import value from 'attributed' with {flavor:'sweet'};
    import ordinary from 'ordinary'; import 'effect';
    const common=require('common'); const external=require('runtime');
    globalThis.answer=import('lazy').then(lazy=>
      [value,ordinary,common,lazy.default,external.basename('/parent/leaf')]);`;
  const result=await f06Build({entryPoints:['entry'],bundle:true,format:'cjs',
    alias:{configured:'./disk/picked.js'},plugins:[{name:'context-provider',setup(build) {
      build.onResolve({filter:/^entry$/},args=>{
        assert.equal(args.importer,'');assert.equal(args.kind,'entry-point');
        return {path:'root',namespace:'virtual'};
      });
      build.onResolve({filter:/^(attributed|ordinary|effect|common|lazy|runtime)$/,namespace:'virtual'},async args=>{
        observed.set(args.path,{importer:args.importer,kind:args.kind,namespace:args.namespace,with:args.with});
        assert.equal(args.pluginData,rootData);
        if(args.path==='ordinary') {
          const resolved=await build.resolve('configured',{kind:args.kind,resolveDir:project});
          assert.deepEqual(resolved.errors,[]);
          const absent=await build.resolve('./absent-dependency.js',{kind:args.kind,resolveDir:project});
          assert.ok(Array.isArray(absent.errors) && absent.errors.length>0,'Failed resolution must report errors');
          return resolved;
        }
        if(args.path==='runtime') return {path:'node:path',external:true};
        return {path:args.path,namespace:'virtual',pluginData:loadData,
          ...(args.path==='effect'?{sideEffects}:{})};
      });
      build.onLoad({filter:/.*/,namespace:'virtual'},args=>{
        if(args.path==='root') return {contents:source,pluginData:rootData};
        assert.equal(args.pluginData,loadData);
        const contents={attributed:'export default 13',common:'module.exports=17',
          lazy:'export default 23',effect:'globalThis.effects.push("effect")'}[args.path];
        assert.equal(typeof contents,'string');
        return {contents};
      });
    }}]});
  const requested=[];
  const scope=f07Scope(result,{effects:[],require(name){requested.push(name);return require(name)}});
  assert.deepEqual(plain(await scope.answer),[13,41,17,23,'leaf']);
  assert.deepEqual(requested,['node:path']);
  assert.deepEqual(plain(scope.effects),sideEffects?['effect']:[]);
  assert.deepEqual([...observed.keys()].sort(),['attributed','common','effect','lazy','ordinary','runtime']);
  for(const [dependency,context] of observed) {
    assert.equal(context.importer,'root');assert.equal(context.namespace,'virtual');
    assert.equal(context.kind,dependency==='lazy'?'dynamic-import':
      ['common','runtime'].includes(dependency)?'require-call':'import-statement');
    assert.deepEqual(context.with,dependency==='attributed'?{flavor:'sweet'}:{});
  }
}
''')


def test_build_lifecycle_rebuild_diagnostics_completion_order_and_disposal():
    f08_project({}, r'''
let generation=0,startedGeneration=0,mode='success';
const events=[],disposed=[];
let disposeA,disposeB;
const disposal=Promise.all([new Promise(r=>disposeA=r),new Promise(r=>disposeB=r)]);
const ctx=await api.context({absWorkingDir:project,entryPoints:['entry'],bundle:true,
  write:false,format:'cjs',logLevel:'silent',plugins:[
  {name:'first-participant',setup(build) {
    build.onStart(async()=>{
      await Promise.resolve();events.push(['start-a',generation]);startedGeneration=generation;
      if(mode==='start-warning') return {warnings:[{text:'start warning supplied by caller'}]};
      if(mode==='start-error') return {errors:[{text:'start error supplied by caller'}]};
    });
    build.onResolve({filter:/^entry$/},()=>({path:'entry',namespace:'virtual'}));
    build.onLoad({filter:/.*/,namespace:'virtual'},()=>{
      assert.equal(startedGeneration,generation);
      return {contents:`globalThis.answer=${startedGeneration}`};
    });
    build.onEnd(async result=>{
      events.push(['end-a',generation]);
      if(mode!=='start-error') {
        assert.deepEqual(result.errors,[]);
        assert.equal(f07Scope(result).answer,generation);
      } else assert.ok(result.errors.some(x=>x.pluginName==='first-participant'));
      await Promise.resolve();
      if(mode==='end-warning') return {warnings:[{text:'end warning supplied by caller'}]};
      if(mode==='end-error') return {errors:[{text:'end error supplied by caller'}]};
    });
    build.onDispose(()=>{disposed.push('a');disposeA()});
  }},
  {name:'second-participant',setup(build) {
    build.onStart(()=>{events.push(['start-b',generation])});
    build.onEnd(result=>{
      events.push(['end-b',generation]);
      const severity=mode.endsWith('error')?'errors':'warnings';
      if(mode!=='success') assert.ok(result[severity].some(x=>x.pluginName==='first-participant'));
    });
    build.onDispose(()=>{disposed.push('b');disposeB()});
  }}]});
try {
  for(const selected of ['success','start-warning','end-warning','start-error','end-error']) {
    mode=selected;generation++;
    if(mode.endsWith('error')) {
      await f08Failure(()=>ctx.rebuild(),'first-participant',
        mode==='start-error'?'start error supplied by caller':'end error supplied by caller');
    } else {
      const result=await ctx.rebuild();
      assert.equal(f07Scope(result).answer,generation);
      if(mode.endsWith('warning')) assert.ok(result.warnings.some(x=>
        x.pluginName==='first-participant' && x.text===(mode==='start-warning'?
          'start warning supplied by caller':'end warning supplied by caller')));
    }
    const current=events.filter(x=>x[1]===generation).map(x=>x[0]);
    assert.deepEqual(current.filter(x=>x.startsWith('start-')).sort(),['start-a','start-b']);
    assert.deepEqual(current.filter(x=>x.startsWith('end-')),['end-a','end-b']);
  }
  assert.deepEqual(disposed,[]);
} finally {await ctx.dispose();}
await f08Bounded(disposal);
assert.deepEqual(disposed.sort(),['a','b']);
// A one-shot build also releases its resources and notifies its plugins.
const oneShot=[];let released;const gone=new Promise(r=>released=r);
const single=await f06Build({stdin:{contents:'globalThis.answer=71'},format:'cjs',plugins:[{name:'one-shot',setup(build) {
  build.onStart(()=>{oneShot.push('start')});build.onEnd(()=>{oneShot.push('end')});
  build.onDispose(()=>{oneShot.push('dispose');released()});
}}]});
assert.equal(f07Scope(single).answer,71);
await f08Bounded(gone);
assert.deepEqual(oneShot,['start','end','dispose']);
''')


def test_plugin_diagnostics_failures_and_invalid_descriptions():
    f08_project({}, r'''
const warningResult=await f06Build({entryPoints:['entry'],bundle:true,format:'cjs',plugins:[{
  name:'warning-provider',setup(build) {
    build.onResolve({filter:/.*/},()=>({path:'entry',namespace:'virtual',
      warnings:[{text:'resolution warning supplied by caller'}]}));
    build.onLoad({filter:/.*/,namespace:'virtual'},()=>({contents:'globalThis.answer=43',
      warnings:[{text:'content warning supplied by caller'}]}));
  }
}]});
assert.equal(f07Scope(warningResult).answer,43);
for(const text of ['resolution warning supplied by caller','content warning supplied by caller']) {
  assert.ok(warningResult.warnings.some(x=>x.pluginName==='warning-provider' && x.text===text));
}
for(const phase of ['resolve','load']) {
  for(const failure of ['reported','thrown','rejected']) {
    const name=phase+'-'+failure, text='caller failure '+name;
    const fail=()=>{
      if(failure==='reported') return {errors:[{text}]};
      if(failure==='thrown') throw new Error(text);
      return Promise.reject(new Error(text));
    };
    await f08Failure(()=>f06Build({entryPoints:['entry'],bundle:true,plugins:[{name,setup(build) {
      build.onResolve({filter:/.*/},phase==='resolve'?fail:()=>({path:'entry',namespace:'virtual'}));
      build.onLoad({filter:/.*/,namespace:'virtual'},phase==='load'?fail:()=>({contents:'globalThis.answer=1'}));
    }}]}),name,text);
  }
}
// Invalid inputs must produce explicit programmatic failures, independent of prose.
const invalidPlugins=[
  {setup(){}},
  {name:'missing-setup'},
  {name:'bad-filter',setup(build){build.onResolve({filter:'entry'},()=>({}))}},
  {name:'missing-filter',setup(build){build.onLoad({},()=>({}))}},
  {name:'relative-file-path',setup(build){build.onResolve({filter:/.*/},()=>({path:'relative.js'}))}},
  {name:'invalid-description',setup(build){build.onResolve({filter:/.*/},()=>({path:17}))}},
  {name:'unknown-description-field',setup(build){build.onResolve({filter:/.*/},()=>({unknown:true}))}},
  ...[17,{contents:17},{contents:'export default 1',loader:'unknown'}].map((description,i)=>({
    name:'invalid-content-'+i,setup(build) {
      build.onResolve({filter:/.*/},()=>({path:'entry',namespace:'virtual'}));
      build.onLoad({filter:/.*/,namespace:'virtual'},()=>description);
    }
  })),
];
// The entry exists on disk, so only the plugin problem can explain each refusal.
f06Put('entry','globalThis.answer=61');
const control=await f06Build({entryPoints:['entry'],bundle:true,format:'cjs',plugins:[
  {name:'valid-control',setup(build){build.onResolve({filter:/^never$/},()=>null)}}]});
assert.equal(f07Scope(control).answer,61);
for(const plugin of invalidPlugins) {
  await rejected(()=>f06Build({entryPoints:['entry'],bundle:true,plugins:[plugin]}));
}
// Thrown and rejected failures outside resolve/load are attributed in the same way.
for(const failure of ['thrown','rejected']) {
  const text='caller failure hook '+failure;
  const fail=()=>{if(failure==='thrown') throw new Error(text);return Promise.reject(new Error(text));};
  for(const hook of ['onStart','onEnd']) {
    await f08Failure(()=>f06Build({entryPoints:['entry'],bundle:true,plugins:[{
      name:hook+'-'+failure,setup(build){build[hook](fail)}}]}),hook+'-'+failure,text);
  }
}
await f08Failure(()=>f06Build({entryPoints:['entry'],bundle:true,plugins:[{
  name:'setup-thrown',setup(){throw new Error('caller failure setup')}}]}),'setup-thrown','caller failure setup');
''')


def test_plugins_across_async_javascript_go_and_initialized_browser():
    f08_project({}, r'''
const plugin={name:'availability',setup(build) {
  build.onResolve({filter:/.*/},()=>({path:'entry',namespace:'virtual'}));
  build.onLoad({filter:/.*/,namespace:'virtual'},()=>({contents:'globalThis.answer=47'}));
}};
const result=await f06Build({entryPoints:['entry'],plugins:[plugin],bundle:true,format:'cjs'});
assert.equal(f07Scope(result).answer,47);
// Identical requests without plugins succeed, so the refusal is caused by the combination.
const syncOptions={stdin:{contents:'globalThis.answer=47'},write:false,logLevel:'silent'};
assert.equal(execute(api.buildSync(syncOptions).outputFiles[0].text).answer,47);
assert.equal(execute((await api.transform('globalThis.answer=47',{logLevel:'silent'})).code).answer,47);
assert.equal(execute(api.transformSync('globalThis.answer=47',{logLevel:'silent'}).code).answer,47);
await rejected(()=>api.buildSync({...syncOptions,plugins:[plugin]}));
await rejected(()=>api.transform('globalThis.answer=47',{plugins:[plugin],logLevel:'silent'}));
assert.throws(()=>api.transformSync('globalThis.answer=47',{plugins:[plugin],logLevel:'silent'}),Error);
''')

    go = f06_go(r'''
package main
import ("encoding/json"; "os"; "github.com/velnora-maintainers/velnora/pkg/api")
func main() {
  completed:=0
  result:=api.Build(api.BuildOptions{EntryPoints:[]string{"entry"}, Bundle:true,
    Write:false, Format:api.FormatCommonJS, LogLevel:api.LogLevelSilent,
    Plugins:[]api.Plugin{{Name:"go-sources",Setup:func(build api.PluginBuild) {
      build.OnResolve(api.OnResolveOptions{Filter:"^(entry|dependency)$"},func(args api.OnResolveArgs)(api.OnResolveResult,error) {
        return api.OnResolveResult{Path:args.Path,Namespace:"memory"},nil
      })
      build.OnLoad(api.OnLoadOptions{Filter:".*",Namespace:"memory"},func(args api.OnLoadArgs)(api.OnLoadResult,error) {
        source:="export default 53"
        if args.Path=="entry" {source="import value from 'dependency'; globalThis.answer=value+6"}
        return api.OnLoadResult{Contents:&source,Loader:api.LoaderJS},nil
      })
      build.OnEnd(func(result *api.BuildResult)(api.OnEndResult,error) {completed++;return api.OnEndResult{},nil})
    }}},
  })
  json.NewEncoder(os.Stdout).Encode(map[string]interface{}{"result":result,"completed":completed})
}
''')
    assert not go['result']['Errors'], go['result']['Errors']
    assert go['completed'] == 1
    assert len(go['result']['OutputFiles']) == 1
    code = base64.b64decode(go['result']['OutputFiles'][0]['Contents'])
    executed = run_command(['node', '-e', code.decode() + ';console.log(JSON.stringify(globalThis.answer))'], cwd=F02_ROOT)
    assert executed.returncode == 0, executed.stderr.decode()
    assert executed.stdout == b'59\n'

    f02_node(r'''
const puppeteer=require('puppeteer'),fs=require('node:fs');
const browser=await puppeteer.launch({executablePath:'/opt/browser-runtime/chrome-linux64/chrome',
  headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
try {
  const page=await browser.newPage();
  await page.addScriptTag({content:fs.readFileSync('./npm/velnora-wasm/lib/browser.js','utf8')});
  const wasm=fs.readFileSync('./npm/velnora-wasm/velnora.wasm').toString('base64');
  const result=await page.evaluate(async wasm=>{
    await velnora.initialize({worker:false,wasmURL:'data:application/wasm;base64,'+wasm});
    const loaded=[];
    const result=await velnora.build({entryPoints:['entry'],bundle:true,format:'iife',write:false,
      plugins:[{name:'browser-sources',setup(build) {
        build.onResolve({filter:/^(entry|dependency)$/},async args=>({path:args.path,namespace:'memory'}));
        build.onLoad({filter:/.*/,namespace:'memory'},async args=>{
          loaded.push(args.path);
          return {contents:args.path==='entry'?
            "import value from 'dependency';globalThis.answer=value*3":'export default 19'};
        });
      }}]});
    if(result.outputFiles.length!==1) throw new Error('Expected one executable output');
    (0,eval)(result.outputFiles[0].text);
    return {answer:globalThis.answer,loaded:loaded.sort()};
  },wasm);
  assert.deepEqual(result,{answer:57,loaded:['dependency','entry']});
} finally {await browser.close();}
''', timeout=120)
