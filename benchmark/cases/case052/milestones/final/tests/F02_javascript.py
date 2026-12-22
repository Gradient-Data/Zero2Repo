# feature: F02
"""Acceptance tests for isolated JavaScript transformation and compatibility."""

import json

from _helpers import parse_json, run_cli, run_command, temporary_project
from F02_helpers import F02_ROOT, f02_node


def test_f02_t01_isolated_conversion_preserves_execution() -> None:
    f02_node(r'''
const source = `
import {base} from './dependency-that-does-not-exist.js';
export function evaluate(n) {
  const events=[];
  function record(x) { events.push(x); return x; }
  function counter(start) { return function(step) { start += step; return start; }; }
  class Box { constructor(x) { this.value=x; } add(x) { this.value+=x; return this.value; } }
  const next=counter(base), box=new Box(2);
  let total=0;
  for(let i=0;i<n;i++) { if(i%2===0) total+=next(i); else total-=i; }
  const obj={ get value() { events.push('read'); return box.value; },
              set value(x) { events.push('write'); box.value=x; } };
  obj.value = obj.value + record(3);
  function combine(a,b) { events.push('call'); return a*10+b; }
  const combined=combine(record(4),record(5));
  try { throw {kind:'payload', value:n}; }
  catch(e) { events.push(e.kind,e.value); }
  return {total, value:box.add(1), combined, events};
}
export function fail(value) { throw value; }
`;
for (const method of ['transform','transformSync']) {
  const pending=api[method](source,{format:'cjs',target:'es2015'});
  const {code}=method==='transformSync'?pending:await pending;
  const module={exports:{}};
  const scope=execute(code,{module,exports:module.exports,require(name) {
    assert.equal(name,'./dependency-that-does-not-exist.js'); return {base:7};
  }});
  for (const [n,total] of [[4,12],[6,20]]) {
    assert.deepEqual(plain(module.exports.evaluate(n)),{
      total,value:6,combined:45,events:['read',3,'write',4,5,'call','payload',n]
    });
  }
  const marker={token:19};
  assert.throws(() => module.exports.fail(marker), e => e===marker);
}
''')
    source = "var total=0; for(var i=0;i<5;i++) total+=i*i; console.log(JSON.stringify(total));"
    cli = run_cli([F02_ROOT / "velnora", "--target=es2015"], cwd=F02_ROOT, stdin=source)
    assert cli.returncode == 0, cli.stderr.decode()
    executed = run_command(["node", "-e", cli.stdout.decode()], cwd=F02_ROOT)
    assert executed.returncode == 0, executed.stderr.decode()
    assert parse_json(executed.stdout) == 30
    go_source = r'''
package main
import (
 "encoding/json"
 "os"
 "github.com/velnora-maintainers/velnora/pkg/api"
)
func main() {
 r := api.Transform(SOURCE, api.TransformOptions{Target:api.ES2015})
 if len(r.Errors)>0 { panic(r.Errors[0].Text) }
 json.NewEncoder(os.Stdout).Encode(string(r.Code))
}
'''.replace("SOURCE", json.dumps(source))
    with temporary_project({"main.go": go_source}) as project:
        result = run_command(["go", "run", project / "main.go"], cwd=F02_ROOT)
    assert result.returncode == 0, result.stderr.decode()
    executed = run_command(["node", "-e", parse_json(result.stdout)], cwd=F02_ROOT)
    assert executed.returncode == 0, executed.stderr.decode()
    assert parse_json(executed.stdout) == 30


def test_f02_t02_malformed_source_is_refused() -> None:
    f02_node(r'''
for (const method of ['transform','transformSync']) {
  // The faulty line differs per source so the reported position must come from the parse.
  for (const [source,line] of [['var fine = 1;\nconst value = ;',2],['var fine = 1;\n\nfunction broken( {',3],
                               ['let x = "unterminated',1],['var a = 1;\nvar b = 2;\nvar c = 3;\nvar d = ) 4;',4]]) {
    const error=await rejected(() => api[method](source,{sourcefile:'broken.js'}));
    assert.equal(error.errors[0].location.file,'broken.js');
    assert.equal(error.errors[0].location.line,line,source);
  }
}
''')
    result = run_cli([F02_ROOT / "velnora"], cwd=F02_ROOT, stdin="const value = ;")
    assert result.returncode == 1
    assert result.stdout == b""
    assert b"[ERROR]" in result.stderr


def test_f02_t03_language_and_engine_targets() -> None:
    f02_node(r'''
const source='var obj=globalThis.input; var square=(x)=>x**2; globalThis.answer=square(obj?.value ?? 5);';
const editions=[['es5',5],['es6',2015],...Array.from({length:12},(_,i)=>['es'+(2015+i),Math.min(2015+i,2022)]),['esnext',2022]];
for (const [target,edition] of editions) {
  const {code}=await api.transform(source,{target});
  compatible(code,edition);
  assert.equal(execute(code,{input:{value:3}}).answer,9,target);
}
// Each engine spelling is exercised with a versioned target.
for (const target of ['chrome60','deno1','edge16','firefox60','hermes0.12','ie11',
                      'ios12','node10','opera50','rhino1.7.14','safari12']) {
  const {code}=await api.transform(source,{target});
  compatible(code,['deno1','hermes0.12'].includes(target)?2020:2019);
  // FP-02.03-.04: syntax must work on the selected engine, not just Node.
  if (['ie11','rhino1.7.14','hermes0.12'].includes(target)) noSyntax(code,'arrow');
  if (target==='ie11') noSyntax(code,'exponent-operator');
  if (target!=='hermes0.12') noSyntax(code,'optional-chain');
  if (!['deno1','hermes0.12'].includes(target)) noSyntax(code,'nullish-coalescing');
  assert.equal(execute(code,{input:null}).answer,25,target);
  assert.equal(execute(code,{input:{value:3}}).answer,9,target);
}
for (const target of [['chrome120','chrome60'],['chrome60','chrome120'],
                      ['chrome120','firefox60'],['es2022','es2015']]) {
  const {code}=await api.transform(source,{target});
  compatible(code,target.includes('es2015')?2015:2019);
  assert.equal(execute(code,{input:{value:3}}).answer,9);
}
// ESNext and the omitted target must accept current asynchronous module syntax.
for (const options of [{},{target:'esnext'}]) {
  const {code}=await api.transform('export const answer = await Promise.resolve(23)',{...options,format:'esm'});
  const ns=await import('data:text/javascript,'+encodeURIComponent(code));
  assert.equal(ns.answer,23);
}
''')


def test_f02_t04_lowering_and_support_overrides_preserve_effects() -> None:
    f02_node(r'''
// Each row is one promised syntax family, with an edition that cannot parse it.
const cases=[
 ['arrow',5,'var obj={n:6,method:function(){return (()=>this.n)()}}; globalThis.answer=obj.method();',6],
 ['exponent-operator',2015,'var events=[]; function f(x){events.push(x);return x} globalThis.answer=[f(2)**f(3),events];',[8,[2,3]]],
 ['object-rest-spread',2017,'var hits=0; var src={get x(){hits++;return 3},y:4}; var {x,...rest}=src; globalThis.answer=[({...rest,x:8}).x,rest.y,hits];',[8,4,1]],
 ['optional-chain',2019,'var hits=0; var missing=null; var obj={x:4, f(v){return this.x+v}}; globalThis.answer=[missing?.[hits++],obj?.f(3),hits];',[undefined,7,0]],
 ['nullish-coalescing',2019,'var hits=0; function f(){hits++;return 9} globalThis.answer=[globalThis.zero??f(),globalThis.missing??f(),hits];',[0,9,1]],
 ['logical-assignment',2020,'var hits=0; var obj={_x:0,get x(){hits++;return this._x},set x(v){hits+=10;this._x=v}}; obj.x ||= 4; obj.x &&= 6; obj.x ??= 9; globalThis.answer=[obj._x,hits];',[6,23]],
 ['async-await',2016,'async function f(){var events=[1]; events.push(await Promise.resolve(2)); return events} globalThis.answer=f();',[1,2]],
 ['class-field',2021,'class Base {set x(v){throw 99}} class Child extends Base {x=4; static y=5} globalThis.answer=[new Child().x,Child.y];',[4,5]],
 ['class-private-field',2021,'class C {#x=4; add(v){this.#x+=v;return this.#x} read(o){return o.#x}} var c=new C; globalThis.answer=[c.add(3),c.read(c)];',[7,7]],
 ['class-static-blocks',2021,'var events=[]; class C {static {this.x=2;events.push(this.x);this.x+=5}} globalThis.answer=[C.x,events];',[7,[2]]],
];
for (const [feature,edition,source,expected] of cases) {
  assert.deepEqual(plain(await execute(source,{zero:0,missing:null}).answer),expected,feature+' source oracle');
  const supportKeys=feature==='class-field'?['class-field','class-static-field']:[feature];
  const support=value=>Object.fromEntries(supportKeys.map(key=>[key,value]));
  // Target-driven lowering and an explicit unsupported declaration are separate paths.
  for (const options of [{target:'es'+edition},{target:'esnext',supported:support(false)}]) {
    const {code}=await api.transform(source,options);
    if (options.target!=='esnext') compatible(code,edition);
    noSyntax(code,feature);
    assert.deepEqual(plain(await execute(code,{zero:0,missing:null}).answer),expected,feature);
  }
  // A support declaration overrides an older target: the feature is no longer converted.
  const {code}=await api.transform(source,{target:'es'+edition,supported:support(true)});
  assert.throws(() => noSyntax(code,feature),/Unsupported syntax remains/,feature+' kept when supported');
  assert.deepEqual(plain(await execute(code,{zero:0,missing:null}).answer),expected,feature);
}
// A supported declaration must override even an otherwise unavailable conversion.
const supported=await api.transform('let answer=7; globalThis.answer=answer',{
  target:'es5',supported:{'const-and-let':true}
});
assert.equal(acorn.parse(supported.code,{ecmaVersion:'latest'}).body[0].kind,'let');
assert.equal(execute(supported.code).answer,7);
''')


def test_f02_t05_unavailable_conversion_and_runtime_api_boundary() -> None:
    f02_node(r'''
for (const source of ['let value=1;','const value=1;','class Value {}',
                      'function inner() { let nested=2; return nested; }','var Value = class {};']) {
  await rejected(() => api.transform(source,{target:'es5'}));
}
// Every later edition (and "es6") has these declarations natively, so they are accepted.
const declarations='let a=1; const b=2; class C { m(){return a+b} } globalThis.answer=new C().m();';
for (const target of ['es6',...Array.from({length:12},(_,i)=>'es'+(2015+i)),'esnext']) {
  const {code}=await api.transform(declarations,{target});
  compatible(code,2015);
  assert.equal(execute(code).answer,3,target);
}
// The refusal is about syntax, not about words appearing in property names or strings.
const words=await api.transform('var o={class:1,let:2,const:3}; var text="let class const"; globalThis.answer=[o.class+o.let+o.const,text];',{target:'es5'});
compatible(words.code,5);
assert.deepEqual(plain(execute(words.code).answer),[6,'let class const']);
// Top-level await is refused exactly for environments that cannot support it; with
// several environments every one of them must support it.
const tla='const events=[1]; await Promise.resolve().then(()=>events.push(2)); export const answer=events;';
// Node.js gained it within major version 14 (14.8), so the minor version component decides.
for (const target of ['es2019','es2021','chrome60','node12','node14','node14.5',
                      ['chrome120','chrome60'],['chrome60','chrome120'],['node20','firefox60'],
                      ['node14.20','node14.5'],['node14.5','node14.20']]) {
  await rejected(() => api.transform(tla,{target,format:'esm'}));
}
for (const target of ['es2022','chrome120','node20','node14.20','node14.18.3',
                      ['chrome120','firefox120','node20'],['node16','node14.20']]) {
  const {code}=await api.transform(tla,{target,format:'esm'});
  const ns=await import('data:text/javascript,'+encodeURIComponent(code));
  assert.deepEqual(ns.answer,[1,2],JSON.stringify(target));
}
// Target selection does not supply runtime library APIs: the converted program uses
// whatever the executing environment provides, for each of several library APIs.
const source='globalThis.answer = [Array.from([2,4]), Object.entries({k:1}), "abc".includes("b")];';
const {code}=await api.transform(source,{target:'es5'});
compatible(code,5);
assert.deepEqual(plain(execute(code).answer),[[2,4],[['k',1]],true]);
const context=vm.createContext({});
vm.runInContext('Array.from=()=>"env-from"; Object.entries=()=>"env-entries";'+
  'String.prototype.includes=function(){return "env-includes"};',context);
vm.runInContext(code,context,{timeout:2000});
assert.deepEqual(plain(context.answer),['env-from','env-entries','env-includes']);
const missing=vm.createContext({});
vm.runInContext('Array.from=undefined',missing);
let failure;
try {vm.runInContext(code,missing,{timeout:2000});} catch(e) {failure=e;}
assert.ok(failure);
assert.equal(failure.name,'TypeError');
''')


def test_f02_t06_module_formats_and_global_exports() -> None:
    f02_node(r'''
const esm='export const value=11; export default function(x){return x+value}';
async function checkESM(code) {
  compatible(code,2022,'module');
  const ns=await import('data:text/javascript,'+encodeURIComponent(code));
  assert.equal(ns.value,11); assert.equal(ns.default(4),15);
}
await checkESM((await api.transform(esm)).code);
await checkESM((await api.transform(esm,{format:'esm'})).code);
const common='exports.value=11; exports.default=function(x){return x+exports.value}';
const originalModule={exports:{}};
execute((await api.transform(common)).code,{module:originalModule,exports:originalModule.exports});
assert.equal(originalModule.exports.value,11); assert.equal(originalModule.exports.default(4),15);
const cjs={exports:{}};
execute((await api.transform(esm,{format:'cjs'})).code,{module:cjs,exports:cjs.exports});
assert.equal(cjs.exports.value,11); assert.equal(cjs.exports.default(4),15);
const converted=await api.transform('module.exports={value:11, add:x=>x+11}',{format:'esm'});
const convertedNS=await import('data:text/javascript,'+encodeURIComponent(converted.code));
assert.equal(convertedNS.default.value,11); assert.equal(convertedNS.default.add(4),15);
for (const globalName of ['Library','App.tools["math"]']) {
  const {code}=await api.transform(esm,{format:'iife',globalName});
  const scope=execute(code);
  const ns=globalName==='Library'?scope.Library:scope.App.tools.math;
  assert.equal(ns.value,11); assert.equal(ns.default(4),15);
}
''')


def test_f02_t07_top_level_await_output_constraints() -> None:
    f02_node(r'''
const source='const events=[1]; await Promise.resolve().then(()=>events.push(2)); export const answer=events;';
const {code}=await api.transform(source,{format:'esm',target:'es2022'});
compatible(code,2022,'module');
const ns=await import('data:text/javascript,'+encodeURIComponent(code));
assert.deepEqual(ns.answer,[1,2]);
for (const format of ['cjs','iife']) {
  await rejected(() => api.transform(source,{format,target:'esnext'}));
  // Awaiting inside functions, or the word in strings, is not top-level await.
  const nested=await api.transform('async function f(){ return await Promise.resolve(5); }'+
    ' var text="await 1"; globalThis.answer=f();',{format,target:'esnext'});
  assert.equal(await execute(nested.code,{module:{exports:{}},exports:{}}).answer,5);
}
''')


def test_f02_t08_browser_wasm_initialization_and_transform() -> None:
    f02_node(r'''
const puppeteer=require('puppeteer');
const fs=require('node:fs');
const browser=await puppeteer.launch({executablePath:'/opt/browser-runtime/chrome-linux64/chrome',
  headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
try {
  const page=await browser.newPage();
  const browserJS=fs.readFileSync('./npm/velnora-wasm/lib/browser.js','utf8');
  const wasm=fs.readFileSync('./npm/velnora-wasm/velnora.wasm').toString('base64');
  await page.addScriptTag({content:browserJS});
  const result=await page.evaluate(async (wasm) => {
    const capture=async operation => {
      try { await operation(); return {failed:false}; }
      catch(e) {return {failed:true,error:e instanceof Error};}
    };
    const before=await capture(()=>velnora.transform('1+2'));
    const invalid=await capture(()=>velnora.initialize({worker:false,
      wasmURL:'data:application/wasm;base64,AAECAw=='}));
    const afterInvalid=await capture(()=>velnora.transform('var value=1'));
    const unavailable=await capture(()=>velnora.initialize({worker:false,
      wasmURL:'http://127.0.0.1:1/unavailable.wasm'}));
    const afterUnavailable=await capture(()=>velnora.transform('var value=2'));
    const initializing=velnora.initialize({worker:false,
      wasmURL:'data:application/wasm;base64,'+wasm});
    const during=await capture(()=>velnora.transform('1+2'));
    await initializing;
    const source='export function calculate(input){var hits=0; var obj={get x(){hits++;return input}};'+
      'var value=(input===null?null:obj)?.x ?? 5; return [value ** 2,hits]}';
    const transformed=await velnora.transform(source,{target:'es2015',format:'iife',globalName:'BrowserResult'});
    (0,eval)(transformed.code);
    const answers=[BrowserResult.calculate(6),BrowserResult.calculate(0),BrowserResult.calculate(null)];
    const second=await velnora.transform('export function scale(n){return n*7}',
      {target:'es2015',format:'iife',globalName:'OtherResult'});
    (0,eval)(second.code);
    return {before,invalid,unavailable,afterInvalid,afterUnavailable,during,answers,
      second:[OtherResult.scale(3),OtherResult.scale(-2)],secondCode:second.code,
      noNode:typeof process==='undefined' && typeof require==='undefined',code:transformed.code};
  },wasm);
  for (const key of ['before','invalid','unavailable','afterInvalid','afterUnavailable','during']) {
    assert.deepEqual(result[key],{failed:true,error:true},key);
  }
  assert.equal(result.noNode,true);
  compatible(result.code,2015);
  compatible(result.secondCode,2015);
  assert.deepEqual(result.answers,[[36,1],[0,1],[25,0]]);
  assert.deepEqual(result.second,[21,-14]);
} finally {await browser.close();}
''', timeout=120)
