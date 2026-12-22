# feature: F14
"""Independent Babel JSX oracle and public build probes."""
import json
from _helpers import support_file
from F09_helpers import shaking_probe


def jsx_probe(body):
    prelude = 'const jsxOracle = oracleRequire(' + json.dumps(str(support_file('F14_babel.cjs'))) + ');\n'
    return shaking_probe(prelude + r'''
function jsxSyntax(code) {
  return babel.parse(code, {sourceType: 'module', plugins: ['jsx']}).program;
}
function lowerJsx(code, options = {}) {
  return jsxOracle.transform(code, {configFile: false, babelrc: false,
    plugins: [['transform-react-jsx', {runtime: 'classic', useSpread: true, ...options}]]}).code;
}
function element(type, props, ...children) {
  props = {...props};
  const key = props.key === undefined ? null : String(props.key);
  delete props.key;
  if (children.length === 1) props.children = children[0];
  if (children.length > 1) props.children = children;
  return {type, key, props};
}
const reactGlobal = {createElement: element, Fragment: 'fragment'};
const runtimeSource = `
export const Fragment = 'fragment';
export function createElement(type, props, ...children) {
  props = {...props};
  const key = props.key === undefined ? null : String(props.key);
  delete props.key;
  if (children.length === 1) props.children = children[0];
  if (children.length > 1) props.children = children;
  return {type, key, props};
}
export function jsx(type, props, key) {return createElement(type, {...props, ...(key === undefined ? {} : {key})});}
export const jsxs = jsx;
export default {createElement, Fragment};`;
const runtimes = {'react': runtimeSource, 'react/jsx-runtime': runtimeSource};
// A jsxImportSource value may name the runtime module itself or the package whose
// jsx-runtime entry is the runtime; a test supplies the same module under both.
function importSourceModules(source, code) {
  return {[source]: code, [source + '/jsx-runtime']: code};
}
async function jsxBuild(source, jsx, dependencies = {}, settings = {}) {
  return pluginBuild([virtual({entry: source, ...dependencies})],
    {...(jsx === undefined ? {} : {jsx}), ...settings});
}
function jsxRun(chunk, globals = {}, preserved = false) {
  const code = preserved ? lowerJsx(chunk.code) : chunk.code;
  return plain(execute({code}, {React: reactGlobal, ...globals}));
}
function classicOracle(source, globals = {}, options = {}) {
  return jsxRun({code: lowerJsx(source, options)}, globals);
}
function automaticOracle(source, globals = {}) {
  const code = lowerJsx(source, {runtime: 'automatic', importSource: 'oracle'});
  const result = jsxOracle.transform(code, {plugins: ['transform-modules-commonjs']}).code;
  const runtime = {jsx: (type, props, key) => element(type, {...props, ...(key === undefined ? {} : {key})}),
    Fragment: 'fragment', createElement: element};
  runtime.jsxs = runtime.jsx;
  return jsxRun({code: result}, {...globals, require: id => {
    assert.ok(['oracle', 'oracle/jsx-runtime'].includes(id)); return runtime;
  }});
}
''' + body)
