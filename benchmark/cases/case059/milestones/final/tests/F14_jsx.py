# feature: F14
from F14_helpers import jsx_probe


def test_F14_T01():
    assert jsx_probe(r'''
const source = 'exports.value = <section enabled>{3}</section>;';
for (const setting of [undefined, false])
  await requestFailure(() => jsxBuild(source, setting), 'PARSE_ERROR');
for (const setting of [{}, {mode: 'classic'}, {mode: 'automatic'}, {mode: 'preserve'}]) {
  const {chunk} = await jsxBuild(source, setting, runtimes);
  const preserved = setting.mode === 'preserve';
  assert.equal(nodes(jsxSyntax(chunk.code), 'JSXElement').length, preserved ? 1 : 0);
  assert.deepEqual(jsxRun(chunk, {}, preserved), classicOracle(source));
}
for (const setting of ['unknown-preset', {preset: 'unknown-preset'}, {mode: 'unknown-mode'}])
  await requestFailure(() => jsxBuild(source, setting), 'INVALID_OPTION');
''').value == {'type': 'boolean', 'value': True}


def test_F14_T02():
    assert jsx_probe(r'''
const source = `import first from 'first'; import second from 'second';
const Widget = 'entry-widget'; const UI = {Item: 'member'};
exports.value = <><Widget/><UI.Item/>{first}{second}<aside/></>;`;
const deps = {
 first: `const Widget = 'first-widget'; export default <Widget label="first"/>;`,
 second: `const Widget = 'second-widget'; export default <Widget label="second"/>;`
};
const {chunk} = await jsxBuild(source, 'preserve', deps);
const tree = jsxSyntax(chunk.code);
assert.equal(nodes(tree, 'JSXFragment').length, 1);
assert.equal(nodes(tree, 'JSXElement').length, 5);
assert.deepEqual(jsxRun(chunk, {}, true).value,
  element('fragment', null, element('entry-widget', null), element('member', null),
    element('first-widget', {label: 'first'}), element('second-widget', {label: 'second'}),
    element('aside', null)));
''').value == {'type': 'boolean', 'value': True}


def test_F14_T03():
    assert jsx_probe(r'''
const source = `<unused pure="yes"/>;
<effectful a={mark('attribute')}>{mark('child')}</effectful>;
exports.value = <kept/>;`;
for (const treeshake of [false, true]) {
  const {chunk} = await jsxBuild(source, 'preserve', {}, {treeshake});
  const tags = nodes(jsxSyntax(chunk.code), 'JSXOpeningElement').map(n => n.name.name);
  assert.ok(tags.includes('kept'));
  if (treeshake) assert.ok(!tags.includes('unused'));
  else assert.deepEqual(tags, ['unused', 'effectful', 'kept']);
  const trace = [];
  const result = jsxRun(chunk, {mark: v => {trace.push(v); return v;}}, true);
  assert.deepEqual(trace, ['attribute', 'child']);
  assert.deepEqual(result.value, element('kept', null));
}
''').value == {'type': 'boolean', 'value': True}


def test_F14_T04():
    assert jsx_probe(r'''
const source = `const Component = 'component'; const UI = {Item: 'member'};
exports.value = <><article flag a={mark('a')} {...spread()} a={mark('last')}>
  hello &amp; world<Component/><UI.Item value={7}/>{mark('child')}{9}
</article></>;`;
function observed(chunk, oracle = false, options = {}, globals = {}) {
  const trace = [];
  const env = {mark: v => {trace.push(v); return v;},
    spread: () => {trace.push('spread'); return {a: 'spread', b: 4};}, ...globals};
  return {value: oracle ? classicOracle(source, env, options) : jsxRun(chunk, env), trace};
}
const expected = observed(null, true);
for (const options of [{}, {mode: 'classic', importSource: 'library'},
  {mode: 'classic', factory: 'make', fragment: 'Frag'}]) {
  const {chunk} = await jsxBuild(source, options, {library: runtimeSource});
  assert.equal(nodes(jsxSyntax(chunk.code), 'JSXElement').length, 0);
  assert.deepEqual(observed(chunk, false, {}, {make: element, Frag: 'fragment'}), expected);
}
const rawSource = 'exports.value = <><item/><item a={null} flag/></>;';
const capture = (type, props, ...children) => ({type, props, children});
const raw = await jsxBuild(rawSource, {factory: 'capture', fragment: 'Frag'});
assert.deepEqual(jsxRun(raw.chunk, {capture, Frag: 'fragment'}),
 classicOracle(rawSource, {capture, Frag: 'fragment'}, {pragma: 'capture', pragmaFrag: 'Frag'}));
const collision = `import {React} from 'local'; exports.local = React;
exports.value = <div/>;`;
const {chunk} = await jsxBuild(collision, {}, {local: `export const React = 'local-binding';`});
assert.deepEqual(jsxRun(chunk), {local: 'local-binding', value: element('div', null)});
''').value == {'type': 'boolean', 'value': True}


def test_F14_T05():
    assert jsx_probe(r'''
const source = `const C = 'component';
exports.value = <><C key={mark('key')} {...spread()} value={mark('value')}>one{2}</C>
<C {...spread()} key={mark('fallback')} value={mark('tail')}/><single>child</single><empty/></>;`;
function observed(chunk) {
  const trace = [];
  const env = {mark: v => {trace.push(v); return v;},
    spread: () => {trace.push('spread'); return {key: 'spread-key', value: 'spread-value'};}};
  return {value: chunk ? jsxRun(chunk, {...env, React: undefined}) : automaticOracle(source, env), trace};
}
const expected = observed(null);
const {chunk} = await jsxBuild(source, {mode: 'automatic'}, runtimes);
assert.deepEqual(observed(chunk), expected);
// A custom fallback has a distinguishable result; the automatic runtime stays the same.
const fallback = `exports.value = <div {...{key: 'spread'}} key="chosen"/>;`;
const custom = `export function make(type, props) {return {custom: true, type, props};}`;
const built = await jsxBuild(fallback, {mode: 'automatic', factory: 'make', importSource: 'custom'},
  {...runtimes, custom});
assert.deepEqual(jsxRun(built.chunk).value, {custom: true, type: 'div', props: {key: 'chosen'}});
''').value == {'type': 'boolean', 'value': True}


def test_F14_T06():
    assert jsx_probe(r'''
const source = `exports.value = <><div {...{key: 'old'}} key="new">child</div></>;`;
const expected = classicOracle(source);
for (const preset of ['react', 'react-jsx', 'preserve', 'preserve-react']) {
  const {chunk} = await jsxBuild(source, preset, runtimes);
  const preserved = preset.startsWith('preserve');
  assert.equal(nodes(jsxSyntax(chunk.code), 'JSXElement').length, preserved ? 1 : 0);
  // For preserve-react the downstream transform must find the injected binding, with no global React.
  assert.deepEqual(jsxRun(chunk, preset !== 'preserve' ? {React: undefined} : {}, preserved), expected);
}
const selection = {
 react: `export default {createElement: () => 'classic-import'};`,
 'react/jsx-runtime': `export function jsx() {return 'automatic-runtime';}`
};
for (const [preset, expected] of [['react', 'classic-import'], ['react-jsx', 'automatic-runtime']]) {
 const {chunk} = await jsxBuild('exports.value = <div/>;', preset, selection);
 assert.equal(jsxRun(chunk, {React: undefined}).value, expected);
}
const override = await jsxBuild(source, {preset: 'react-jsx', mode: 'classic',
 factory: 'make', fragment: 'Frag', importSource: 'override'}, {
 override: `export const Frag = 'overridden'; export function make(type, props, ...children) {
 return {override: true, type, children};}`});
const result = jsxRun(override.chunk).value;
assert.equal(result.override, true);
assert.equal(result.type, 'overridden');
assert.equal(result.children[0].override, true);
assert.equal(result.children[0].type, 'div');
const runtimeOverride = await jsxBuild('exports.value = <div/>;',
 {preset: 'react-jsx', jsxImportSource: 'runtime'}, importSourceModules('runtime',
 `export function jsx(type, props) { return {runtimeOverride: true, type, props}; }`));
assert.deepEqual(jsxRun(runtimeOverride.chunk).value, {runtimeOverride: true, type: 'div', props: {}});
''').value == {'type': 'boolean', 'value': True}


def test_F14_T07():
    assert jsx_probe(r'''
const source = 'exports.value = <><part/></>;';
const library = `export const Frag = 'named-fragment';
export function make(type, props, ...children) {return {binding: 'named', type, children};}
export default {Frag: 'default-fragment', make(type, props, ...children) {
return {binding: 'default', type, children};}};`;
for (const [factory, fragment, binding, type] of [
 ['make', 'Frag', 'named', 'named-fragment'],
 ['Lib.make', 'Lib.Frag', 'default', 'default-fragment']]) {
 const {chunk} = await jsxBuild(source, {mode: 'classic', factory, fragment, importSource: 'library'}, {library});
 assert.deepEqual(jsxRun(chunk).value, {binding, type, children: [{binding, type: 'part', children: []}]});
}
''').value == {'type': 'boolean', 'value': True}


def test_F14_T08():
    assert jsx_probe(r'''
await requestFailure(() => jsxBuild('exports.value = <div/>;',
 {mode: 'preserve', importSource: 'library'}, {library: runtimeSource}), 'INVALID_OPTION');
for (const [source, options, dependency, binding] of [
 ['exports.value = <div/>;', {mode: 'classic', factory: 'make', importSource: 'library'}, 'library', 'make'],
 ['exports.value = <div/>;', {mode: 'automatic', jsxImportSource: 'library'}, 'library', 'jsx'],
 ['exports.value = <div>one{2}</div>;', {mode: 'automatic', jsxImportSource: 'library'}, 'library', 'jsxs'],
 ['exports.value = <>child</>;', {mode: 'automatic', jsxImportSource: 'library'}, 'library', 'Fragment']]) {
 const available = ['default', 'createElement', 'Fragment', 'jsx', 'jsxs'].filter(name => name !== binding);
 const lacking = `export {${available.join(',')}} from 'implementation';`;
 const exporters = options.jsxImportSource ? [dependency, dependency + '/jsx-runtime'] : [dependency];
 const error = await requestFailure(() => jsxBuild(source, options, {
  ...(options.jsxImportSource ? importSourceModules(dependency, lacking) : {[dependency]: lacking}),
  implementation: runtimeSource
 }), 'MISSING_JSX_EXPORT');
 assert.ok(error.names !== undefined || error.binding !== undefined);
 if(error.names !== undefined) assert.deepEqual(error.names, [binding]);
 if(error.binding !== undefined) assert.equal(error.binding, binding);
 assert.ok(exporters.includes(error.exporter), error.exporter);
 const complete = runtimeSource + '\nexport const make = createElement;';
 const good = await jsxBuild(source, options,
  options.jsxImportSource ? importSourceModules(dependency, complete) : {[dependency]: complete});
 assert.deepEqual(jsxRun(good.chunk), classicOracle(source));
}
const control = await jsxBuild('exports.value = <><div/></>;',
 {mode: 'preserve', factory: 'React.createElement', fragment: 'React.Fragment', importSource: 'library'}, {library: runtimeSource});
assert.deepEqual(jsxRun(control.chunk, {React: undefined}, true).value,
 element('fragment', null, element('div', null)));
''').value == {'type': 'boolean', 'value': True}
