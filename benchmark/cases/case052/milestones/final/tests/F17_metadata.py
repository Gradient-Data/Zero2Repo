# feature: F17
"""Acceptance checks for build metadata, source contributions and size reports."""

import json

from F06_helpers import f06_go
from F17_helpers import f17_project


def test_metadata_delivered_bytes_and_dependency_graph():
    f17_project({
        'src/main.js': 'import {word} from "./shared.js"; import {join} from "node:path"; import "./main.css"; export const answer=join("root",word);',
        'src/second.js': 'export {word as second} from "./shared.js";',
        'src/shared.js': 'export const word="猫与树🌳";',
        'src/main.css': '@import "./leaf.css"; .main { color: blue; }',
        'src/leaf.css': '.leaf::before { content: "猫🌳"; }',
    }, r'''
const sources=['src/main.js','src/second.js','src/shared.js','src/main.css','src/leaf.css'];
const options={entryPoints:['src/main.js','src/second.js'],bundle:true,splitting:true,
  platform:'node',format:'esm',outdir:'out',outExtension:{'.js':'.mjs'},
  charset:'utf8',metafile:true,sourcemap:true};
const result=await f06Build(options);
const apiFiles=f06Files(result);
const cli=f17CLI(['src/main.js','src/second.js','--bundle','--splitting',
  '--platform=node','--format=esm','--outdir=cli','--out-extension:.js=.mjs',
  '--charset=utf8','--metafile=metadata.json','--sourcemap','--log-level=silent']);
const cliMeta=JSON.parse(fs.readFileSync(path.join(project,'metadata.json'),'utf8'));
for(const [meta,files,directory] of [[result.metafile,apiFiles,'out'],[cliMeta,f17Disk('cli'),'cli']]) {
  f17Delivered(meta,files,sources);
  f17Edges(meta.inputs['src/main.js'],[
    ['src/shared.js','import-statement',false],['node:path','import-statement',true],
    ['src/main.css','import-statement',false]]);
  f17Edges(meta.inputs['src/second.js'],[['src/shared.js','import-statement',false]]);
  f17Edges(meta.inputs['src/main.css'],[['src/leaf.css','import-rule',false]]);
  for(const name of ['src/shared.js','src/leaf.css']) f17Edges(meta.inputs[name],[]);
  const main=meta.outputs[directory+'/main.mjs'];
  const second=meta.outputs[directory+'/second.mjs'];
  assert.equal(main.entryPoint,'src/main.js');
  assert.equal(second.entryPoint,'src/second.js');
  assert.deepEqual([...main.exports].sort(),['answer']);
  assert.deepEqual([...second.exports].sort(),['second']);
  assert.equal(main.cssBundle,directory+'/main.css');
  const css=meta.outputs[main.cssBundle];
  assert.ok(css && files.has(main.cssBundle),'Companion CSS must be delivered');
  for(const name of ['src/main.css','src/leaf.css']) assert.ok(css.inputs[name].bytesInOutput>0);
  assert.ok(Object.values(meta.outputs).some(o=>o.inputs['src/shared.js']?.bytesInOutput>0));
  let included=0, external=0;
  for(const [name,output] of Object.entries(meta.outputs)) {
    for(const edge of output.imports) {
      if(edge.external) { assert.equal(edge.path,'node:path'); external++; }
      else { assert.ok(meta.outputs[edge.path] && files.has(edge.path)); included++; }
    }
    if(name.endsWith('.mjs')) {
      const code=Buffer.from(files.get(name).contents).toString('utf8');
      const ast=acorn.parse(code,{ecmaVersion:'latest',sourceType:'module'});
      // Module resolution distinguishes package names from file references.
      const {pathToFileURL}=require('node:url');
      const identity=specifier=>/^(?:\.{1,2}\/|\/|file:)/.test(specifier)
        ? ['file',new URL(specifier,pathToFileURL(path.join(project,name))).href]
        : ['external',specifier];
      const actual=[];
      function dependencies(node) {
        if(!node || typeof node!=='object') return;
        if(node.type==='ImportDeclaration' ||
           ((node.type==='ExportNamedDeclaration' || node.type==='ExportAllDeclaration') && node.source))
          actual.push({identity:identity(node.source.value),kind:'import-statement'});
        if(node.type==='ImportExpression' && node.source.type==='Literal')
          actual.push({identity:identity(node.source.value)});
        for(const value of Object.values(node)) {
          if(Array.isArray(value)) value.forEach(dependencies);
          else if(value && typeof value==='object') dependencies(value);
        }
      }
      dependencies(ast);
      const described=output.imports.map(edge=>({identity:edge.external
        ? identity(edge.path)
        : ['file',pathToFileURL(path.resolve(project,edge.path)).href],kind:edge.kind}));
      const order=(a,b)=>JSON.stringify(a.identity).localeCompare(JSON.stringify(b.identity));
      actual.sort(order); described.sort(order);
      assert.deepEqual(actual.map(e=>e.identity),described.map(e=>e.identity));
      for(let i=0;i<actual.length;i++) if(actual[i].kind!==undefined)
        assert.equal(described[i].kind,actual[i].kind);

    }
  }
  assert.ok(included>0,'Included output dependencies must be described');
  assert.ok(external>0,'External output dependencies must be described');
}
// Execute the delivered graph, including its external built-in dependency.
for(const [name,file] of apiFiles) f06Put(name,file.contents);
const url=require('node:url').pathToFileURL(path.join(project,'out/main.mjs')).href;
const loaded=await import(url);
assert.equal(loaded.answer,'root/猫与树🌳');
''')

    observed = f06_go(r'''
package main
import (
  "encoding/json"
  "os"
  "github.com/velnora-maintainers/velnora/pkg/api"
)
func main() {
  result := api.Build(api.BuildOptions{AbsWorkingDir:os.Args[1],
    EntryPoints:[]string{"entry.js"}, Bundle:true, Write:false, Metafile:true,
    Format:api.FormatESModule, Outfile:"out.js", Charset:api.CharsetUTF8,
    LogLevel:api.LogLevelSilent})
  if len(result.Errors)>0 { panic(result.Errors[0].Text) }
  if len(result.OutputFiles)!=1 { panic("Expected one delivered output") }
  if err:=json.NewEncoder(os.Stdout).Encode(map[string]interface{}{
    "metadata":json.RawMessage(result.Metafile), "bytes":len(result.OutputFiles[0].Contents),
  }); err!=nil { panic(err) }
}
''', {'entry.js': 'import {word} from "./leaf.js"; export {word};',
      'leaf.js': 'export const word="猫🌳";'})
    meta = observed['metadata']
    assert meta['inputs']['entry.js']['bytes'] == len('import {word} from "./leaf.js"; export {word};'.encode())
    assert meta['inputs']['leaf.js']['bytes'] == len('export const word="猫🌳";'.encode())
    assert meta['outputs']['out.js']['bytes'] == observed['bytes']
    assert meta['outputs']['out.js']['entryPoint'] == 'entry.js'
    assert meta['outputs']['out.js']['exports'] == ['word']
    assert any(edge['path'] == 'leaf.js' and not edge.get('external', False)
               for edge in meta['inputs']['entry.js']['imports'])
    assert meta['outputs']['out.js']['inputs']['leaf.js']['bytesInOutput'] > 0


def test_contributions_retained_and_removed_source():
    f17_project({
        'entry.js': 'import {payload} from "./live.js"; import {unused} from "./dead.js"; globalThis.answer=payload();',
        'live.js': 'export function payload(){ return "live-content-猫🌳"; }',
        'dead.js': 'export function unused(){ return "removed-content-cobalt"; }',
    }, r'''
for(const minify of [false,true]) {
  const result=await f06Build({entryPoints:['entry.js'],bundle:true,format:'iife',
    outfile:'out.js',metafile:true,minify,charset:'utf8'});
  f17Delivered(result.metafile,f06Files(result),['entry.js','live.js','dead.js']);
  const output=result.metafile.outputs['out.js'];
  const code=result.outputFiles[0].text;
  assert.equal(execute(code).answer,'live-content-猫🌳');
  const ast=acorn.parse(code,{ecmaVersion:'latest'});
  function checkRemoved(node) {
    if (!node || typeof node!=='object') return;
    assert.notEqual(f00ConstantString(node),'removed-content-cobalt');
    for (const value of Object.values(node)) {
      if (Array.isArray(value)) value.forEach(checkRemoved);
      else if (value && typeof value==='object') checkRemoved(value);
    }
  }
  checkRemoved(ast);
  assert.ok(output.inputs['live.js'].bytesInOutput>0,'Live source must receive a contribution');
  if(Object.hasOwn(output.inputs,'dead.js')) assert.equal(output.inputs['dead.js'].bytesInOutput,0);
}
''')


def test_readable_analysis_sizes_and_import_explanations():
    f17_project({
        'entry.js': 'import {word} from "./middle.js"; console.log(word);',
        'middle.js': 'export {word} from "./leaf.js"; console.log("middle-side-effect");',
        'leaf.js': 'export const word="' + '猫🌳branch-' * 200 + '";',
    }, r'''
const result=await f06Build({entryPoints:['entry.js'],bundle:true,outfile:'out/bundle.js',
  metafile:true,charset:'utf8'});
f17Delivered(result.metafile,f06Files(result),['entry.js','middle.js','leaf.js']);
assert.ok(result.metafile.outputs['out/bundle.js'].inputs['leaf.js'].bytesInOutput>0);
const messages=[];
execute(result.outputFiles[0].text,{console:{log:value=>messages.push(value)}});
assert.deepEqual(messages,['middle-side-effect','猫🌳branch-'.repeat(200)]);
for(const verbose of [false,true]) {
  const options={verbose,color:false};
  const reports=[await api.analyzeMetafile(result.metafile,options),
    api.analyzeMetafileSync(JSON.stringify(result.metafile),options)];
  for(const report of reports) {
    const rows=f17Analysis(report,result.metafile,verbose);
    if(verbose) assert.deepEqual(rows.get('out/bundle.js').inputs.get('leaf.js').importers,
      ['middle.js','entry.js']);
  }
  const cli=f17CLI(['entry.js','--bundle','--outfile=cli/bundle.js','--charset=utf8',
    '--metafile=metadata.json','--color=false','--log-level=silent',
    verbose?'--analyze=verbose':'--analyze']);
  const meta=JSON.parse(fs.readFileSync(path.join(project,'metadata.json'),'utf8'));
  f17Delivered(meta,f17Disk('cli'),['entry.js','middle.js','leaf.js']);
  f17Analysis(cli.stderr,meta,verbose);
}
// Supplied metadata with sizes across unit boundaries, a zero contribution,
// two outputs and a two-step import route. Sizes are read from the report and
// compared with these byte counts under the stated rounding rule only.
const supplied={inputs:{
  'src/a.js':{bytes:999999,imports:[{path:'src/b.js',kind:'import-statement'}]},
  'src/b.js':{bytes:7,imports:[{path:'src/c.js',kind:'import-statement'}]},
  'src/c.js':{bytes:5,imports:[]},
  'src/z.js':{bytes:3000000,imports:[]},
  'src/second.js':{bytes:40,imports:[{path:'src/c.js',kind:'import-statement'}]}},
 outputs:{
  'out/a.js':{bytes:3500000,imports:[],exports:[],entryPoint:'src/a.js',inputs:{
    'src/a.js':{bytesInOutput:2000},'src/b.js':{bytesInOutput:1023},
    'src/c.js':{bytesInOutput:1500000},'src/z.js':{bytesInOutput:0}}},
  'out/a.js.map':{bytes:10,imports:[],exports:[],inputs:{}},
  'out/second.js':{bytes:20480,imports:[],exports:[],entryPoint:'src/second.js',inputs:{
    'src/second.js':{bytesInOutput:1},'src/c.js':{bytesInOutput:20000}}}}};
for(const verbose of [false,true]) {
  const options={verbose,color:false};
  for(const report of [await api.analyzeMetafile(supplied,options),
    api.analyzeMetafileSync(JSON.stringify(supplied),options)]) {
    const rows=f17Analysis(report,supplied,verbose);
    if(verbose) assert.deepEqual(rows.get('out/a.js').inputs.get('src/c.js').importers,
      ['src/b.js','src/a.js']);
  }
}
''')

    observed = f06_go(r'''
package main
import (
  "encoding/json"
  "os"
  "github.com/velnora-maintainers/velnora/pkg/api"
)
func main() {
  result:=api.Build(api.BuildOptions{AbsWorkingDir:os.Args[1], EntryPoints:[]string{"entry.js"},
    Bundle:true, Write:false, Metafile:true, Outfile:"out.js", LogLevel:api.LogLevelSilent})
  if len(result.Errors)>0 { panic(result.Errors[0].Text) }
  report:=map[string]interface{}{"meta":json.RawMessage(result.Metafile),
    "normal":api.AnalyzeMetafile(result.Metafile,api.AnalyzeMetafileOptions{}),
    "detailed":api.AnalyzeMetafile(result.Metafile,api.AnalyzeMetafileOptions{Verbose:true})}
  if err:=json.NewEncoder(os.Stdout).Encode(report); err!=nil { panic(err) }
}
''', {'entry.js': 'import {value} from "./leaf.js"; console.log(value);',
      'leaf.js': 'export const value="retained-leaf";'})
    f17_project({}, 'const observed=' + json.dumps(observed) + r''';
f17Analysis(observed.normal,observed.meta);
f17Analysis(observed.detailed,observed.meta,true);
''')
