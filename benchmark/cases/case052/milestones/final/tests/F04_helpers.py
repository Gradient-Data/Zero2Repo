# feature: F04
"""JSX runtime consumers layered on the existing real-product drivers."""

from F02_helpers import f02_assert_completed, f02_execute
from F03_helpers import f03_execute

F04_JS = r'''
// These are caller-supplied element factories, not replacements for translation.
function f04Element(tag, props, ...children) {
  return {tag, props:{...props}, children};
}
function f04Classic(code, supplied={}) {
  return execute(code, {React:{createElement:f04Element, Fragment:'fragment'}, ...supplied});
}
function f04Automatic(code, source, development=false, supplied={}) {
  const imports=[], calls=[];
  function element(tag, props, key) { return {tag, props, key}; }
  const runtime={Fragment:'fragment', jsx:element, jsxs:element,
    jsxDEV(tag,props,key,staticChildren,location,receiver) {
      const value=element(tag,props,key);
      calls.push({value,staticChildren,location,receiver});
      return value;
    }};
  const scope=executeCommonJS(code,{...supplied, require(name) {
    assert.equal(name,source+(development?'/jsx-dev-runtime':'/jsx-runtime'));
    imports.push(name);
    return runtime;
  }});
  return {scope,imports,calls};
}
'''


def f04_node(body):
    return f02_assert_completed(f02_execute(F04_JS + body))


def f04_project(files, body):
    return f02_assert_completed(f03_execute(files, F04_JS + body))
