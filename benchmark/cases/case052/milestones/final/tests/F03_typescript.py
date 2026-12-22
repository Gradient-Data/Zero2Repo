# feature: F03
"""Acceptance coverage for TypeScript runtime emission and project choices."""

import json

from F03_helpers import F03_FIELD_PROBE, f03_node, f03_project


def test_f03_t01_type_erasure_without_type_checking() -> None:
    f03_node(r'''
const source = `
import type { Missing } from './absent-types';
import { type Other } from './also-absent';
export type { Missing };
interface Shape { value: number }
type Alias<T> = T & Shape;
declare const unavailable: Missing;
declare function neverCalled(x: Other): void;
declare class Ambient { value: number }
declare namespace AmbientSpace { const value: number }
abstract class Base { abstract read(): number; }
class Box<T> extends Base implements Shape {
  readonly value: number;
  private extra?: T;
  constructor(value: number) { super(); this.value = value; }
  read(): number { return this.value; }
}
function identity<T>(value: T): T { return value; }
function twice(x: number): number;
function twice(x: any): any { return x + x; }
const inconsistent: number = 'not a number';
const data = {value: 13} satisfies Shape;
const maybe: Shape | null = data;
const angle = <number>identity(7);
globalThis.answer = [new Box<string>(data.value).read(), maybe!.value,
  (identity(5) as number), angle, twice(4), inconsistent];
`;
for (const method of ['transform', 'transformSync']) {
  const result = await api[method](source, {loader:'ts', format:'cjs', target:'es2020'});
  compatible(result.code, 2020);
  const module={exports:{}};
  const scope=execute(result.code,{module,exports:module.exports});
  assert.deepEqual(plain(scope.answer),[13,13,5,7,8,'not a number']);
}
''')


def test_f03_t02_runtime_typescript_constructs() -> None:
    f03_node(r'''
const source = `
import dependency = require('./runtime-dependency');
namespace Store {
  export enum Code { First, Next, Explicit=8, Following, Text='text', Negative=-2.5, AfterNegative }
  export namespace Inner { export const offset=6; }
}
namespace Store { export const merged=4; }
import Alias = Store.Inner;
class Record { constructor(public name: string, private amount: number) {}
  read() { return this.name + ':' + this.amount; } }
const record=new Record(dependency.name,dependency.amount);
const output={values:[Store.Code.First,Store.Code.Next,Store.Code.Explicit,
  Store.Code.Following,Store.Code.Text,Store.Code.Negative,Store.Code.AfterNegative],
  reverse:[Store.Code[0],Store.Code[9],Store.Code[-1.5]],
  nested:Alias.offset,merged:Store.merged,name:record.name,read:record.read()};
export = output;
`;
const {code}=await api.transform(source,{loader:'ts',format:'cjs',target:'es2020'});
compatible(code,2020);
for (const input of [{name:'alpha',amount:3},{name:'beta',amount:11}]) {
  const module={exports:{}}, calls=[];
  execute(code,{module,exports:module.exports,require(name) {
    calls.push(name); return input;
  }});
  assert.deepEqual(calls,['./runtime-dependency']);
  assert.deepEqual(plain(module.exports),{values:[0,1,8,9,'text',-2.5,-1.5],
    reverse:['First','Following','AfterNegative'],nested:6,merged:4,name:input.name,
    read:input.name+':'+input.amount});
}
''')


def test_f03_t03_legacy_decorators() -> None:
    f03_node(r'''
const source = `
const events=[], members=[], parameters=[], classes=[];
let original;
function member(label) { return (target,key,descriptor) => {
  events.push([key,label]); members.push({target,key,descriptor});
  if (descriptor && descriptor.value) {
    const previous=descriptor.value;
    descriptor.value=function(...args) { return previous.apply(this,args)+label; };
    return descriptor;
  }
}; }
function parameter(target,key,index) { parameters.push({target,key,index}); }
function record(label) { return target => { classes.push([label,target]); return target; }; }
function replace(target) { original=target; return class extends target { replacement=23; }; }
@replace @record('outer') @record('inner')
class Example {
  @member('field') field: number=5;
  constructor(@parameter public amount: number) {}
  @member('outer') @member('inner')
  method(@parameter first: number, @parameter second: number) { return ''+(this.amount+first+second); }
  @member('getter') get value() { return this.amount*2; }
  @member('setter') set writable(value: number) { this.amount=value; }
  @member('static') static run() { return 's'; }
}
const item=new Example(4);
const before=[item.method(2,3),item.value,item.field,item.replacement,Example.run()];
item.writable=7;
globalThis.answer={before,after:item.value,
  methodOrder:events.filter(x=>x[0]==='method').map(x=>x[1]),
  classOrder:classes.map(x=>x[0]),classTargets:classes.every(x=>x[1]===original),
  memberTargets:members.map(x=>[x.key,x.target===(x.key==='run'?original:original.prototype),
    ...(x.key==='field'?[]:[[typeof x.descriptor.value,typeof x.descriptor.get,typeof x.descriptor.set]])]),
  parameters:parameters.map(x=>[x.key===undefined?'constructor':x.key,x.index,
    x.target===(x.key===undefined?original:original.prototype)])};
`;
let metadataCalls=0;
// A real runtime metadata hook must remain untouched by type-erasing conversion.
const runtimeReflect=Object.create(Reflect);
runtimeReflect.metadata=()=>{metadataCalls++; return ()=>{};};
const {scope}=await f03Transform(source,{tsconfigRaw:{compilerOptions:{
  experimentalDecorators:true}}},{Reflect:runtimeReflect});
const answer=plain(scope.answer);
assert.deepEqual(answer.before,['9innerouter',8,5,23,'sstatic']);
assert.equal(answer.after,14);
assert.deepEqual(answer.methodOrder,['inner','outer']);
assert.deepEqual(answer.classOrder,['inner','outer']);
assert.equal(answer.classTargets,true);
assert.deepEqual(answer.memberTargets.map(x=>JSON.stringify(x)).sort(),[
  ['field',true],['method',true,['function','undefined','undefined']],
  ['method',true,['function','undefined','undefined']],
  ['value',true,['undefined','function','undefined']],
  ['writable',true,['undefined','undefined','function']],
  ['run',true,['function','undefined','undefined']]].map(x=>JSON.stringify(x)).sort());
assert.deepEqual(answer.parameters.sort(),[
  ['constructor',0,true],['method',0,true],['method',1,true]].sort());
assert.equal(metadataCalls,0);
''')


def test_f03_t04_javascript_decorators() -> None:
    f03_node(r'''
const source = `
const contexts=[], applied=[], initialized=[];
function decorate(label) { return (value,context) => {
  const {kind,name,static:isStatic,private:isPrivate}=context;
  contexts.push(kind==='class'?[label,kind,name]:[label,kind,name,isStatic,isPrivate]); applied.push(label);
  context.addInitializer(function() { initialized.push([label,this]); });
  if(kind==='class') return class extends value { replacement=31; };
  if(kind==='method') return function(...args) { return value.apply(this,args)+label; };
  if(kind==='getter') return function() { return value.call(this)+10; };
  if(kind==='setter') return function(x) { return value.call(this,x*3); };
  if(kind==='field') return function(x) { return x+5; };
  if(kind==='accessor') return {init(x){return x+2;},get(){return value.get.call(this)*2;},
    set(x){value.set.call(this,x+1);}};
}; }
@decorate('class')
class Example {
  @decorate('outer') @decorate('inner') method() { return 'm'; }
  @decorate('field') field=4;
  @decorate('get') get value() { return this.field; }
  @decorate('set') set value(x) { this.field=x; }
  @decorate('access') accessor stored=6;
  @decorate('static') static run() { return 's'; }
  @decorate('private') #hidden() { return 'h'; }
  read() { return this.#hidden(); }
}
const first=new Example(),second=new Example();
const before=[first.method(),first.field,first.value,first.stored,first.replacement,
  Example.run(),first.read()];
first.value=7; first.stored=10;
globalThis.answer={before,after:[first.field,first.value,first.stored],
  untouched:[second.field,second.stored],contexts,
  methodOrder:applied.filter(x=>x==='inner'||x==='outer'),
  initializers:initialized.map(([label,receiver])=>[label,
    receiver===Example?'class':receiver===first?'first':receiver===second?'second':'wrong'])};
`;
const {scope}=await f03Transform(source);
const answer=plain(scope.answer);
assert.deepEqual(answer.before,['minnerouter',9,19,16,31,'sstatic','hprivate']);
assert.deepEqual(answer.after,[21,31,22]);
assert.deepEqual(answer.untouched,[9,16]);
assert.deepEqual(answer.methodOrder,['inner','outer']);
const expectedContexts=[['class','class','Example'],
 ['outer','method','method',false,false],['inner','method','method',false,false],
 ['field','field','field',false,false],['get','getter','value',false,false],
 ['set','setter','value',false,false],['access','accessor','stored',false,false],
 ['static','method','run',true,false],['private','method','#hidden',false,true]];
assert.deepEqual(answer.contexts.sort((a,b)=>a[0].localeCompare(b[0])),
 expectedContexts.sort((a,b)=>a[0].localeCompare(b[0])));
const expectedInitializers=[['class','class'],['static','class']];
for(const receiver of ['first','second'])
 for(const label of ['outer','inner','field','get','set','access','private'])
   expectedInitializers.push([label,receiver]);
assert.deepEqual(answer.initializers.sort(),expectedInitializers.sort());
const error=await rejected(()=>api.transform(
 'function dec() {} class C { method(@dec value: number) {} }',{loader:'ts'}));
assert.ok(error.errors.length>0);
''')


def test_f03_t05_project_selection_and_inheritance() -> None:
    config = lambda **choices: json.dumps({"compilerOptions": choices})
    files = {
        "tsconfig.json": config(useDefineForClassFields=False, strict=True),
        "outer.ts": F03_FIELD_PROBE,
        "near/tsconfig.json": "{}", "near/deep/input.ts": F03_FIELD_PROBE,
        "dual/tsconfig.json": config(useDefineForClassFields=True),
        "dual/jsconfig.json": config(useDefineForClassFields=False),
        "dual/input.ts": F03_FIELD_PROBE,
        "javascript/jsconfig.json": config(useDefineForClassFields=False),
        "javascript/input.ts": F03_FIELD_PROBE,
        "bases/a.json": config(useDefineForClassFields=False, alwaysStrict=True),
        "bases/b.json": config(useDefineForClassFields=True),
        "ordered/tsconfig.json": '{"extends":["../bases/a.json","../bases/b.json"]}',
        "ordered/input.ts": F03_FIELD_PROBE,
        "reversed/tsconfig.json": '{"extends":["../bases/b.json","../bases/a.json"]}',
        "reversed/input.ts": F03_FIELD_PROBE,
        "derived/tsconfig.json": json.dumps({"extends":["../bases/a.json","../bases/b.json"],
                                             "compilerOptions":{"useDefineForClassFields":False,"alwaysStrict":False}}),
        "derived/input.ts": F03_FIELD_PROBE,
        "boundary/tsconfig.json": config(useDefineForClassFields=True),
        "boundary/node_modules/pkg/tsconfig.json": config(useDefineForClassFields=False),
        "boundary/node_modules/pkg/input.ts": F03_FIELD_PROBE,
        "explicit.json": config(useDefineForClassFields=False),
    }
    f03_project(files, r'''
const defined=[[],true,true,17,false], assigned=[[17],false,false,undefined,false];
for (const [entry,expected] of [
 ['outer.ts',[...assigned.slice(0,4),true]],['near/deep/input.ts',defined],
 ['dual/input.ts',defined],['javascript/input.ts',assigned],
 ['ordered/input.ts',[...defined.slice(0,4),true]],['reversed/input.ts',[...assigned.slice(0,4),true]],
 ['derived/input.ts',assigned],['boundary/node_modules/pkg/input.ts',defined]]) {
  const {scope}=await f03Run(entry);
  assert.deepEqual(plain(scope.answer),expected,entry);
}
const explicit=await f03Run('near/deep/input.ts',{tsconfig:'explicit.json'});
assert.deepEqual(plain(explicit.scope.answer),assigned);
const direct=await f03Run('near/deep/input.ts',{tsconfigRaw:{compilerOptions:{
 useDefineForClassFields:false,strict:true}}});
assert.deepEqual(plain(direct.scope.answer),[...assigned.slice(0,4),true]);
// Directly supplied configuration replaces the discovered strict root configuration
// entirely: none of its choices (strictness included) are merged in.
const directOuter=await f03Run('outer.ts',{tsconfigRaw:{compilerOptions:{useDefineForClassFields:true}}});
assert.deepEqual(plain(directOuter.scope.answer),defined);
await rejected(()=>f03Build('near/deep/input.ts',{tsconfig:'explicit.json',
 tsconfigRaw:{compilerOptions:{useDefineForClassFields:true}}}));
''')


def test_f03_t06_configuration_failures_and_warnings() -> None:
    files = {
        "input.ts": F03_FIELD_PROBE,
        "valid.json": "{}", "malformed.json": '{"compilerOptions":',
        "missing-base.json": '{"extends":"./absent-base.json","compilerOptions":{"useDefineForClassFields":false}}',
        "cycle-a.json": '{"extends":"./cycle-b.json","compilerOptions":{"useDefineForClassFields":false}}',
        "cycle-b.json": '{"extends":"./cycle-a.json"}',
    }
    f03_project(files, r'''
const live=await f03Run('input.ts',{tsconfig:'valid.json'});
assert.deepEqual(plain(live.scope.answer),[[],true,true,17,false]);
for(const options of [{tsconfig:'absent.json'},{tsconfig:'malformed.json'},
 {tsconfig:'valid.json',tsconfigRaw:{compilerOptions:{strict:true}}}]) {
 const error=await rejected(()=>f03Build('input.ts',options));
 assert.ok(error.errors.length>0);
}
for (const config of ['missing-base.json','cycle-a.json']) {
 const {result,scope}=await f03Run('input.ts',{tsconfig:config});
 assert.ok(result.warnings.length>0,config);
 assert.deepEqual(plain(scope.answer),[[17],false,false,undefined,false]);
}
''')


def test_f03_t07_project_choices_and_transform_isolation() -> None:
    files = {
        "tsconfig.json": '{"compilerOptions":{"useDefineForClassFields":false,"jsxFactory":"wrong","strict":true}}',
        "inherited.json": '{"compilerOptions":{"useDefineForClassFields":false,"jsxFactory":"wrong"}}',
        "fields.ts": F03_FIELD_PROBE,
        "target-old.json": '{"compilerOptions":{"target":"ES2021"}}',
        "target-new.json": '{"compilerOptions":{"target":"ES2022"}}',
        "target-override.json": '{"compilerOptions":{"target":"ES2021","useDefineForClassFields":true}}',
        "target-unknown.json": '{"compilerOptions":{"target":"UnrecognizedEdition"}}',
        "jsx/tsconfig.json": '{"compilerOptions":{"jsxFactory":"make","jsxFragmentFactory":"group"}}',
        "jsx/input.tsx": "function make(tag,props,...children){return [tag,props,children]} const group='fragment'; globalThis.answer=<><p id={3}/></>;",
        "imports/tsconfig.json": '{"compilerOptions":{"verbatimModuleSyntax":true}}',
        "imports/input.ts": "import type {Gone} from './types'; import {unused} from './value'; globalThis.answer=4;",
    }
    body = "process.chdir(project);\nconst fieldSource=" + json.dumps(F03_FIELD_PROBE) + ";\n"
    body += r'''
const defined=[[],true,true,17,false],assigned=[[17],false,false,undefined,false];
for(const [compilerOptions,expected] of [
 [{},defined],[{useDefineForClassFields:false},assigned],
 [{useDefineForClassFields:true},defined],
 ...['ES3','ES5','ES6',...Array.from({length:12},(_,i)=>'ES'+(2015+i)),'ESNext']
  .map(target=>[{target},target==='ESNext'||Number(target.slice(2))>=2022?defined:assigned]),
 [{target:'ES2021',useDefineForClassFields:true},defined],
 [{target:'ES2022',useDefineForClassFields:false},assigned]]) {
 const {scope}=await f03Transform(fieldSource,{tsconfigRaw:{compilerOptions}});
 assert.deepEqual(plain(scope.answer),expected,JSON.stringify(compilerOptions));
}
for(const [tsconfig,expected] of [['target-old.json',assigned],['target-new.json',defined],
 ['target-override.json',defined]]) {
 const {scope}=await f03Run('fields.ts',{tsconfig});
 assert.deepEqual(plain(scope.answer),expected);
}
const unknownFile=await f03Run('fields.ts',{tsconfig:'target-unknown.json'});
assert.ok(unknownFile.result.warnings.length>0);
assert.deepEqual(plain(unknownFile.scope.answer),defined);
const unknown=await f03Transform(fieldSource,{tsconfigRaw:{compilerOptions:{target:'UnrecognizedEdition'}}});
assert.ok(unknown.result.warnings.length>0);
assert.deepEqual(plain(unknown.scope.answer),defined);
// A project target cannot force an otherwise unavailable ES5 conversion.
const projectTarget=await api.transform('const f=(x:number)=>x+2; globalThis.answer=f(6);',
 {loader:'ts',tsconfigRaw:{compilerOptions:{target:'ES5'}}});
assert.equal(execute(projectTarget.code).answer,8);
const explicitTarget=await api.transform('globalThis.answer=(x:number)=>x+2;',
 {loader:'ts',target:'es5',tsconfigRaw:{compilerOptions:{target:'ES2022'}}});
compatible(explicitTarget.code,5);
assert.equal(execute(explicitTarget.code).answer(6),8);
const projectJSX=await f03Run('jsx/input.tsx');
assert.deepEqual(plain(projectJSX.scope.answer),['fragment',null,[['p',{id:3},[]]]]);
const jsxSource='function make(tag,props,...children){return [tag,props,children]} const group="fragment"; globalThis.answer=<><p id={3}/></>;';
const directJSX=await f03Transform(jsxSource,{loader:'tsx',tsconfigRaw:{
 extends:project+'/inherited.json',compilerOptions:{jsxFactory:'make',jsxFragmentFactory:'group'}}});
assert.deepEqual(plain(directJSX.scope.answer),['fragment',null,[['p',{id:3},[]]]]);
// Transform must neither discover nearby configuration nor follow explicit inheritance.
for(const tsconfigRaw of [undefined,{extends:project+'/inherited.json'},
 {extends:project+'/does-not-exist.json',compilerOptions:{useDefineForClassFields:true}}]) {
 const transformed=await api.transform(fieldSource,{loader:'ts',target:'es2020',
  sourcefile:project+'/fields.ts',...(tsconfigRaw===undefined?{}:{tsconfigRaw})});
 assert.deepEqual(plain(execute(transformed.code).answer),defined);
}
function imports(code) {
 return acorn.parse(code,{ecmaVersion:2022,sourceType:'module'}).body
  .filter(n=>n.type==='ImportDeclaration')
  .map(n=>[n.source.value,n.specifiers.map(s=>s.imported.name).sort()])
  .sort((a,b)=>a[0].localeCompare(b[0]));
}
const importSource=`import type {Gone} from './erased';
import {TypeOnly} from './typed'; import {unused} from './value';
let x:TypeOnly; globalThis.answer=4;`;
for(const [compilerOptions,expected] of [
 [{},[]],[{preserveValueImports:true},[['./typed',['TypeOnly']],['./value',['unused']]]],
 [{verbatimModuleSyntax:true},[['./typed',['TypeOnly']],['./value',['unused']]]],
 [{importsNotUsedAsValues:'preserve'},[['./typed',[]],['./value',[]]]]]) {
 const result=await api.transform(importSource,{loader:'ts',format:'esm',tsconfigRaw:{compilerOptions}});
 assert.deepEqual(imports(result.code),expected);
 const runtime=await api.transform(importSource,{loader:'ts',format:'cjs',tsconfigRaw:{compilerOptions}});
 const calls=[];
 const module={exports:{}};
 const scope=execute(runtime.code,{module,exports:module.exports,require(name){calls.push(name); return {};}});
 assert.equal(scope.answer,4);
 assert.deepEqual(calls.sort(),expected.map(row=>row[0]).sort());
}
const projectImports=await f03Build('imports/input.ts',{format:'esm'});
assert.deepEqual(imports(projectImports.outputFiles[0].text),[['./value',['unused']]]);
'''
    f03_project(files, body)


def test_f03_t08_strict_execution_precedence() -> None:
    source = r'''
var failures=[];
try { accidentalGlobal=7; failures.push('assigned'); } catch(e) { failures.push(e.name); }
try { const obj=Object.preventExtensions({}); obj.extra=1; failures.push('extended'); }
catch(e) { failures.push(e.name); }
globalThis.answer=[(function(){return this===undefined})(),failures];
'''
    files = {"input.ts": source}
    choices = [({}, False), ({"strict": False}, False), ({"alwaysStrict": False}, False),
               ({"strict": True}, True), ({"alwaysStrict": True}, True),
               ({"strict": True, "alwaysStrict": False}, False),
               ({"strict": False, "alwaysStrict": True}, True)]
    for index, (options, _) in enumerate(choices):
        files[f"choice-{index}.json"] = json.dumps({"compilerOptions": options})
    body = "const source=" + json.dumps(source) + ";\nconst choices=" + json.dumps(choices) + ";\n"
    body += r'''
for(const [index,[compilerOptions,strict]] of choices.entries()) {
 const expected=[strict,strict?['ReferenceError','TypeError']:['assigned','extended']];
 const direct=await f03Transform(source,{tsconfigRaw:{compilerOptions}});
 assert.deepEqual(plain(direct.scope.answer),expected);
 const built=await f03Run('input.ts',{tsconfig:'choice-'+index+'.json'});
 assert.deepEqual(plain(built.scope.answer),expected);
}
'''
    f03_project(files, body)
