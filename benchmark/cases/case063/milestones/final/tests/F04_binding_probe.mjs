// feature: F04
import assert from 'node:assert/strict';
import { Parser, Language } from '/app/lib/binding_web/web-quorvex.js';

await Parser.init();
const parser = new Parser();
assert.equal(parser.parse('a=x;'), null);
parser.setLanguage(await Language.load(process.argv[2]));
const source = 'a=é😀;\nb=ok;';
const tree = parser.parse(index => source.slice(index, index + 3));
assert.ok(tree);
const root = tree.rootNode;
assert.equal(root.hasError, false);
console.log(root.toString());
const first = root.namedChild(0).namedChild(1);
const second = root.namedChild(1).namedChild(1);
assert.deepEqual([first.startIndex, first.endIndex, first.startPosition, first.endPosition],
                 [2, 5, {row: 0, column: 2}, {row: 0, column: 5}]);
assert.deepEqual([second.startIndex, second.endIndex, second.startPosition, second.endPosition],
                 [9, 11, {row: 1, column: 2}, {row: 1, column: 4}]);
