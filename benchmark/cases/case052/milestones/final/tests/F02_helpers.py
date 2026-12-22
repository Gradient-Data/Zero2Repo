# feature: F02
"""Real-process and independent JavaScript observation tools for F02."""

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from _helpers import CommandResult, parse_json, run_command

F02_ROOT = Path(os.environ.get("VELNORA_BINARY", "/app/velnora")).parent

F02_JS = r'''
const assert = require('node:assert/strict');
const vm = require('node:vm');
const api = require('./npm/velnora');
// Node ships Acorn independently of the product. Fail if it is unavailable.
const parserModule = {exports:{}};
new Function('exports', 'module',
  process.binding('natives')['internal/deps/acorn/acorn/dist/acorn']
)(parserModule.exports, parserModule);
const acorn = parserModule.exports;
function compatible(code, edition, sourceType='script') {
  try { acorn.parse(code, {ecmaVersion:edition, sourceType}); }
  catch(e) { throw new Error('Incompatible output for edition '+edition+'\n'+code, {cause:e}); }
}
function noSyntax(code, feature) {
  const forbidden={
    'arrow': n=>n.type==='ArrowFunctionExpression',
    'exponent-operator': n=>n.type==='BinaryExpression' && n.operator==='**',
    'object-rest-spread': (n,p)=> (n.type==='SpreadElement' && p.type==='ObjectExpression') || (n.type==='RestElement' && p.type==='ObjectPattern'),
    'optional-chain': n=>n.type==='ChainExpression',
    'nullish-coalescing': n=>n.type==='LogicalExpression' && n.operator==='??',
    'logical-assignment': n=>n.type==='AssignmentExpression' && ['&&=','||=','??='].includes(n.operator),
    'async-await': n=>n.async===true || n.type==='AwaitExpression',
    'class-field': n=>n.type==='PropertyDefinition' && n.key.type!=='PrivateIdentifier',
    'class-private-field': n=>n.type==='PropertyDefinition' && n.key.type==='PrivateIdentifier',
    'class-static-blocks': n=>n.type==='StaticBlock',
  }[feature];
  function visit(n,p={}) {
    if (!n || typeof n!=='object') return;
    assert.equal(forbidden(n,p),false,'Unsupported syntax remains: '+feature);
    for (const value of Object.values(n)) {
      if (Array.isArray(value)) {for(const child of value) visit(child,n);}
      else if (value && typeof value==='object') visit(value,n);
    }
  }
  visit(acorn.parse(code,{ecmaVersion:'latest'}));
}
function execute(code, supplied={}) {
  const scope = {...supplied};
  vm.runInNewContext(code, scope, {timeout:2000});
  return scope;
}
function executeCommonJS(code, supplied={}) {
  const module={exports:{}};
  return execute(code, {module, exports:module.exports, ...supplied});
}
function plain(value) { return structuredClone(value); }
async function rejected(operation) {
  let error;
  try { await operation(); } catch (e) { error=e; }
  assert.ok(error instanceof Error, 'Expected an API failure');
  assert.ok(Array.isArray(error.errors) && error.errors.length > 0,
    'Expected programmatic error diagnostics');
  return error;
}
'''


@dataclass(frozen=True)
class F02Run:
    """One Node run of a test body, with the token printed only on completion."""

    result: CommandResult
    token: str


def f02_execute(body: str, *, timeout: float = 60.0) -> F02Run:
    """Run a body with the real Node API and capture its channels and exit status.

    The body counts as completed only when it ran to its end: a fresh token is
    written to stderr after the last statement. An early process exit or a
    promise that never settles (Node then exits 0 on an empty event loop)
    leaves the token unwritten.
    """
    token = "f02-body-completed-" + secrets.token_hex(16)
    script = F02_JS + "\n(async () => {\n" + body + r'''
})().then(() => { process.stderr.write('\n''' + token + r'''\n'); },
          e => { console.error(e); process.exitCode=1; });
'''
    result = run_command(["node", "-e", script], cwd=F02_ROOT, timeout=timeout)
    return F02Run(result, token)


def f02_assert_completed(run: F02Run):
    """Fail unless every statement of the body ran; return its JSON stdout, if any."""
    stderr = run.result.stderr.decode(errors="replace")
    assert run.result.returncode == 0, stderr
    assert run.token in stderr.splitlines(), (
        "The test body did not run to its end (early exit or a promise that never settled)\n"
        + stderr)
    return parse_json(run.result.stdout) if run.result.stdout else None


def f02_node(body: str, *, timeout: float = 60.0):
    """Run assertions with the real Node API; retain stderr on all failures."""
    return f02_assert_completed(f02_execute(body, timeout=timeout))
