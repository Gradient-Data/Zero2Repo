# feature: F01
from F01_helpers import parser_probe


def test_F01_T01():
    parser_probe(r'''
const sources = [
  `import primary, { source as renamed } from 'input';
   import * as namespace from 'other'; import 'effects';
   export { renamed as visible }; export { item as remote } from 'third';
   export * from 'fourth'; export default function calculate({ x = 2 }, ...rest) {
     let total = x + rest.length;
     for (const value of rest) { if (value > 0) total += value; else continue; }
     return namespace.apply?.(primary, total) ?? false;
   }`,
  `export class Counter extends Base {
     #value = 3; static label = 'counter';
     static { this.ready = true; }
     constructor(v) { super(); this.#value = v; }
     get current() { return this.#value; }
     async change(delta = 1) { return await Promise.resolve(this.#value += delta); }
   }
   const [head, ...tail] = [1, 2, 3];
   const record = { head, ['key']: tail, ...other };
   const render = (v) => \`value: \${v}\`;
   function* values() { yield* tail; yield null; }`,
  `let count = 0;
   while (count < 3) count++; do { count--; } while (count > 1);
   for (let i = 0; i < 2; i++) { count *= 2; }
   for (const key in { a: 1 }) { count += key.length; }
   switch (count) { case 1: break; default: count = -1; }
   try { throw new Error('bad'); } catch (error) { count = error.message.length; }
   finally { count = count === 3 ? 8 : 9; }
   const flags = [true, false, null, 1.25, 'text'];
   const result = await import('dynamic');`
];
for (const [name, parse] of Object.entries(entries)) {
  for (const source of sources) {
    compareTree(await parse(source), acorn.parse(source, options));
  }
}
''')


def test_F01_T02():
    parser_probe(r'''
// Astral characters before and inside nodes separate UTF-16 from code-point
// and UTF-8 offsets; keep the Program's outer bounds unambiguous.
const source = 'const marker = "🧭"; /* spacing */\nconst greeting = "hi 🐙";\nexport function read(𝒙) { return greeting + 𝒙; }';
const expected = acorn.parse(source, options);
for (const parse of Object.values(entries)) {
  compareTree(await parse(source), expected, true);
}
''')


def test_F01_T03():
    parser_probe(r'''
const malformed = ['const count = ;', 'function broken(;) {}', '/* 🧭 */\nconst value = )'];
for (const parse of Object.values(entries)) {
  const valid = 'function read() { return 19; }';
  compareTree(await parse(valid), acorn.parse(valid, options));
  for (const source of malformed) {
    let expected;
    try { acorn.parse(source, options); } catch (error) { expected = error; }
    assert.ok(expected, 'oracle fixture must be invalid');
    await syntaxFailure(parse, source, expected.pos);
  }
  const source = '/* offset */\nreturn 6 * 7;';
  await syntaxFailure(parse, source, source.indexOf('return'));
  await syntaxFailure(parse, source, source.indexOf('return'), { allowReturnOutsideFunction: false });
  compareTree(await parse(source, { allowReturnOutsideFunction: true }),
    acorn.parse(source, { ...options, allowReturnOutsideFunction: true }));
  // Permissive returns must not turn malformed JavaScript into a success.
  await syntaxFailure(parse, 'return );', 7, { allowReturnOutsideFunction: true });
}
''')


def test_F01_T04():
    parser_probe(r'''
const jsxParser = acorn.Parser.extend(jsx());
const sources = [
  `const view = <Panel title="hello" enabled count={2 + step} {...props}>
    <ui.Icon code={'star'} />Hello 🧭 &amp; welcome{person.name}{children}
  </Panel>;`,
  `export default <><Header /><span>{ready ? <b>yes</b> : null}</span></>;`
];
for (const parse of Object.values(entries)) {
  const plain = 'export const answer = 31;';
  compareTree(await parse(plain, { jsx: true }), acorn.parse(plain, options));
  for (const source of sources) {
    await syntaxFailure(parse, source, source.indexOf('<'));
    await syntaxFailure(parse, source, source.indexOf('<'), { jsx: false });
    compareTree(await parse(source, { jsx: true }), jsxParser.parse(source, options), true);
  }
  const malformed = 'const view = <Panel></Other>;';
  await syntaxFailure(parse, malformed,
    [malformed.indexOf('</'), malformed.lastIndexOf('>') + 1], { jsx: true });
}
''')
