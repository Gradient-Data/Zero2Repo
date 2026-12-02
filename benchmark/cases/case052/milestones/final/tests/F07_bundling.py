# feature: F07
"""Acceptance tests for dependency resolution and executable bundles."""

import io
import json
import zipfile

from F07_helpers import f02_assert_completed, f07_execute, f07_project


def test_mixed_graph_and_shared_state():
    f07_project({
        'state.cjs': 'globalThis.loads=(globalThis.loads||0)+1; let n=3; exports.next=()=>++n;',
        'bridge.js': "export {next} from './state.cjs'; export * from './cycle-a.js';",
        'cycle-a.js': "import {readB} from './cycle-b.js'; export const a=7; export const read=()=>[a,readB()];",
        'cycle-b.js': "import {a} from './cycle-a.js'; export const readB=()=>a+2;",
        'lazy.js': "import {next} from './state.cjs'; export default ()=>next();",
        'effect.js': "globalThis.effects.push('loaded');",
    }, r'''
const result=await f07Build(`
  import * as names from './bridge.js'; import './effect.js';
  const first=require('./state.cjs'); const second=require('./state.cjs');
  globalThis.answer=(async()=>{
    const lazy=await import('./lazy.js');
    return [names.next(), first.next(), second.next(), lazy.default(), names.read(), loads, effects];
  })();
`);
// No source filesystem or host require is supplied to the generated program.
const scope=f07Scope(result,{effects:[]});
assert.deepEqual(plain(await scope.answer),[4,5,6,7,[7,9],1,['loaded']]);
''')


def test_filesystem_and_extension_resolution():
    f07_project({
        'src/near.js': "import n from 'choice'; import a from 'ancestor'; import r from './relative.js'; export default [n,a,r];",
        'src/relative.js':"export default 'importer-relative';",
        'relative.js':"export default 'wrong';",
        'src/node_modules/choice/index.js': "export default 'near';",
        'node_modules/choice/index.js': "export default 'outer';",
        'node_modules/ancestor/index.js': "export default 'ancestor';",
        'dir/index.js': "export default 'directory';",
        'absolute.js': "export default 'absolute';",
        'exact': "export default 'exact';",
        'exact.tsx': "export default 'wrong';",
    }, r'''
const absolute=JSON.stringify(path.join(project,'absolute.js'));
assert.deepEqual(await f07Answer(`import n from './src/near.js'; import d from './dir';
 import a from ${absolute}; import e from './exact'; globalThis.answer=[n,d,a,e]`),
 [['near','ancestor','importer-relative'],'directory','absolute','exact']);
// Remove the winning candidate after each build to expose every default rank.
const extensions=['.tsx','.ts','.jsx','.js','.css','.json'];
for (const [i,ext] of extensions.entries()) {
  f06Put('rank'+ext, ext==='.json' ? '25' : ext==='.css' ? '.rank {color:red}' : `export default ${i};`);
}
for(let i=0;i<extensions.length;i++) {
  const r=await f06Build({bundle:true,format:'cjs',outdir:'out',
    stdin:{contents:"import value from './rank';globalThis.answer=value",resolveDir:project}});
  const js=r.outputFiles.filter(f=>f.path.endsWith('.js'));
  assert.equal(js.length,1);
  const scope=execute(js[0].text,{module:{exports:{}}});
  if(extensions[i]==='.css') {
    assert.equal(r.outputFiles.filter(f=>f.path.endsWith('.css')).length,1);
    assert.deepEqual(plain(scope.answer),{});
  } else assert.equal(scope.answer,extensions[i]==='.json'?25:i);
  fs.unlinkSync(path.join(project,'rank'+extensions[i]));
}
f06Put('rank.tsx',"export default 'tsx'");f06Put('rank.js',"export default 'js'");
// Every listed candidate is tried in the caller's order (the first listed one is absent here).
assert.equal(await f07Answer("import x from './rank';globalThis.answer=x",{resolveExtensions:['.mjs','.js','.tsx']}),'js');
// The caller's list replaces the default preference: unlisted extensions are not candidates.
f06Put('only.tsx',"export default 'unlisted'");
await rejected(()=>f07Build("import x from './only';globalThis.answer=x",{resolveExtensions:['.js']}));
assert.equal(await f07Answer("import x from './only';globalThis.answer=x"),'unlisted');
''')


def test_platform_defaults_and_node_builtins():
    f07_project({'dep.js':'export const value=31;'}, r'''
const source="import {value} from './dep.js'; export const answer=value+4";
for(const platform of [undefined,'browser','node','neutral']) {
  const options={bundle:true,stdin:{contents:source,resolveDir:project}};
  if(platform!==undefined) options.platform=platform;
  if(platform===undefined || platform==='browser') options.globalName='Library';
  const r=await f06Build(options);
  assert.equal(r.outputFiles.length,1);
  if(platform===undefined || platform==='browser') {
    compatible(f07Code(r),'latest');
    const scope=execute(f07Code(r));
    assert.equal(scope.Library.answer,35);
  } else if(platform==='node') {
    assert.equal(f07Scope(r).module.exports.answer,35);
  } else {
    assert.equal((await f07ESM(r)).answer,35);
    assert.ok(acorn.parse(f07Code(r),{ecmaVersion:'latest',sourceType:'module'}).body.some(n=>n.type==='ExportNamedDeclaration'));
  }
}
// Built-ins are recognised both with and without the explicit node: scheme.
const builtin=await f07Build("import {basename} from 'node:path'; import {sep} from 'path'; globalThis.answer=basename('/a/leaf')+sep",{platform:'node'});
const requested=[];
assert.equal(f07Scope(builtin,{require:name=>{requested.push(name);return require(name);}}).answer,'leaf/');
assert.deepEqual(requested.sort(),['node:path','path']);
''')


def test_package_maps_and_conditions():
    f07_project({}, r'''
function destination(name,value) { f06Put('node_modules/maps/'+name+'.js',`export default ${JSON.stringify(value)}`); return './'+name+'.js'; }
const exportsMap={
 '.':{custom:destination('custom','custom'),browser:destination('browser','browser'),node:destination('node','node'),default:destination('default','default')},
 './form':{import:destination('import','import'),require:destination('require','require')},
 './module':{module:destination('module','module'),default:destination('plain','plain')},
 './ordered':{default:destination('first','first'),custom:destination('late','late')},
 './item/exact':destination('exact','exact'),
 './item/*':'./broad/*.js', './item/deep/*':'./deep/*.js', './item/*.suffix-end':'./suffix/*.js',
 './blocked':null, './inactive':{unknown:'./default.js'}
};
f06Put('node_modules/maps/package.json',JSON.stringify({exports:exportsMap,main:'./legacy.js'}));
f06Put('node_modules/maps/legacy.js',"export default 'wrong'");
for(const folder of ['broad','deep','suffix']) {
  f06Put(`node_modules/maps/${folder}/exact.js`,`export default 'wrong'`);
  f06Put(`node_modules/maps/${folder}/x.js`,`export default '${folder}'`);
}
f06Put('node_modules/maps/broad/deep/x.js',"export default 'wrong'");
f06Put('node_modules/maps/broad/x.suffix-end.js',"export default 'wrong'");
// The prefix rank decides before the suffix (and before overall key length).
f06Put('node_modules/maps/deep/y.suffix-end.js',"export default 'deep-first'");
f06Put('node_modules/maps/suffix/deep/y.js',"export default 'wrong'");
const read=spec=>`import value from ${JSON.stringify(spec)}; globalThis.answer=value`;
for(const [platform,expected] of [['browser','browser'],['node','node'],['neutral','default']]) {
  assert.equal(await f07Answer(read('maps'),{platform}),expected);
  assert.equal(await f07Answer(read('maps/module'),{platform}),platform==='neutral'?'plain':'module');
  assert.equal(await f07Answer(read('maps/module'),{platform,conditions:[]}), 'plain');
  assert.equal(await f07Answer(read('maps'),{platform,conditions:[]}),expected);
}
// Every caller-supplied condition is active, not only the first one listed.
assert.equal(await f07Answer(read('maps'),{conditions:['unlisted','custom']}),'custom');
assert.equal(await f07Answer(read('maps/module'),{platform:'neutral',conditions:['module']}),'module');
assert.equal(await f07Answer(read('maps/ordered'),{conditions:['custom']}),'first');
assert.equal(await f07Answer(read('maps/form')),'import');
assert.equal(await f07Answer("globalThis.answer=require('maps/form').default"),'require');
for(const [spec,value] of [['maps/item/exact','exact'],['maps/item/x','broad'],['maps/item/deep/x','deep'],['maps/item/x.suffix-end','suffix'],['maps/item/deep/y.suffix-end','deep-first']]) {
 assert.equal(await f07Answer(read(spec)),value);
}
for(const name of ['blocked','inactive','private']) f06Put(`node_modules/maps/${name}.js`,"export default 'must-not-load'");
for(const spec of ['maps/blocked','maps/inactive','maps/private']) await rejected(()=>f07Build(read(spec)));
f06Put('package.json',JSON.stringify({imports:{
 '#chosen':'./local.js','#*':'./broad/*.js','#parts/*':'./parts/*.js',
 '#parts/deep/*':'./deep/*.js','#parts/*.longer-tail':'./suffix/*.js',
 '#form':{import:'./import.js',require:'./require.cjs'},
 '#conditional':{custom:'./custom.js',default:'./default.js'},'#blocked':null
}}));
for(const [name,value] of [['local','local'],['broad/chosen','wrong'],['parts/z','part'],
 ['broad/parts/z','wrong'],['parts/deep/z','wrong'],['deep/z','deep'],
 ['parts/z.longer-tail','wrong'],['suffix/z','suffix'],['deep/y.longer-tail','deep-first'],['suffix/deep/y','wrong'],['import','import'],['custom','custom'],['default','default']]) {
 f06Put(name+'.js',`export default '${value}'`);
}
f06Put('require.cjs',"module.exports='require'");
assert.deepEqual(await f07Answer("import a from '#chosen'; import b from '#parts/z'; import c from '#parts/deep/z'; import d from '#parts/z.longer-tail'; import e from '#parts/deep/y.longer-tail'; globalThis.answer=[a,b,c,d,e]"),['local','part','deep','suffix','deep-first']);
assert.equal(await f07Answer(read('#form')),'import');
assert.equal(await f07Answer("globalThis.answer=require('#form')"),'require');
assert.equal(await f07Answer(read('#conditional')),'default');
assert.equal(await f07Answer(read('#conditional'),{conditions:['custom']}),'custom');
await rejected(()=>f07Build(read('#blocked')));
''')


def test_package_entry_preferences_and_browser_replacements():
    f07_project({}, r'''
f06Put('node_modules/entry/package.json',JSON.stringify({browser:'./browser.js',module:'./module.js',main:'./main.cjs'}));
for(const field of ['browser','module']) f06Put(`node_modules/entry/${field}.js`,`export default '${field}'`);
f06Put('node_modules/entry/main.cjs',"module.exports='main'");
const source="import value from 'entry'; globalThis.answer=value";
assert.equal(await f07Answer(source),'browser');
assert.equal(await f07Answer(source,{platform:'node'}),'main');
await rejected(()=>f07Build(source,{platform:'neutral'}));
assert.equal(await f07Answer(source,{platform:'neutral',mainFields:['module','main']}),'module');
assert.equal(await f07Answer(source,{mainFields:['main','module']}),'main');
f06Put('node_modules/entry/package.json',JSON.stringify({module:'./module.js',main:'./main.cjs'}));
assert.equal(await f07Answer(source),'module');
f06Put('node_modules/entry/module.js',"export default {next:()=>-1}");
f06Put('node_modules/entry/main.cjs',"let n=10; module.exports={next:()=>++n};");
assert.deepEqual(await f07Answer("import value from 'entry'; const other=require('entry'); globalThis.answer=[value===other,value.next(),other.next()]"),[true,11,12]);
f06Put('node_modules/entry/package.json',JSON.stringify({module:'./fallback.js'}));
f06Put('node_modules/entry/fallback.js',"export default 'module-only'");
for(const platform of ['browser','node']) assert.equal(await f07Answer(source,{platform}),'module-only');
f06Put('node_modules/entry/package.json',JSON.stringify({main:'./legacy.cjs'}));
f06Put('node_modules/entry/legacy.cjs',"module.exports='main-only'");
assert.equal(await f07Answer(source),'main-only');
// Every caller-listed field is consulted in order, not only the first one.
assert.equal(await f07Answer(source,{mainFields:['module','main']}),'main-only');
f06Put('node_modules/remap/package.json',JSON.stringify({main:'./index.js',browser:{'./dep.js':'./replacement.js','disabled':false}}));
f06Put('node_modules/remap/index.js',"import a from './dep.js'; import * as b from 'disabled'; export default [a,b.visible]");
f06Put('node_modules/remap/dep.js',"export default 'original'");
f06Put('node_modules/remap/replacement.js',"export default 'replacement'");
f06Put('node_modules/disabled/index.js',"export const visible=1");
assert.deepEqual(await f07Answer("import x from 'remap';globalThis.answer=x"),['replacement',undefined]);
assert.deepEqual(await f07Answer("import x from 'remap';globalThis.answer=x",{platform:'node'}),['original',1]);
''')


def test_alias_search_paths_and_symlink_identity():
    f07_project({
        'root.js': "export default 'root';", 'deep/child.js':"export default 'longest';",
        'sub/root.js': "export default 'wrong';",
        'sub/entry.js': "import a from 'old'; import b from 'old/deep/child'; export default [a,b]",
        'node_modules/local/index.js':"export default 'local';",
        'extra/local/index.js':"export default 'wrong';", 'extra/remote/index.js':"export default 'extra';",
        'unrelated-search/other/index.js':"export default 'wrong';",
        'identity.js':"globalThis.loads=(globalThis.loads||0)+1;export default {load:globalThis.loads};",
    }, r'''
const alias={old:'./root.js','old/deep':'./deep'};
assert.deepEqual(await f07Answer("import x from './sub/entry.js';globalThis.answer=x",{alias}),['root','longest']);
// The longest alias wins regardless of the order in which aliases are declared.
assert.deepEqual(await f07Answer("import x from './sub/entry.js';globalThis.answer=x",
 {alias:{'old/deep':'./deep',old:'./root.js'}}),['root','longest']);
f06Put('node_modules/older/index.js',"export default 'boundary'");
assert.equal(await f07Answer("import x from 'older';globalThis.answer=x",{alias}),'boundary');
assert.equal(await f07Answer("import x from 'old';globalThis.answer=x",{alias:{old:'./root.js'},external:['old']}),'root');
const external=await f07Build("import value from 'old/sub';globalThis.answer=value",{alias:{old:'new'},external:['new']});
const calls=[];
assert.equal(f07Scope(external,{require:name=>{calls.push(name);return 42;}}).answer,42);
assert.deepEqual(calls,['new/sub']);
assert.deepEqual(await f07Answer("import a from 'local';import b from 'remote';globalThis.answer=[a,b]",{nodePaths:[path.join(project,'unrelated-search'),path.join(project,'extra')]}),['local','extra']);
fs.symlinkSync('identity.js',path.join(project,'one.js'));fs.symlinkSync('identity.js',path.join(project,'two.js'));
const source="import a from './one.js';import b from './two.js';globalThis.answer=[a===b,loads]";
assert.deepEqual(await f07Answer(source),[true,1]);
assert.deepEqual(await f07Answer(source,{preserveSymlinks:true}),[false,2]);
''')


def test_project_base_and_path_mappings():
    f07_project({}, r'''
f06Put('config/tsconfig.json',JSON.stringify({compilerOptions:{baseUrl:'./base',paths:{
 'key':['exact.js'],'*':['broad/*.js'],'lib/*':['missing/*.js','mapped/*.js'],
 'lib/*.longer-tail':['suffix/*.js'],'lib/deep/*':['deep/*.js']}}}));
for(const [name,value] of [['exact','exact'],['broad/key','wrong'],['mapped/x','second'],['deep/x','long-prefix'],['suffix/x','long-suffix'],['broad/free','wild'],['fallback','base'],
 ['deep/y.longer-tail','prefix-before-suffix'],['suffix/deep/y','wrong']]) {
 f06Put('config/base/'+name+'.js',`export default '${value}'`);
}
f06Put('node_modules/key/index.js',"export default 'wrong'");
f06Put('node_modules/fallback/index.js',"export default 'wrong'");
f06Put('node_modules/installed/index.js',"export default 'installed'");
const options={tsconfig:'config/tsconfig.json'};
const read=name=>`import x from '${name}';globalThis.answer=x`;
for(const [name,value] of [['key','exact'],['lib/x','second'],['lib/deep/x','long-prefix'],['lib/x.longer-tail','long-suffix'],['free','wild'],['fallback','base'],['installed','installed'],
 ['lib/deep/y.longer-tail','prefix-before-suffix']]) {
 assert.equal(await f07Answer(read(name),options),value);
}
f06Put('config/base/missing/x.js',"export default 'first'");
assert.equal(await f07Answer(read('lib/x'),options),'first');
f06Put('config/tsconfig.json',JSON.stringify({compilerOptions:{paths:{key:['./without-base.js']}}}));
f06Put('config/without-base.js',"export default 'config-relative'");
assert.equal(await f07Answer(read('key'),options),'config-relative');
''')


def test_external_dependencies_and_invalid_settings():
    f07_project({'local.js':"export default 9;",'node_modules/pkg/index.js':"export default 'bundled';"}, r'''
const scenarios=[
 {external:['unused-name','pkg'],specs:['pkg','pkg/sub']},
 {external:['pre*post'],specs:['preMIDpost']},
 {packages:'external',specs:['arbitrary','@scope/name/sub']},
];
for(const settings of scenarios) {
 const {specs,...options}=settings;
 const source=specs.map((s,i)=>`import v${i} from ${JSON.stringify(s)};`).join('')+
  "import local from './local.js';globalThis.answer=[local,"+specs.map((_,i)=>'v'+i).join(',')+"];";
 const calls=[];
 const answer=f07Scope(await f07Build(source,options),{require:name=>{calls.push(name);return 'runtime:'+name;}}).answer;
 assert.deepEqual(plain(answer),[9,...specs.map(s=>'runtime:'+s)]);
 assert.deepEqual(calls,specs);
 const esm=await f07Build(source,{...options,format:'esm'});
 assert.deepEqual(f07Imports(esm),specs);
}
// A filesystem exclusion refers to the resolved file, including imports whose
// spelling is relative to a different directory. Runtime substitution observes
// the exclusion itself, rather than trusting metadata about it.
f06Put('sub/entry.js',"import value from '../local.js';globalThis.answer=value;");
const fileExternal=await f06Build({entryPoints:['sub/entry.js'],bundle:true,
  format:'cjs',outfile:'external-result.js',external:['./local.js']});
const fileCalls=[];
assert.equal(f07Scope(fileExternal,{require(name) {
  fileCalls.push(require('node:module').createRequire(path.join(project,'external-result.js')).resolve(name)); return 'runtime-local';
}}).answer,'runtime-local');
assert.deepEqual(fileCalls,[path.join(project,'local.js')]);
// The unmatched dependency is actually bundled under the same wildcard setting.
assert.equal(await f07Answer("import x from 'pkg';globalThis.answer=x",{external:['pre*post']}),'bundled');
// A wildcard pattern needs both its prefix and its suffix, matched without overlap.
for(const name of ['premature','overpost']) f06Put(`node_modules/${name}/index.js`,`export default 'bundled-${name}'`);
for(const name of ['premature','overpost']) {
 assert.equal(await f07Answer(`import x from '${name}';globalThis.answer=x`,{external:['pre*post']}),'bundled-'+name);
}
f06Put('node_modules/prep/index.js',"export default 'bundled-prep'");
assert.equal(await f07Answer("import x from 'prep';globalThis.answer=x",{external:['pre*rep']}),'bundled-prep');
// Excluding a package excludes its subpaths, not other packages sharing its name prefix.
f06Put('node_modules/pkgextra/index.js',"export default 'prefix-sibling'");
assert.equal(await f07Answer("import x from 'pkgextra';globalThis.answer=x",{external:['pkg']}),'prefix-sibling');
await rejected(()=>f07Build('globalThis.answer=1',{bundle:false,external:['pkg']}));
await rejected(()=>f07Build('globalThis.answer=1',{bundle:false,alias:{a:'b'}}));
await rejected(()=>f07Build('globalThis.answer=1',{external:['a*b*c']}));
''')


def test_pnp_zip_virtual_and_dependency_permissions():
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as package:
        package.writestr('node_modules/dep/index.js', "export default 'zip-version';")
    f07_project({'cache/dep.zip':archive.getvalue()}, r'''
const record=(location,deps)=>({packageLocation:location,packageDependencies:deps,linkType:'HARD'});
const metadata={enableTopLevelFallback:false,packageRegistryData:[
 [null,[[null,record('./',[['app','virtual:one'],['dep','npm:root']])]]],
 ['app',[['virtual:one',record('./__virtual__/app/0/packages/app/',[['dep','npm:zip']])]]],
 ['dep',[
  ['npm:root',record('./packages/root-dep/',[])],
  ['npm:zip',record('./cache/dep.zip/node_modules/dep/',[])]
 ]]
]};
f06Put('.pnp.data.json',JSON.stringify(metadata));
f06Put('packages/root-dep/index.js',"export default 'root-version'");
f06Put('packages/app/index.js',"import x from 'dep';export default x");
f06Put('node_modules/forbidden/index.js',"export default 'physically-present'");
assert.deepEqual(await f07Answer("import root from 'dep';import nested from 'app';globalThis.answer=[root,nested]"),['root-version','zip-version']);
await rejected(()=>f07Build("import x from 'forbidden';globalThis.answer=x"));
''')


def test_runtime_selected_dependencies():
    f07_project({
        'items/alpha.js':"export default 'alpha';",'items/nested/beta.js':"export default 'nested';",
        'items/value.cjs':"module.exports='common';",
    }, r'''
for(const expression of ["'./items/'+name+'.js'","`./items/${name}.js`"]) {
 const r=await f07Build(`globalThis.pick=async name=>(await import(${expression})).default`);
 const scope=f07Scope(r);
 assert.equal(await scope.pick('alpha'),'alpha');assert.equal(await scope.pick('nested/beta'),'nested');
 let failure;try {await scope.pick('absent');}catch(e){failure=e;}
 assert.ok(failure && typeof failure.message==='string');
}
const common=await f07Build("globalThis.pick=name=>require('./items/'+name+'.cjs')");
const commonScope=f07Scope(common);
assert.equal(commonScope.pick('value'),'common');
assert.throws(()=>commonScope.pick('absent'),e=>e && typeof e.message==='string');
const dynamic=await f07Build("globalThis.pick=name=>require(name)");
const calls=[];const scope=f07Scope(dynamic,{require:name=>{calls.push(name);return 'runtime-value';}});
assert.equal(scope.pick('runtime-only'),'runtime-value');assert.deepEqual(calls,['runtime-only']);
const esm=await f07Build("export const pick=name=>import(name)",{format:'esm'});
const module=await f07ESM(esm);
assert.equal((await module.pick('data:text/javascript,export default 67')).default,67);
''')


def test_invalid_graphs_and_phased_imports():
    f07_project({'dep.js':'export const present=1;','async.js':'await Promise.resolve();export const value=1;',
        'through.js':"export {value} from './async.js';",'sync.js':"export {present} from './dep.js';"}, r'''
const unresolved=await rejected(()=>f07Build("import './unavailable.js'"));
assert.ok(unresolved.errors.some(d=>d.location && d.location.file==='entry.js' && d.text.includes('./unavailable.js')));
const missing=await rejected(()=>f07Build("import {absent} from './dep.js';globalThis.answer=absent"));
assert.ok(missing.errors.some(d=>d.location && d.location.file==='entry.js' && d.text.includes('absent')));
await rejected(()=>f07Build("globalThis.answer=require('./async.js')"));
// The refusal covers the dependency graph, not only a directly asynchronous module;
// the same importer may still load a graph without asynchronous evaluation.
await rejected(()=>f07Build("await 0;globalThis.answer=require('./through.js')",{format:'esm'}));
compatible(f07Code(await f07Build("await 0;globalThis.answer=require('./sync.js')",{format:'esm'})),'latest','module');
assert.equal((await f07Answer("globalThis.answer=require('./sync.js').present")),1);
// With ESM output the refusal is conditional: a synchronous importer without an
// asynchronous ESM import dependency may still load the dependency through CommonJS.
for(const source of ["globalThis.answer=require('./async.js')",
  "import './dep.js';globalThis.answer=require('./async.js')"]) {
 const accepted=await f07Build(source,{format:'esm'});
 compatible(f07Code(accepted),'latest','module');
}
// The baseline's require-specific check is reliable when the importer is async.
await rejected(()=>f07Build("await 0;globalThis.answer=require('./async.js')",{format:'esm'}));
await rejected(()=>f07Build("import './async.js';globalThis.answer=require('./async.js')",{format:'esm'}));
for(const [phase,source] of [
 ['source',"import source item from './dep.js';globalThis.answer=item;"],
 ['defer',"import defer * as item from './dep.js';globalThis.answer=item;"],
]) {
 const external=await f07Build(source,{format:'esm',external:['./dep.js']});
 f07Phase(external,phase,'./dep.js');
 await rejected(()=>f07Build(source,{format:'esm'}));
 for(const format of ['cjs','iife']) await rejected(()=>f07Build(source,{format,external:['./dep.js']}));
}
''')


def test_full_build_module_scaling():
    # Original Linux image observations of the median ratio: 8.39x at 200/2000 modules
    # (planning run). Hardening, this configuration (1000/10000, warm-up, 5 alternating
    # samples) repeated 12 times inside one process: 8.63x-13.79x, median 10.99x, so
    # at least 3.6x reserve below the PRD bound of 50x.
    # The test enforces the PRD bound, not an algorithm class: a mutant with one light
    # quadratic pass over the module graph measured about 34x and PASSES; the same pass
    # with a 5x larger constant measured 59.8x and fails.
    # Only the in-run ratio is asserted, never an absolute duration.
    # The PRD states only a relative bound, so the subprocess limit is generous: a linear but slow
    # bundler must not be failed by the harness clock (11 builds, five of 10,000 modules).
    measurement = f02_assert_completed(f07_execute({}, r'''
// Sizes large enough that per-build fixed costs do not hide superlinear graph work.
const sizes=[1000,10000];
for(const count of sizes) {
 for(let i=0;i<count;i++) f06Put(`n${count}/m${i}.js`,`globalThis.effects[${String(i).padStart(6)}]=${String(i).padStart(6)}*3+1;`);
 f06Put(`n${count}/entry.js`,Array.from({length:count},(_,i)=>`import './m${i}.js';`).join('\n'));
}
// Untimed warm-up so service start-up is not attributed to the first measured sample.
await f06Build({entryPoints:[`n${sizes[0]}/entry.js`],bundle:true,format:'iife'});
const samples=new Map(sizes.map(n=>[n,[]]));
for(let repeat=0;repeat<5;repeat++) {
 for(const count of repeat%2 ? [...sizes].reverse():sizes) {
  const start=performance.now();
  const r=await f06Build({entryPoints:[`n${count}/entry.js`],bundle:true,format:'iife'});
  const elapsed=performance.now()-start;
  assert.equal(r.outputFiles.length,1);
  const effects=execute(f07Code(r),{effects:[]}).effects;
  assert.equal(effects.length,count);
  for(let i=0;i<count;i++) assert.equal(effects[i],i*3+1);
  samples.get(count).push(elapsed);
  process.stderr.write(`scaling sample: ${count} modules ${elapsed.toFixed(1)} ms\n`);
 }
}
const median=values=>[...values].sort((a,b)=>a-b)[2];
const small=median(samples.get(sizes[0])),large=median(samples.get(sizes[1]));
console.log(JSON.stringify({small,large,ratio:large/small}));
assert.ok(large/small<50,`Tenfold module count exceeded the growth bound: ${large/small}`);
''', timeout=1200.0))

    print(json.dumps(measurement, sort_keys=True))
