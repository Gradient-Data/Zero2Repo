# feature: F03
"""Project fixtures and runtime probes for TypeScript acceptance tests."""

import json

from _helpers import temporary_project
from F02_helpers import f02_assert_completed, f02_execute

F03_FIELD_PROBE = r'''
var writes = [];
class Parent { set item(value) { writes.push(value); } }
class Child extends Parent { item: number = 17; empty: number; }
var instance = new Child();
globalThis.answer = [writes, Object.hasOwn(instance, 'item'),
  Object.hasOwn(instance, 'empty'), instance.item,
  (function() { return this === undefined; })()];
'''

F03_JS = r'''
async function f03Transform(source, options={}, supplied={}) {
  const result = await api.transform(source, {loader:'ts', target:'es2020', ...options});
  return {result, scope:execute(result.code, supplied)};
}
async function f03Build(entry, options={}) {
  return await api.build({absWorkingDir:project, entryPoints:[entry],
    write:false, target:'es2020', logLevel:'silent', ...options});
}
async function f03Run(entry, options={}, supplied={}) {
  const result = await f03Build(entry, options);
  assert.equal(result.outputFiles.length, 1);
  return {result, scope:execute(result.outputFiles[0].text, supplied)};
}
'''


def f03_execute(files, body, *, timeout=60.0):
    """Run the real API against a temporary, fully specified project tree."""
    with temporary_project(files, prefix="f03-") as project:
        return f02_execute("const project=" + json.dumps(str(project)) + ";\n" + F03_JS + body, timeout=timeout)


def f03_project(files, body):
    """Fail unless the body's assertions all ran against the project tree."""
    return f02_assert_completed(f03_execute(files, body))


def f03_node(body):
    """Extend the earlier feature's API runner without duplicating its driver."""
    return f02_assert_completed(f02_execute(F03_JS + body))
