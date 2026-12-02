# feature: F07
"""Bundled program observations built on earlier public API drivers."""

from F02_helpers import f02_assert_completed
from F06_helpers import f06_execute

F07_JS = r'''
async function f07Build(source, options={}) {
  const result = await f06Build({bundle:true, platform:'browser', format:'cjs',
    stdin:{contents:source, resolveDir:project, sourcefile:'entry.js'}, ...options});
  assert.equal(result.outputFiles.length,1);
  return result;
}
function f07Code(result) { return result.outputFiles[0].text; }
function f07Scope(result, supplied={}) {
  const module={exports:{}};
  return execute(f07Code(result), {module, exports:module.exports, ...supplied});
}
async function f07Answer(source, options={}, supplied={}) {
  return plain(f07Scope(await f07Build(source,options),supplied).answer);
}
async function f07ESM(result) {
  return import('data:text/javascript;base64,'+Buffer.from(f07Code(result)).toString('base64'));
}
function f07Imports(result) {
  const ast=acorn.parse(f07Code(result),{ecmaVersion:'latest',sourceType:'module'});
  return ast.body.filter(n=>n.type==='ImportDeclaration').map(n=>n.source.value);
}
function f07Phase(result, phase, dependency) {
  // Tokenize syntax independently, without imposing whitespace or local names.
  const tokens=Array.from(acorn.tokenizer(f07Code(result),{ecmaVersion:'latest'}));
  const imports=tokens.filter((t,i)=>t.value==='import' && tokens[i+1]?.value===phase);
  assert.equal(imports.length,1);
  const start=tokens.indexOf(imports[0]);
  const from=tokens.findIndex((t,i)=>i>start && t.value==='from');
  assert.ok(from>start);
  assert.equal(tokens[from+1].value,dependency);
}
'''


def f07_execute(files, body, *, timeout=60.0):
    return f06_execute(files, F07_JS + body, timeout=timeout)


def f07_project(files, body):
    return f02_assert_completed(f07_execute(files, body))
