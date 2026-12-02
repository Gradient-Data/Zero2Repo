# feature: F04
"""Acceptance tests for JSX/TSX structure, runtime selection and configuration."""

import json

from _helpers import parse_json, run_cli, run_command, temporary_project
from F02_helpers import F02_ROOT
from F04_helpers import f04_node, f04_project


def test_f04_t01_nested_jsx_and_tsx_structure() -> None:
    f04_node(r'''
const expression=`<><section title="heading" {...extra}>hello{amount}<Widget value={amount+1}/><><i/>tail</></section></>`;
const expected={tag:'fragment',props:{},children:[{tag:'section',
 props:{title:'heading',role:'main'},children:['hello',7,
 {tag:'widget-value',props:{value:8},children:[]},
 {tag:'fragment',props:{},children:[{tag:'i',props:{},children:[]},'tail']}]}]};
for(const loader of ['jsx','tsx']) {
 const source=(loader==='tsx'?'interface Removed { x: number }; const amount: number=7;':'const amount=7;')+
  'const extra={role:"main"}; const Widget="widget-value"; globalThis.answer='+expression+';';
 for(const method of ['transform','transformSync']) {
  const result=await api[method](source,{loader});
  assert.deepEqual(plain(f04Classic(result.code).answer),expected);
 }
}
''')
    source = "const n: number=6; console.log(JSON.stringify(<><article count={n}>hello{n+1}</article></>));"
    expected = ["fragment", {}, [["article", {"count": 6}, ["hello", 7]]]]
    consumer = "const React={Fragment:'fragment',createElement:(tag,props,...children)=>[tag,{...props},children]};\n"
    cli = run_cli([F02_ROOT / "velnora", "--loader=tsx"], cwd=F02_ROOT, stdin=source)
    assert cli.returncode == 0, cli.stderr.decode()
    executed = run_command(["node", "-e", consumer + cli.stdout.decode()], cwd=F02_ROOT)
    assert executed.returncode == 0, executed.stderr.decode()
    assert parse_json(executed.stdout) == expected
    go_source = r'''
package main
import (
 "encoding/json"
 "os"
 "github.com/velnora-maintainers/velnora/pkg/api"
)
func main() {
 result := api.Transform(SOURCE, api.TransformOptions{Loader:api.LoaderTSX})
 if len(result.Errors)>0 { panic(result.Errors[0].Text) }
 json.NewEncoder(os.Stdout).Encode(string(result.Code))
}
'''.replace("SOURCE", json.dumps(source))
    with temporary_project({"main.go": go_source}) as project:
        transformed = run_command(["go", "run", project / "main.go"], cwd=F02_ROOT)
    assert transformed.returncode == 0, transformed.stderr.decode()
    executed = run_command(["node", "-e", consumer + parse_json(transformed.stdout)], cwd=F02_ROOT)
    assert executed.returncode == 0, executed.stderr.decode()
    assert parse_json(executed.stdout) == expected


def test_f04_t02_translation_modes_and_custom_factories() -> None:
    f04_node(r'''
const source='globalThis.answer=<><box active>{3}<leaf/></box></>;';
const expected={tag:'fragment',props:{},children:[{tag:'box',props:{active:true},
 children:[3,{tag:'leaf',props:{},children:[]}]}]};
for(const options of [{},{jsx:'transform'}]) {
 const {code}=await api.transform(source,{loader:'jsx',...options});
 assert.deepEqual(plain(f04Classic(code).answer),expected);
}
const custom=await api.transform(source,{loader:'jsx',jsxFactory:'Library.make',jsxFragment:'Library.group'});
const calls=[];
const Library={group:'custom-group',make(tag,props,...children) {
 calls.push(tag); return f04Element(tag,props,...children);
}};
const customExpected={...expected,tag:'custom-group'};
assert.deepEqual(plain(f04Classic(custom.code,{Library}).answer),customExpected);
assert.deepEqual(calls,['leaf','box','custom-group']);
const automatic=await api.transform(source,{loader:'jsx',jsx:'automatic',format:'cjs'});
const consumed=f04Automatic(automatic.code,'react');
assert.ok(consumed.imports.length>0);
assert.deepEqual(plain(consumed.scope.answer),{tag:'fragment',props:{children:{tag:'box',
 props:{active:true,children:[3,{tag:'leaf',props:{},key:undefined}]},key:undefined}},key:undefined});
const tsx='interface Gone { value:number }\nconst n: number=9; globalThis.answer=<><box amount={n}>kept</box></>;';
const preserved=await api.transform(tsx,{loader:'tsx',jsx:'preserve'});
// Retained JSX is not executable JavaScript. Parsing it as JSX (not TSX) also
// verifies that type-only syntax has gone; execution then checks its structure.
assert.throws(()=>new vm.Script(preserved.code),{name:'SyntaxError'});
const lowered=await api.transform(preserved.code,{loader:'jsx'});
assert.deepEqual(plain(f04Classic(lowered.code).answer),{tag:'fragment',props:{},children:[
 {tag:'box',props:{amount:9},children:['kept']} ]});
''')


def test_f04_t03_automatic_sources_and_development_context() -> None:
    f04_node(r'''
const source='function render() {\n  return <><panel><leaf key={receiver.identity} />text</panel></>;\n}\nglobalThis.answer=render.call(receiver);';
for(const runtimeSource of ['react','chosen-ui']) {
 for(const development of [false,true]) {
  const options={loader:'jsx',jsx:'automatic',format:'cjs',sourcefile:'view.jsx',jsxDev:development,
   ...(runtimeSource==='react'?{}:{jsxImportSource:runtimeSource})};
  const {code}=await api.transform(source,options);
  const receiver={identity:'render-owner'};
  const result=f04Automatic(code,runtimeSource,development,{receiver});
  assert.ok(result.imports.length>0);
  assert.deepEqual(plain(result.scope.answer),{tag:'fragment',props:{children:{tag:'panel',props:{children:[
   {tag:'leaf',props:{},key:receiver.identity},'text']},key:undefined}},key:undefined});
  if(development) {
   const panel=result.calls.find(call=>call.value.tag==='panel');
   const leaf=result.calls.find(call=>call.value.tag==='leaf');
   assert.ok(panel && leaf);
   assert.deepEqual(plain(panel.location),{fileName:'view.jsx',lineNumber:2,columnNumber:12});
   assert.deepEqual(plain(leaf.location),{fileName:'view.jsx',lineNumber:2,columnNumber:19});
   assert.equal(panel.receiver,receiver);
   assert.equal(leaf.receiver,receiver);
  }
 }
}
''')


def test_f04_t04_configuration_precedence_and_rejections() -> None:
    plain_source = "globalThis.answer=<><tile/></>;"
    files = {
        "tsconfig.json": json.dumps({"compilerOptions": {"jsx": "react", "jsxFactory": "Project.make", "jsxFragmentFactory": "Project.group"}}),
        "plain.tsx": plain_source,
        "unconfigured/tsconfig.json": "{}",
        "unconfigured/plain.tsx": plain_source,
        "directed.tsx": "/** @jsx File.make */\n/** @jsxFrag File.group */\n" + plain_source,
        "auto/tsconfig.json": json.dumps({"compilerOptions": {"jsx": "react-jsx", "jsxImportSource": "project-ui"}}),
        "auto/plain.tsx": plain_source,
        "auto/directed.tsx": "/** @jsxImportSource file-ui */\n" + plain_source,
        "auto/classic.tsx": "/** @jsxRuntime classic */\n/** @jsx Operation.make */\n/** @jsxFrag Operation.group */\n" + plain_source,
        "automatic.tsx": "/** @jsxRuntime automatic */\n/** @jsxImportSource file-ui */\n" + plain_source,
        # Projects that set only some JSX choices; the operation supplies the rest.
        "partial/tsconfig.json": json.dumps({"compilerOptions": {"jsxFactory": "Project.make"}}),
        "partial/plain.tsx": plain_source,
        "runtime-only/tsconfig.json": json.dumps({"compilerOptions": {"jsx": "react-jsx"}}),
        "runtime-only/plain.tsx": plain_source,
    }
    f04_project(files, r'''
function library(label) { return {group:label+'-fragment',make(tag,props,...children) {
 return {factory:label,tag,children};
}}; }
const supplied={Project:library('project'),Operation:library('operation'),File:library('file')};
const operation={jsxFactory:'Operation.make',jsxFragment:'Operation.group'};
for(const [entry,options,label] of [
 ['plain.tsx',{},'project'],['plain.tsx',operation,'project'],
 ['plain.tsx',{...operation,jsx:'automatic'},'project'],
 ['unconfigured/plain.tsx',operation,'operation'],
 ['directed.tsx',operation,'file']]) {
 const result=await f03Build(entry,options);
 assert.deepEqual(plain(f04Classic(result.outputFiles[0].text,supplied).answer),
  {factory:label,tag:label+'-fragment',children:[{factory:label,tag:'tile',children:[]}]});
}
// Precedence is per choice: the project's factory, the operation's fragment.
const partial=await f03Build('partial/plain.tsx',operation);
assert.deepEqual(plain(f04Classic(partial.outputFiles[0].text,supplied).answer),
 {factory:'project',tag:'operation-fragment',children:[{factory:'project',tag:'tile',children:[]}]});
for(const [entry,options,runtime] of [
 ['auto/plain.tsx',{},'project-ui'],
 ['auto/plain.tsx',{jsxImportSource:'operation-ui'},'project-ui'],
 ['auto/plain.tsx',{jsx:'transform'},'project-ui'],
 ['auto/directed.tsx',{jsxImportSource:'operation-ui'},'file-ui'],
 ['automatic.tsx',{jsx:'transform'},'file-ui'],
 // Operation choices apply in builds wherever the project leaves them unset.
 ['unconfigured/plain.tsx',{jsx:'automatic'},'react'],
 ['unconfigured/plain.tsx',{jsx:'automatic',jsxImportSource:'operation-ui'},'operation-ui'],
 ['runtime-only/plain.tsx',{jsxImportSource:'operation-ui'},'operation-ui']]) {
 const built=await f03Build(entry,{format:'cjs',...options});
 const result=f04Automatic(built.outputFiles[0].text,runtime);
 assert.ok(result.imports.length>0);
 assert.deepEqual(plain(result.scope.answer),{tag:'fragment',props:{children:
  {tag:'tile',props:{},key:undefined}},key:undefined});
}
// File directives override the runtime selected by operation and project choices.
for(const [entry,jsx] of [['unconfigured/plain.tsx','transform'],['auto/classic.tsx','automatic']]) {
 const built=await f03Build(entry,{jsx,...operation});
 assert.deepEqual(plain(f04Classic(built.outputFiles[0].text,supplied).answer),
  {factory:'operation',tag:'operation-fragment',children:[{factory:'operation',tag:'tile',children:[]}]});
}
const live=await api.transform('globalThis.answer=<tile/>;',{loader:'jsx'});
assert.deepEqual(plain(f04Classic(live.code).answer),{tag:'tile',props:{},children:[]});
for(const [source,line] of [['globalThis.answer=<outer><inner/></wrong>;',1],
 ['globalThis.answer=<tile count={}/>;',1],['var before=1;\nglobalThis.answer=<outer>\n<inner/></wrong>;',3],
 ['var before=1;\nglobalThis.answer=<tile count={}/>;',2]]) {
 const error=await rejected(()=>api.transform(source,{loader:'jsx',sourcefile:'broken.jsx'}));
 assert.equal(error.errors[0].location.file,'broken.jsx');
 assert.equal(error.errors[0].location.line,line,source);
}
for(const options of [{jsxFactory:'Factory..make'},{jsxFragment:'Factory()'}]) {
 const error=await rejected(()=>api.transform('globalThis.answer=<tile/>;',{loader:'jsx',...options}));
 assert.equal(error.errors[0].location,null);
}
''')


def test_f04_t05_tag_attribute_and_child_semantics() -> None:
    f04_node(r'''
const source=`
const events=[];
function record(label,value) { events.push(label); return value; }
globalThis.answer=<><lower enabled value={input*2}/><Upper/><parts.Leaf/>
<item value="first" {...record('spread-one',{value:input,one:true})}
 value={record('explicit',input+1)} {...record('spread-two',{value:input+2,two:true})}/>
<item {...{value:input}} value={input+3}/>
<ordered>{record('child-one','a')}{record('child-two',input)}<last/>{record('child-three','z')}</ordered>
<_hidden/><$money/><custom-element/></>;
globalThis.events=events;
`;
const Upper={component:'upper'},Leaf={component:'member'};
const _hidden={component:'underscore'},$money={component:'dollar'};
for(const loader of ['jsx','tsx']) {
 const {code}=await api.transform(source,{loader});
 for(const input of [4,12]) {
  const scope=f04Classic(code,{input,Upper,parts:{Leaf},_hidden,$money});
  const root=scope.answer;
  assert.equal(root.tag,'fragment');
  assert.equal(root.children[1].tag,Upper);
  assert.equal(root.children[2].tag,Leaf);
  assert.deepEqual(plain(root.children[0]),{tag:'lower',props:{enabled:true,value:input*2},children:[]});
  assert.deepEqual(plain(root.children[3]),{tag:'item',props:{value:input+2,one:true,two:true},children:[]});
  assert.deepEqual(plain(root.children[4]),{tag:'item',props:{value:input+3},children:[]});
  assert.deepEqual(plain(root.children[5]),{tag:'ordered',props:{},children:[
   'a',input,{tag:'last',props:{},children:[]},'z']});
  // Only a leading lowercase letter makes a plain tag an element-name string.
  assert.equal(root.children[6].tag,_hidden);
  assert.equal(root.children[7].tag,$money);
  assert.deepEqual(plain(root.children[8]),{tag:'custom-element',props:{},children:[]});
  assert.equal(root.children.length,9);
  assert.deepEqual(plain(scope.events),['spread-one','explicit','spread-two','child-one','child-two','child-three']);
 }
}
''')
