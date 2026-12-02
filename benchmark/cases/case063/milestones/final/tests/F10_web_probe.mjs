// feature: F10
import assert from 'node:assert/strict';
import { Parser, Language, Query } from '/app/lib/binding_web/web-quorvex.js';

await Parser.init();
const language = await Language.load(process.argv[2]);
const parser = new Parser();
parser.setLanguage(language);
const tree = parser.parse('let alpha = alpha; let beta = gamma;');
const scenario = process.argv[3];
if (scenario === 'whole-text') {
  for (const [literal, expected] of [['let alpha = alpha;', 1], ['let alpha=alpha;', 0], ['Let alpha = alpha;', 0]]) {
    const q = new Query(language, `((statement) @item (#eq? @item "${literal}") (#match? @item "alpha"))`);
    assert.equal(q.matches(tree.rootNode).length, expected);
  }
} else if (scenario === 'invalid') {
  new Query(language, '((binding) @name (#eq? @name alpha))');
  for (const condition of ['#eq? @name', '#eq? @name alpha extra', '#not-eq? alpha @name', '#match? @name', '#match? @name alpha extra', '#match? alpha alpha', '#not-match? @name @name', '#any-of?', '#any-of? alpha', '#any-of? @name @name', '#not-any-of? @name @name', '#match? @name "["']) {
    assert.throws(() => new Query(language, `((binding) @name (${condition}))`));
  }
} else if (scenario === 'metadata') {
  const q = new Query(language, '((binding) @name (#set! role definition) (#is? local) (#is-not? external) (#custom? @name value))');
  assert.equal(q.setProperties[0].role, 'definition');
  assert.equal(q.assertedProperties[0].local, null);
  assert.equal(q.refutedProperties[0].external, null);
  const predicates = q.predicatesForPattern(0);
  assert.equal(predicates.length, 1);
  assert.equal(predicates[0].operator, 'custom?');
  assert.deepEqual(predicates[0].operands.map(({type, name, value}) => [type, name ?? value]), [['capture', 'name'], ['string', 'value']]);
  assert.equal(q.matches(tree.rootNode).length, 2);
} else if (scenario === 'equality') {
  for (const [condition, expected] of [['#eq? @a @b', ['alpha']], ['#not-eq? @a @b', ['beta']]]) {
    const q = new Query(language, `((statement item: (binding) @a value: (identifier) @b) (${condition}))`);
    assert.deepEqual(q.matches(tree.rootNode).map(m => m.captures.find(c => c.name === 'a').node.text), expected);
  }
  for (const [condition, expected] of [
    ['#eq? @name alpha', 0], ['#not-eq? @name zeta', 1],
    ['#any-eq? @name alpha', 1], ['#any-not-eq? @name alpha', 1],
  ]) {
    const q = new Query(language, `((document (statement item: (binding) @name)+) (${condition}))`);
    assert.equal(q.matches(tree.rootNode).length, expected);
  }
} else {
  const cases = scenario === 'membership' ? [
    ['#any-of? @name alpha gamma', ['alpha']],
    ['#not-any-of? @name alpha gamma', ['beta']],
    ['#any-of? @name delta', []],
  ] : [
    ['#match? @name "^a"', ['alpha']],
    ['#not-match? @name "^a"', ['beta']],
  ];
  for (const [condition, expected] of cases) {
    const q = new Query(language, `((binding) @name (${condition}))`);
    assert.deepEqual(q.matches(tree.rootNode).map(m => m.captures[0].node.text), expected);
  }
  if (scenario === 'regex') {
    for (const [condition, expected] of [
      ['#match? @name "^a"', 0], ['#not-match? @name "^z"', 1],
      ['#any-match? @name "^a"', 1], ['#any-not-match? @name "^a"', 1],
    ]) {
      const q = new Query(language, `((document (statement item: (binding) @name)+) (${condition}))`);
      assert.equal(q.matches(tree.rootNode).length, expected);
    }
  }
}
