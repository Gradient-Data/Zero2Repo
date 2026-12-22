# feature: F12
"""Independent syntax observations for compile-time customization tests."""

from F02_helpers import f02_assert_completed
from F07_helpers import f07_execute


F12_JS = r'''
function f12DebuggerCount(code) {
  const ast=acorn.parse(code,{ecmaVersion:'latest',sourceType:'script'});
  let count=0;
  function visit(node) {
    if (!node || typeof node!=='object') return;
    if (node.type==='DebuggerStatement') count++;
    for (const value of Object.values(node)) {
      if (Array.isArray(value)) value.forEach(visit);
      else if (value && typeof value==='object') visit(value);
    }
  }
  visit(ast);
  return count;
}
'''


def f12_execute(files, body):
    return f07_execute(files, F12_JS + body)


def f12_project(files, body):
    return f02_assert_completed(f12_execute(files, body))
