# feature: F11
"""Observe generated ESM graphs with an independent parser and Node loader."""

from F02_helpers import f02_assert_completed
from F07_helpers import f07_execute


F11_JS = r'''
const {pathToFileURL, fileURLToPath}=require('node:url');
async function f11Build(options={}) {
  return f06Build({bundle:true, splitting:true, format:'esm',
    outdir:'out', outExtension:{'.js':'.mjs'}, ...options});
}
function f11References(file) {
  const references=[];
  function visit(node) {
    if (!node || typeof node!=='object') return;
    if (node.type==='ImportDeclaration' || node.type==='ExportAllDeclaration' ||
        (node.type==='ExportNamedDeclaration' && node.source)) {
      references.push({kind:'static', value:node.source.value});
    } else if (node.type==='ImportExpression' && node.source.type==='Literal') {
      references.push({kind:'dynamic', value:node.source.value});
    }
    for (const value of Object.values(node)) {
      if (Array.isArray(value)) value.forEach(visit);
      else if (value && typeof value==='object') visit(value);
    }
  }
  visit(acorn.parse(file.text,{ecmaVersion:'latest',sourceType:'module'}));
  return references;
}
function f11Graph(result) {
  const files=new Map(result.outputFiles.map(file=>[file.path,file]));
  assert.equal(files.size,result.outputFiles.length,'Duplicate output paths');
  const edges=new Map();
  for (const [name,file] of files) {
    edges.set(name,f11References(file).map(reference=>{
      const target=fileURLToPath(new URL(reference.value,pathToFileURL(name)));
      assert.ok(files.has(target),'Reference does not resolve to generated output: '+reference.value);
      return {...reference,target};
    }));
  }
  return {files,edges};
}
function f11Deliver(result) {
  // Persist only generated outputs. Runtime imports have no source files to use.
  for (const file of result.outputFiles) {
    fs.mkdirSync(path.dirname(file.path),{recursive:true});
    fs.writeFileSync(file.path,file.contents);
  }
}
function f11StaticClosure(graph, entry) {
  const reached=new Set();
  function visit(name) {
    if (reached.has(name)) return;
    reached.add(name);
    for (const edge of graph.edges.get(name)) if (edge.kind==='static') visit(edge.target);
  }
  visit(entry);
  reached.delete(entry);
  return reached;
}
async function f11Import(name) {
  return import(pathToFileURL(path.join(project,name)).href);
}
'''


def f11_execute(files, body):
    return f07_execute(files, F11_JS + body)


def f11_project(files, body):
    return f02_assert_completed(f11_execute(files, body))
