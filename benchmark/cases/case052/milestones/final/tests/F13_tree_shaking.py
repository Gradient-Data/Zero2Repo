# feature: F13
"""Tree shaking, package declarations, pure operations and JSX effects."""

from F13_helpers import f13_project


def test_f13_t01_defaults_overrides_and_live_exports():
    f13_project({}, r'''
const source=`
const unusedValue='unused-declaration';
function unusedFunction() { return 'unused-function-body'; }
const live=21;
function usedFunction() { return live*2; }
mark('reachable-effect');
globalThis.answer=usedFunction();`;
const markers=['unused-declaration','unused-function-body'];
// These arms isolate format defaults and each explicit override, without
// enabling syntax minification as a second route to dead-code removal.
for (const [options,enabled] of [
 [{},false], [{format:'cjs'},false], [{format:'esm'},false],
 [{treeShaking:true},true], [{treeShaking:false},false],
 [{format:'iife'},true], [{format:'iife',treeShaking:false},false],
]) {
 const {code}=await api.transform(source,options);
 f13Markers(code,enabled?markers:[],enabled?[]:markers);
 const effects=[];
 const scope=await f13Scope(code,options.format,{mark:value=>effects.push(value)});
 assert.equal(scope.answer,42);
 assert.deepEqual(effects,['reachable-effect']);
}
// A build without bundling is also single-source output: same defaults.
f06Put('plain.js',source);
for (const [options,enabled] of [[{},false],[{format:'cjs'},false],
 [{format:'iife'},true],[{treeShaking:true},true]]) {
 const result=await f06Build({entryPoints:['plain.js'],outfile:'out/plain.js',...options});
 assert.equal(result.outputFiles.length,1);
 const code=result.outputFiles[0].text;
 f13Markers(code,enabled?markers:[],enabled?[]:markers);
 const effects=[];
 const scope=await f13Scope(code,options.format,{mark:value=>effects.push(value)});
 assert.equal(scope.answer,42);
 assert.deepEqual(effects,['reachable-effect']);
}
f06Put('dep.js',`export const unusedExport='unused-export';
 export function unusedFunction() { return 'unused-export-function'; }
 export const live=21;
 export function twice() { return live*2; }
 mark('dependency-effect');`);
const entry=`import {twice} from './dep.js';
 const unused='unused-entry-local';
 export const answer=twice();
 export function retained() { return 'entry-export-body'; }
 mark('entry-effect');`;
const bundleMarkers=['unused-export','unused-export-function','unused-entry-local'];
for (const [options,enabled] of [[{},true],[{treeShaking:false},false],
 [{treeShaking:true},true]]) {
 const result=await f07Build(entry,options);
 f13Markers(f07Code(result),enabled?bundleMarkers:[],enabled?[]:bundleMarkers);
 const effects=[];
 const scope=f07Scope(result,{mark:value=>effects.push(value)});
 assert.equal(scope.module.exports.answer,42);
 assert.equal(scope.module.exports.retained(),'entry-export-body');
 assert.deepEqual(effects,['dependency-effect','entry-effect']);
}
''')


def test_f13_t02_package_side_effect_lists_and_wildcards():
    f13_project({}, r'''
const modules=[
 'root.js','nested/root.js','top.keep.js','nested/deep.keep.js',
 'one/direct.js','one/deeper/indirect.js',
 'tree/leaf.js','tree/a/leaf.js','tree/a/b/leaf.js',
 'elsewhere/leaf.js','unlisted.js',
 'bare.js','deep/er/bare.js','deep/xbare.js',
];
for (const name of modules) f06Put('node_modules/effects/'+name,
 `mark(${JSON.stringify('effect:'+name)});`);
f06Put('node_modules/effects/used.js',
 `mark('used-module'); export const value=73;`);
const entry=modules.map(name=>`import 'effects/${name}';`).join('\n')+
 `\nimport {value} from 'effects/used.js'; globalThis.answer=value;`;
const listed=['root.js','top.keep.js','nested/deep.keep.js','one/direct.js',
 'tree/leaf.js','tree/a/leaf.js','tree/a/b/leaf.js','bare.js','deep/er/bare.js'];
for (const [sideEffects,kept] of [
 [true,modules],
 [false,[]],
 [['./root.js','*.keep.js','./one/*.js','./tree/**/leaf.js','bare.js'],listed],
]) {
 f06Put('node_modules/effects/package.json',JSON.stringify({sideEffects}));
 const result=await f07Build(entry);
 const effects=[];
 const scope=f07Scope(result,{mark:value=>effects.push(value)});
 assert.equal(scope.answer,73);
 assert.deepEqual(effects.slice().sort(),[...kept.map(n=>'effect:'+n),'used-module'].sort());
 f13Markers(f07Code(result),modules.filter(n=>!kept.includes(n)).map(n=>'effect:'+n),
   [...kept.map(n=>'effect:'+n),'used-module']);
}
''')


def test_f13_t03_pure_calls_constructions_arguments_and_used_results():
    f13_project({}, r'''
const source=`
/* @__PURE__ */ PureCall('discard-call',mark('call-arg-1'),mark('call-arg-2'));
/* @__PURE__ */ new PureCtor('discard-new',mark('new-arg'));
Tools.selected('discard-designated',mark('designated-arg'));
Other.pure('discard-second',mark('second-arg'));
Tools.ordinary('ordinary',mark('ordinary-arg'));
globalThis.answer=[Tools.selected('used-designated',mark('used-arg')),
 /* @__PURE__ */ PureCall('used-call'),
 (/* @__PURE__ */ new PureCtor('used-new')).value];`;
const removed=['discard-call','discard-new','discard-designated','discard-second'];
// Every caller-designated callee counts, not only the first one supplied.
const pureOptions={minifySyntax:true,pure:['Tools.selected','Other.pure']};
for (const [options,pruned] of [[{},false],[pureOptions,true]]) {
 const {code}=await api.transform(source,options);
 f13Markers(code,pruned?removed:[],pruned?[]:removed);
 const effects=[];
 function called(name,args) {effects.push(name+':'+args[0]);return args[0];}
 const scope=execute(code,{
  mark:value=>{effects.push(value);return value;},
  PureCall:(...args)=>called('call',args),
  PureCtor:function(...args) {this.value=called('new',args);},
  Tools:{selected:(...args)=>called('selected',args),
         ordinary:(...args)=>called('ordinary',args)},
  Other:{pure:(...args)=>called('other',args)},
 });
 const expected=['call-arg-1','call-arg-2',...pruned?[]:['call:discard-call'],
  'new-arg',...pruned?[]:['new:discard-new'],
  'designated-arg',...pruned?[]:['selected:discard-designated'],
  'second-arg',...pruned?[]:['other:discard-second'],
  'ordinary-arg','ordinary:ordinary','used-arg','selected:used-designated',
  'call:used-call','new:used-new'];
 assert.deepEqual(effects,expected);
 assert.deepEqual(plain(scope.answer),['used-designated','used-call','used-new']);
}
''')


def test_f13_t04_ignore_annotations_preserves_effects_and_safe_removal():
    f13_project({}, r'''
f06Put('node_modules/declared/package.json',JSON.stringify({sideEffects:false,main:'index.js'}));
f06Put('node_modules/declared/index.js',`mark('package-effect');`);
const entry=`import 'declared';
 const unused='safe-unused-declaration';
 function unusedFunction() { return 'safe-unused-function'; }
 /* @__PURE__ */ marked(mark('argument'));
 /* @__PURE__ */ new MarkedCtor();
 <ignored-element/>;
 globalThis.answer=91;`;
for (const ignoreAnnotations of [false,true]) {
 const result=await f07Build(entry,{loader:{'.js':'jsx'},
  stdin:{contents:entry,loader:'jsx',resolveDir:project,sourcefile:'entry.jsx'},
  minifySyntax:true,ignoreAnnotations});
 f13Markers(f07Code(result),['safe-unused-declaration','safe-unused-function']);
 const effects=[];
 const scope=f07Scope(result,{
  mark:value=>{effects.push(value);return value;},
  marked:()=>effects.push('annotated-call'),
  MarkedCtor:function() {effects.push('annotated-construction');},
  React:{createElement:()=>effects.push('jsx-creation')},
 });
 assert.equal(scope.answer,91);
 assert.deepEqual(effects,ignoreAnnotations?
  ['package-effect','argument','annotated-call','annotated-construction','jsx-creation']:
  ['argument']);
 f13Markers(f07Code(result),ignoreAnnotations?[]:['package-effect','ignored-element'],
  ignoreAnnotations?['package-effect','ignored-element']:[]);
}
''')


def test_f13_t05_jsx_creation_and_component_argument_effects():
    f13_project({}, r'''
const source=`
<components.Tag value={mark('attribute')}>{mark('child')}</components.Tag>;
<discarded-element/>;
globalThis.answer=<retained-element value={mark('used-attribute')}>{mark('used-child')}</retained-element>;`;
// No minification is the live baseline; the explicit side-effect choice
// changes only that choice relative to the default minifying arm.
for (const [options,pruned] of [
 [{},false], [{minifySyntax:true},true],
 [{minifySyntax:true,jsxSideEffects:true},false],
]) {
 const {code}=await api.transform(source,{loader:'jsx',...options});
 f13Markers(code,pruned?['discarded-element']:[],pruned?[]:['discarded-element']);
 const effects=[];
 const scope=f04Classic(code,{
  components:{get Tag() {effects.push('component');return 'chosen-component';}},
  mark:value=>{effects.push(value);return value;},
  React:{createElement:(...args)=>{
   effects.push('create:'+args[0]);return f04Element(...args);
  }},
 });
 assert.deepEqual(effects,['component','attribute','child',
  ...pruned?[]:['create:chosen-component','create:discarded-element'],
  'used-attribute','used-child','create:retained-element']);
 assert.deepEqual(plain(scope.answer),{tag:'retained-element',
  props:{value:'used-attribute'},children:['used-child']});
}
''')
