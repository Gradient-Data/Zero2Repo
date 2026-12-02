# feature: F13
"""Source-map readers and independent Revision 3 location checks."""
import base64
import json

from _helpers import support_file
from F08_helpers import rendering_probe


def inline_map(reference):
    """Decode the published base64 JSON data-URL form; malformed data fails."""
    prefix = 'data:application/json;charset=utf-8;base64,'
    assert reference.startswith(prefix)
    return json.loads(base64.b64decode(reference[len(prefix):], validate=True))


def sourcemap_prelude():
    return ('const {SourceMapConsumer, SourceMapGenerator} = oracleRequire(' +
                    json.dumps(str(support_file('F13_source_map.cjs'))) + ');\n' + r'''
function mapJSON(map) {
  assert.ok(map, 'requested map is present');
  const value = JSON.parse(map.toString());
  assert.equal(value.version, 3);
  return value;
}
function discovery(code) {
  return [...code.matchAll(/^\/\/# sourceMappingURL=(.+)$/gm)].map(m => m[1]);
}
function debugIdentifier(code) {
  const labels = [...code.matchAll(/^\/\/# debugId=(.+)$/gm)];
  assert.equal(labels.length, 1);
  assert.ok(labels[0][1].length);
  return labels[0][1];
}
function position(text, needle) {
  function tokens(code) {
    return babel.parse(code, {sourceType: 'module', tokens: true}).tokens
      .filter(t => t.type.label && t.type.label !== 'eof');
  }
  const input = tokens(text), wanted = tokens(needle);
  const key = t => JSON.stringify([t.type.label, t.type.label === 'name' ? '<identifier>' : t.value]);
  const matches = input.filter((token, i) => wanted.every((w, j) =>
    input[i + j] && key(input[i + j]) === key(w)));
  assert.equal(matches.length, 1, 'unique retained token sequence: ' + needle);
  return {line: matches[0].loc.start.line, column: matches[0].loc.start.column};
}
function traces(map, generated, needle, original, source, originalNeedle = needle, name) {
  const consumer = new SourceMapConsumer(map);
  const actual = consumer.originalPositionFor(position(generated, needle));
  const expected = position(original, originalNeedle);
  assert.equal(actual.line, expected.line);
  assert.equal(actual.column, expected.column);
  assert.ok(actual.source === source || actual.source?.endsWith('/' + source), JSON.stringify(actual));
  assert.equal(consumer.sourceContentFor(actual.source), original);
  if (name !== undefined) assert.equal(actual.name, name);
}
// Fixture maps express a simple independently known prefix insertion, not a
// reconstruction of Velora's transformation. Character mappings avoid relying
// on the bundler's chosen segment density.
function prefixMap(original, source, prefix, content = original, namedToken) {
  const generator = new SourceMapGenerator();
  let line = 1, column = 0;
  const offset = prefix.split('\n').length - 1;
  for (let i = 0; i < original.length; i++) {
    if (original[i] === '\n') { line++; column = 0; continue; }
    generator.addMapping({generated: {line: line + offset, column}, original: {line, column},
      source, ...(namedToken && original.startsWith(namedToken, i) ? {name: namedToken} : {})});
    column++;
  }
  generator.setSourceContent(source, content);
  return generator.toJSON();
}
''')


def sourcemap_probe(body):
    return rendering_probe(sourcemap_prelude() + body)
