# feature: F01
"""Parser probes and independent, vendored Acorn 8 / Acorn JSX 5 oracles."""

import json

from _helpers import run_observation, support_file


def parser_probe(body):
    """Run assertions through public standalone parser entries; crashes fail."""
    prelude = r'''
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { parseAst, parseAstAsync } from 'velora/parseAst';
const require = createRequire(import.meta.url);
'''
    prelude += 'const acorn = require(' + json.dumps(str(support_file('F01_acorn.cjs'))) + ');\n'
    prelude += 'const jsx = require(' + json.dumps(str(support_file('F01_acorn_jsx.cjs'))) + ');\n'
    prelude += r'''
const entries = {
  parseAst(source, parsingOptions) {
    const tree = parseAst(source, parsingOptions);
    assert.equal(tree.type, 'Program', 'immediate parsing returns a tree directly');
    return tree;
  },
  parseAstAsync(source, parsingOptions) {
    const request = parseAstAsync(source, parsingOptions);
    assert.equal(typeof request?.then, 'function', 'asynchronous parsing returns an awaitable request');
    return request;
  }
};
const options = { ecmaVersion: 2022, sourceType: 'module' };
// Compare semantic ESTree fields supplied by the independent oracle. Optional
// representation fields, raw spelling and locations are not semantic content.
function compareTree(actual, expected, ranges = false, path = 'Program') {
  if (Array.isArray(expected)) {
    assert.ok(Array.isArray(actual), path);
    assert.equal(actual.length, expected.length, path);
    expected.forEach((value, index) => compareTree(actual[index], value, ranges, `${path}[${index}]`));
  } else if (expected !== null && typeof expected === 'object') {
    assert.ok(actual !== null && typeof actual === 'object', path);
    for (const [field, value] of Object.entries(expected)) {
      if (['raw', 'loc', 'range', 'parenthesized'].includes(field)) continue;
      if (!ranges && ['start', 'end'].includes(field)) continue;
      compareTree(actual[field], value, ranges, `${path}.${field}`);
    }
  } else {
    assert.equal(actual, expected, path);
  }
}
async function syntaxFailure(parse, source, position, parsingOptions) {
  let outcome;
  try { outcome = { tree: await parse(source, parsingOptions) }; }
  catch (error) { outcome = { error }; }
  assert.ok(outcome.error, 'source must be refused');
  assert.equal(outcome.error.code, 'PARSE_ERROR');
  if (Array.isArray(position)) {
    assert.ok(Number.isInteger(outcome.error.pos));
    assert.ok(outcome.error.pos >= position[0] && outcome.error.pos <= position[1],
      'failure position identifies the offending syntax');
  } else {
    assert.equal(outcome.error.pos, position);
  }
}
'''
    result = run_observation('node', body + '\nreturn success(true);',
                             imports=prelude, timeout=30)
    assert result.status == 'success'
    assert result.value == {'type': 'boolean', 'value': True}
