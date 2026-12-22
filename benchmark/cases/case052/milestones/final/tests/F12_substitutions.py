# feature: F12
"""Compile-time replacements, injected globals, removals and browser mode."""

from F12_helpers import f12_project


def test_f12_t01_definitions_values_shadowing_and_rejections():
    f12_project({}, r'''
const source=`
globalThis.answer=[NUMBER,TEXT,YES,NO,EMPTY,LIST,OBJECT,DIRECT,ALIAS.value,
 config.mode,config.untouched,
 (function(NUMBER,config) { return [NUMBER,config.mode]; })(9,{mode:'local'}),
 app.settings.level,app.settings.other,
 (function(app) { return app.settings.level; })({settings:{level:'local-deep'}})];`;
const define={NUMBER:'-17',TEXT:'"hello"',YES:'true',NO:'false',EMPTY:'null',
 LIST:'[1,"two",false]',OBJECT:'{"nested":{"value":23}}',
 DIRECT:'runtimeValue',ALIAS:'runtime.settings','config.mode':'"compiled"',
 'app.settings.level':'4.5'};
const supplied={NUMBER:999,TEXT:'wrong',YES:false,NO:true,EMPTY:'wrong',
 LIST:[],OBJECT:{},DIRECT:'wrong',runtimeValue:'direct',ALIAS:{value:-1},runtime:{settings:{value:88}},
 config:{mode:'runtime',untouched:'available'},
 app:{settings:{level:'runtime-deep',other:'kept-deep'}}};
const expected=[-17,'hello',true,false,null,[1,'two',false],
 {nested:{value:23}},'direct',88,'compiled','available',[9,'local'],
 4.5,'kept-deep','local-deep'];
const transformed=await api.transform(source,{define,logLevel:'silent'});
assert.deepEqual(plain(execute(transformed.code,supplied).answer),expected);
assert.deepEqual(await f07Answer(source,{define},supplied),expected);
// Invalid targets and executable expressions are configuration failures,
// even when the source does not reference the designated name.
for (const invalid of [
 {'bad-name':'0'}, {'config..mode':'0'},
 {NUMBER:'1+2'}, {NUMBER:'factory()'}, {NUMBER:'x => x'},
]) {
 await rejected(()=>api.transform('globalThis.answer=1',{define:invalid,logLevel:'silent'}));
 await rejected(()=>f07Build('globalThis.answer=1',{define:invalid}));
}
''')


def test_f12_t02_injected_globals_shadowing_and_side_effect_annotations():
    f12_project({}, r'''
// Each listed module provides globals, not only the first one.
const inject=[path.join(project,'provider.js'),path.join(project,'second.js')];
const moduleSource=annotation=>`
globalThis.effects.push('module');
export const PROVIDED=31;
const dotted=47;
export {dotted as 'host.tools.value'};
export const UNUSED=${annotation}globalThis.record('initializer');`;
const source=`globalThis.answer=[PROVIDED,host.tools.value,
 (function(PROVIDED,host) { return [PROVIDED,host.tools.value]; })(3,{tools:{value:5}}),SECOND];`;
const expected=[31,47,[3,5],59];
async function observe(entry) {
 const result=await f07Build(entry,{inject});
 const effects=[];
 const scope=f07Scope(result,{effects,record:value=>{effects.push(value);return value;},
   PROVIDED:-1,host:{tools:{value:-2}},SECOND:-3});
 return {answer:plain(scope.answer),effects};
}
f06Put('package.json',JSON.stringify({sideEffects:true}));
f06Put('second.js','export const SECOND=59;');
f06Put('provider.js',moduleSource(''));
assert.deepEqual(await observe(source),{answer:expected,effects:['module','initializer']});
// Only the call annotation changes; the unannotated call above is live.
f06Put('provider.js',moduleSource('/* @__PURE__ */'));
assert.deepEqual(await observe(source),{answer:expected,effects:['module']});
// Only the package declaration changes between these two unused-module arms.
f06Put('provider.js',moduleSource(''));
assert.deepEqual(await observe('globalThis.answer=123'),
 {answer:123,effects:['module','initializer']});
f06Put('package.json',JSON.stringify({sideEffects:false}));
assert.deepEqual(await observe('globalThis.answer=123'),{answer:123,effects:[]});
// A removable module still supplies exports that the entry actually needs.
assert.deepEqual((await observe(source)).answer,expected);
''')


def test_f12_t03_independent_debugger_console_and_label_removal():
    f12_project({}, r'''
const source=`
debugger;
function retained() { debugger; }
retained();
console.log(mark('argument-log'));
console.warn(mark('argument-warn'));
REMOVE: { mark('removed'); debugger; }
OMIT: mark('omitted');
KEEP: mark('kept');
globalThis.answer='retained';`;
const baseline=['argument-log','call-log','argument-warn','call-warn','removed','omitted','kept'];
const cases=[
 {options:{},debuggers:3,effects:baseline},
 {options:{drop:['debugger']},debuggers:0,effects:baseline},
 {options:{drop:['console']},debuggers:3,effects:['removed','omitted','kept']},
 // Both removals together: every listed kind applies, not only the first.
 {options:{drop:['console','debugger']},debuggers:0,effects:['removed','omitted','kept']},
 {options:{dropLabels:['REMOVE','OMIT']},debuggers:2,
  effects:['argument-log','call-log','argument-warn','call-warn','kept']},
];
for (const {options,debuggers,effects:expected} of cases) {
 const result=await api.transform(source,{...options,logLevel:'silent'});
 assert.equal(f12DebuggerCount(result.code),debuggers);
 const effects=[];
 const scope=execute(result.code,{
  mark:value=>{effects.push(value);return value;},
  console:{log:()=>{effects.push('call-log');return 'logged';},
           warn:()=>{effects.push('call-warn');return 'warned';}},
 });
 assert.deepEqual(effects,expected);
 assert.ok(Object.hasOwn(scope,'answer'),'The retained assignment must execute');
 assert.equal(scope.answer,'retained');
}
''')


def test_f12_t04_browser_environment_mode_and_precedence():
    f12_project({}, r'''
const source='globalThis.answer=process.env.NODE_ENV';
const all={minifyWhitespace:true,minifyIdentifiers:true,minifySyntax:true};
const supplied={process:{env:{NODE_ENV:'runtime-mode'}}};
assert.equal(await f07Answer(source,{},supplied),'development');
assert.equal(await f07Answer(source,all,supplied),'production');
// Each dimension is necessary; no Cartesian product of unrelated settings.
for (const dimension of Object.keys(all)) {
 assert.equal(await f07Answer(source,{...all,[dimension]:false},supplied),'development');
}
for (const [define,expected] of [
 [{'process.env.NODE_ENV':'"explicit-leaf"'},'explicit-leaf'],
 [{process:'{"env":{"NODE_ENV":"explicit-root"}}'},'explicit-root'],
]) {
 assert.equal(await f07Answer(source,{...all,define},supplied),expected);
}
assert.equal(await f07Answer(`const process={env:{NODE_ENV:'bound'}};
 globalThis.answer=process.env.NODE_ENV`,all,supplied),'bound');
assert.deepEqual(await f07Answer(`globalThis.answer=[process.env.NODE_ENV,
 (function(process){return process.env.NODE_ENV})({env:{NODE_ENV:'local'}})];`,all,supplied),
 ['production','local']);
for (const platform of ['node','neutral']) {
 assert.equal(await f07Answer(source,{...all,platform},supplied),'runtime-mode');
}
''')
