# feature: F13
"""Syntax observations layered on the existing build and JSX consumers."""

from F00_strings import F00_STRINGS_JS
from F04_helpers import F04_JS
from F02_helpers import f02_assert_completed
from F07_helpers import f07_execute


F13_JS = r'''
async function f13Scope(code, format, supplied={}) {
  if (format==='cjs') return executeCommonJS(code,supplied);
  if (format!=='esm') return execute(code,supplied);
  // Native modules use their own syntax and globals. Node's -e host exposes
  // CommonJS globals, so remove them for this import and restore them afterward.
  const names=[...new Set(['answer',...Object.keys(supplied),
    'module','exports','require','__filename','__dirname'])];
  const descriptors=new Map(names.map(name=>[name,Object.getOwnPropertyDescriptor(globalThis,name)]));
  const url='data:text/javascript;base64,'+Buffer.from(code).toString('base64')+
    '#'+require('node:crypto').randomUUID();
  try {
    for (const name of names) delete globalThis[name];
    Object.assign(globalThis,supplied);
    await import(url);
    return {answer:globalThis.answer};
  } finally {
    for (const [name,descriptor] of descriptors) {
      delete globalThis[name];
      if (descriptor) Object.defineProperty(globalThis,name,descriptor);
    }
  }
}
function f13Literals(code) {
  const values=[];
  function visit(node) {
    if (!node || typeof node!=='object') return;
    if (node.type==='Literal') values.push(node.value);
    const text=f00ConstantString(node);
    if(text!==undefined) values.push(text);
    for (const value of Object.values(node)) {
      if (Array.isArray(value)) value.forEach(visit);
      else if (value && typeof value==='object') visit(value);
    }
  }
  visit(acorn.parse(code,{ecmaVersion:'latest',sourceType:'module'}));
  return values;
}
function f13Markers(code, removed, retained=[]) {
  const literals=f13Literals(code);
  for (const value of removed) assert.ok(!literals.includes(value),
    'Unused program contribution remains: '+value+'\n'+code);
  for (const value of retained) assert.ok(literals.includes(value),
    'Required program contribution missing: '+value+'\n'+code);
}
'''


def f13_execute(files, body):
    return f07_execute(files, F00_STRINGS_JS + F04_JS + F13_JS + body)


def f13_project(files, body):
    return f02_assert_completed(f13_execute(files, body))
