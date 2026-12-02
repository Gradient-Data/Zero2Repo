# feature: F09
"""Acceptance tests for structured data and asset loading."""

import base64
import json

from _helpers import run_cli
from F02_helpers import F02_ROOT
from F05_helpers import f05_color, f05_declarations, f05_rules
from F09_helpers import f09_project


def test_json_values_named_exports_and_invalid_content():
    f09_project({}, r'''
const text=String.raw`{"nested":{"items":[true,false,null,{"text":"line\n\t\u0000\"\\\uD83D\uDE80"}]},
 "fraction":-12.375e2,"rounded":9007199254740993,"negativeZero":-0,
 "tiny":1e-400,"huge":1e400,"$ok":7,"_ok":8,"π":9,"not-an-identifier":10}`;
const expected=JSON.parse(text);
f06Put('value.json',text);
assert.deepEqual(await f07Answer("import value from './value.json';globalThis.answer=value"),expected);
const named=await f07Answer("import {nested,fraction,rounded,negativeZero,tiny,huge,$ok,_ok,π} from './value.json';globalThis.answer={nested,fraction,rounded,negativeZero,tiny,huge,$ok,_ok,π}");
for(const key of Object.keys(named)) assert.deepEqual(named[key],expected[key]);
assert.deepEqual(Object.keys(named).sort(),['nested','fraction','rounded','negativeZero','tiny','huge','$ok','_ok','π'].sort());
assert.ok(Object.is(named.negativeZero,-0));
// "__proto__" is an ordinary own key in JSON, and a repeated key keeps its last value.
for(const source of ['null','true','false','123.5','"\\uD834\\uDD1E"','[1,{"a":false},null]','{}',
  '{"__proto__":{"polluted":1},"kept":[{"__proto__":null}]}','{"twice":1,"twice":[2]}']) {
  const value=await f09TransformValue(source,'json');
  assert.deepEqual(plain(value),JSON.parse(source));
}
// Insignificant whitespace is allowed, and characters outside the JSON whitespace set
// remain string content. A lone surrogate escape is an ordinary ECMAScript string value.
assert.deepEqual(plain(await f09TransformValue(' \t\r\n[ 1 , 2 ]\n','json')),[1,2]);
assert.equal(await f09TransformValue('"\u2028\u2029"','json'),'\u2028\u2029');
assert.equal(await f09TransformValue('"\\uD800x"','json'),'\uD800x');
// The default export is the whole value even when a property is called "default".
f06Put('keys.json','{"default":3,"ok":5,"twice":1,"twice":[2]}');
assert.deepEqual(await f07Answer("import value,{ok,twice} from './keys.json';globalThis.answer={value,ok,twice}"),
  {value:{default:3,ok:5,twice:[2]},ok:5,twice:[2]});
// Arrays and primitives have a default export too, through a real import.
f06Put('list.json','[1,{"a":null}]');
assert.deepEqual(await f07Answer("import value from './list.json';globalThis.answer=value"),[1,{a:null}]);
// Files are held to the same grammar as supplied content.
for(const source of ['{"a":1,}','{"a":1} x','// note\n1']) {
  f06Put('broken.json',source);
  await rejected(()=>f07Build("import value from './broken.json';globalThis.answer=value"));
}
// Each rejection isolates a different violation of the complete JSON grammar.
for(const source of ['{"a":}', '[1,]', '{"a":1} {"b":2}', '01', '"unterminated', '{/*comment*/"a":1}',
  "{'a':1}", '{a:1}', 'NaN', '.5', '0x10', '"tab\there"', '',
  '{"a":1,}', '//note\n1', '+1', '1.', '1e', '1e+', '-', '-01', 'Infinity', 'undefined', '[1 2]', '[1,2', '{"a" 1}',
  '"\\x41"', '"\\q"', '"\\v"', '"\\0"', '"\\u12"', '"line\nbreak"', '1 2']) {
  await rejected(()=>api.transform(source,{loader:'json',logLevel:'silent'}));
}
''')


def test_content_interpretations_and_empty_modules():
    result = f09_project({}, r'''
const text='Hello, 世界\r\n"quoted"\t\\end\n';
f06Put('message.asset',text);
for(const loader of ['text','base64','binary','dataurl']) {
  const result=await f09Bundle("import value from './message.asset';globalThis.answer=value",{'.asset':loader});
  const value=f09Value(result);
  if(loader==='text') assert.equal(value,text);
  if(loader==='base64') assert.equal(value,Buffer.from(text).toString('base64'));
  if(loader==='binary') assert.deepEqual(Array.from(value),Array.from(Buffer.from(text)));
  if(loader==='dataurl') assert.deepEqual(f09DataURL(value).bytes,Buffer.from(text));
}
// A file's text loses a leading mark too, and its other interpretations keep the bytes.
f06Put('marked.asset',Buffer.concat([Buffer.from([0xef,0xbb,0xbf]),Buffer.from(text)]));
assert.equal(f09Value(await f09Bundle("import value from './marked.asset';globalThis.answer=value",{'.asset':'text'})),text);
// Bytes that are not valid UTF-8 survive reading from a file in every byte interpretation.
const raw=Buffer.from(Array.from({length:256},(_,i)=>i));
f06Put('raw.asset',raw);
const rawSource="import value from './raw.asset';globalThis.answer=value";
assert.equal(f09Value(await f09Bundle(rawSource,{'.asset':'base64'})),raw.toString('base64'));
assert.deepEqual(Array.from(f09Value(await f09Bundle(rawSource,{'.asset':'binary'}))),Array.from(raw));
assert.deepEqual(f09DataURL(f09Value(await f09Bundle(rawSource,{'.asset':'dataurl'}))).bytes,raw);
// Only one leading mark is removed; later marks are text.
assert.equal(await f09TransformValue('\uFEFF'+text+'\uFEFF','text'),text+'\uFEFF');
assert.equal(await f09TransformValue('\uFEFF\uFEFF'+text,'text'),'\uFEFF'+text);
// Invalid source must never be parsed or executed under the empty association.
f06Put('ignored.asset','this is not valid JavaScript @@@');
assert.equal(await f07Answer("import './ignored.asset';globalThis.answer=42",{loader:{'.asset':'empty'}}),42);
f06Put('ignored.asset','globalThis.assetExecuted=true;export const value=13;');
const emptySource="import * as ignored from './ignored.asset';globalThis.answer=[globalThis.assetExecuted,ignored.value,42]";
assert.deepEqual(await f07Answer(emptySource,{loader:{'.asset':'js'}}),[true,13,42]);
assert.deepEqual(await f07Answer(emptySource,{loader:{'.asset':'empty'}}),[undefined,undefined,42]);
for(const loader of ['file','copy']) {
  const result=await f09Bundle("import value from './message.asset';globalThis.answer=value",{'.asset':loader},
    loader==='copy'?{format:'esm'}:{});
  const assets=[...f09Outputs(result)].filter(([name])=>name!==path.join(project,'out/main.js'));
  assert.equal(assets.length,1);
  assert.deepEqual(assets[0][1],Buffer.from(text));
  if(loader==='file') assert.equal(path.resolve(project,'out',f09Value(result)),assets[0][0]);
  else {
    const ast=acorn.parse(f09Main(result),{ecmaVersion:'latest',sourceType:'module'});
    const imports=ast.body.filter(n=>n.type==='ImportDeclaration');
    assert.equal(imports.length,1);
    assert.equal(path.resolve(project,'out',imports[0].source.value),assets[0][0]);
  }
}
for(const [loader,source] of [
 ['js','export default 6*7'],['ts','const n:number=6;export default n*7'],
 ['jsx','export default <item value={42}/>'],['tsx','const n:number=42;export default <item value={n}/>'],
]) {
  const output=await api.transform(source,{loader,format:'cjs',jsxFactory:'make',target:'es2020'});
  const module={exports:{}};
  execute(output.code,{module,exports:module.exports,make:(tag,props)=>({tag,...props})});
  assert.deepEqual(plain(module.exports.default),loader.endsWith('x')?{tag:'item',value:42}:42);
}
const css=await api.transform('.asset { color: red; }',{loader:'css'});
console.log(JSON.stringify({css:css.code}));
''')
    rules = f05_rules(result["css"])
    assert len(rules) == 1
    assert rules[0][0] == (".", "asset")
    declarations = f05_declarations(rules[0][1])
    assert len(declarations) == 1 and declarations[0][0] == "color"
    assert f05_color(declarations[0][1]) == (1, 0, 0, 1)


def test_standard_base64_and_data_url_payloads_and_formats():
    # Python's standard-library RFC 4648 encoder is independent of the product.
    # These include every length remainder, padding, alphabet extremes, order,
    # and the full byte range. They are cases within one planned measurement.
    payloads = [b"", b"f", b"fo", b"foo", b"foob", b"fooba", b"foobar",
                bytes([251, 255, 239, 0, 128]), bytes(range(256)),
                'quotes " # % , ? + /\n世界'.encode(),
                # A leading UTF-8 byte-order mark is content for byte interpretations.
                b"\xef\xbb\xbfa"]
    vectors = [{"bytes": list(value), "base64": base64.b64encode(value).decode()}
               for value in payloads]
    f09_project({}, "const vectors=" + json.dumps(vectors) + ";\n" + r'''
for(const vector of vectors) {
  const bytes=Uint8Array.from(vector.bytes);
  assert.equal(await f09TransformValue(bytes,'base64'),vector.base64);
  const value=await f09TransformValue(bytes,'dataurl');
  assert.deepEqual(f09DataURL(value).bytes,Buffer.from(bytes));
  assert.deepEqual(Array.from(await f09TransformValue(bytes,'binary')),vector.bytes);
}
// MIME aliases that identify the same content format are equivalent. Do not
// constrain parameters, letter case, or the URL's choice of payload encoding.
const formats=[
 ['css',['text/css']],['js',['text/javascript','application/javascript','application/x-javascript','text/ecmascript','application/ecmascript']],
 ['html',['text/html']],['json',['application/json']],['md',['text/markdown','text/x-markdown']],
 ['xhtml',['application/xhtml+xml']],['xml',['text/xml','application/xml']],
 ['avif',['image/avif']],['gif',['image/gif']],['jpg',['image/jpeg']],
 ['png',['image/png']],['svg',['image/svg+xml']],['webp',['image/webp']],
 ['mp3',['audio/mpeg']],['eot',['application/vnd.ms-fontobject']],
 ['otf',['font/otf','application/x-font-opentype','application/font-sfnt']],
 ['sfnt',['font/sfnt','application/font-sfnt']],['ttf',['font/ttf','application/x-font-ttf','application/font-sfnt']],
 ['woff',['font/woff','application/font-woff','application/x-font-woff']],['woff2',['font/woff2']],['pdf',['application/pdf']],
 ['wasm',['application/wasm']],['webmanifest',['application/manifest+json']],
 ['jpeg',['image/jpeg']],
];
// Identical bytes deliberately prevent content sniffing from replacing the
// filename rule, including MPEG audio's unconditional filename attribution.
const bytes=Buffer.from([0,1,2,255,254,253,37,35,44]);
for(const [extension,types] of formats) {
  f06Put('format.'+extension,bytes);
  const result=await f09Bundle(`import value from './format.${extension}';globalThis.answer=value`,{['.'+extension]:'dataurl'});
  const decoded=f09DataURL(f09Value(result));
  assert.ok(types.includes(decoded.type),`Wrong content format for ${extension}: ${decoded.type}`);
  assert.deepEqual(decoded.bytes,bytes);
}
// The filename decides even when the bytes carry another format's signature.
for(const [extension,type,signature] of [
  ['mp3','audio/mpeg',Buffer.from('\x89PNG\r\n\x1a\n0000','latin1')],
  ['mp3','audio/mpeg',Buffer.from('GIF89a00000000')],
  ['png','image/png',Buffer.from('GIF89a00000000')],
]) {
  f06Put('signed.'+extension,signature);
  const decoded=f09DataURL(f09Value(await f09Bundle(`import value from './signed.${extension}';globalThis.answer=value`,{['.'+extension]:'dataurl'})));
  assert.equal(decoded.type,type);
  assert.deepEqual(decoded.bytes,signature);
}
''')


def test_emitted_url_values_and_copied_runtime_imports():
    f09_project({'payload.mjs': '// Preserve these bytes: 世界\r\nexport default {value:91};\n'}, r'''
const original=fs.readFileSync(path.join(project,'payload.mjs'));
const source="import value from './payload.mjs';export default value";
for(const loader of ['file','copy']) {
  const result=await f09Bundle(source,{'.mjs':loader},{format:'esm',outfile:'out/entry.mjs'});
  const files=f09Outputs(result);
  const entry=path.join(project,'out/entry.mjs');
  const assets=[...files].filter(([name])=>name!==entry);
  assert.equal(assets.length,1);
  assert.deepEqual(assets[0][1],original);
  const ast=acorn.parse(files.get(entry).toString(),{ecmaVersion:'latest',sourceType:'module'});
  const imports=ast.body.filter(n=>n.type==='ImportDeclaration');
  if(loader==='copy') {
    assert.equal(imports.length,1);
    assert.equal(path.resolve(path.dirname(entry),imports[0].source.value),assets[0][0]);
  }
  // Native ESM import observes the actual copied module, without replacing it
  // with a fabricated runtime value. Keep each build's consumer independent.
  const directory=fs.mkdtempSync(path.join(project,'consumer-'));
  for(const [name,bytes] of files) {
    const destination=path.join(directory,path.relative(path.join(project,'out'),name));
    fs.mkdirSync(path.dirname(destination),{recursive:true});fs.writeFileSync(destination,bytes);
  }
  const consumer=await import(require('node:url').pathToFileURL(path.join(directory,'entry.mjs')).href);
  if(loader==='file') {
    assert.equal(typeof consumer.default,'string');
    assert.equal(path.resolve(path.dirname(entry),consumer.default),assets[0][0]);
  } else assert.deepEqual(consumer.default,{value:91});
}
''')


def test_asset_naming_identity_reuse_prefix_and_collisions():
    f09_project({'src/deep/logo.asset': b'first\x00\xff'}, r'''
const source="import a from './src/deep/logo.asset';import b from './src/deep/logo.asset';globalThis.answer=[a,b]";
const options={outbase:'src',assetNames:'media/[dir]/[name]-[hash]-[ext]-tail',publicPath:'https://cdn.example/assets'};
async function observe() {
  const result=await f09Bundle(source,{'.asset':'file'},options);
  const assets=[...f09Outputs(result)].filter(([name])=>name!==path.join(project,'out/main.js'));
  assert.equal(assets.length,1);
  const urls=plain(f09Value(result));
  const relative=path.relative(path.join(project,'out'),assets[0][0]).split(path.sep).join('/');
  assert.equal(urls.length,2);
  assert.deepEqual(urls,['https://cdn.example/assets/'+relative,'https://cdn.example/assets/'+relative]);
  // The separator of the extension placeholder's rendering is not fixed.
  const parsed=/^media\/deep\/logo-(.+)-\.?asset-tail(?:\.asset)?$/.exec(relative);
  assert.ok(parsed,relative);
  const identity=parsed[1];
  assert.deepEqual(assets[0][1],fs.readFileSync(path.join(project,'src/deep/logo.asset')));
  return {relative,identity};
}
const first=await observe();
assert.deepEqual(await observe(),first);
f06Put('src/deep/logo.asset',Buffer.from([17,0,254,9]));
const changed=await observe();
assert.notEqual(changed.identity,first.identity);
assert.notEqual(changed.relative,first.relative);
f06Put('src/deep/logo.asset',Buffer.from([102,105,114,115,116,0,255]));
assert.deepEqual(await observe(),first);
// A prefix's own trailing separator is not doubled, and copied references take the prefix.
for(const [loader,extra] of [['file',{}],['copy',{format:'esm'}]]) {
  const result=await f09Bundle("import a from './src/deep/logo.asset';globalThis.answer=a",{'.asset':loader},
    {assetNames:'[name]-[hash]',publicPath:'https://cdn.example/assets/',...extra});
  const assets=[...f09Outputs(result)].filter(([name])=>name!==path.join(project,'out/main.js'));
  assert.equal(assets.length,1);
  const wanted='https://cdn.example/assets/'+path.basename(assets[0][0]);
  if(loader==='file') assert.equal(f09Value(result),wanted);
  else assert.deepEqual(acorn.parse(f09Main(result),{ecmaVersion:'latest',sourceType:'module'}).body
    .filter(n=>n.type==='ImportDeclaration').map(n=>n.source.value),[wanted]);
}
// Equal basenames with different contents get their own identities and bytes.
f06Put('first/twin.asset',Buffer.from([7,0,255]));
f06Put('second/twin.asset',Buffer.from([8,0,255]));
const twins=await f09Bundle("import a from './first/twin.asset';import b from './second/twin.asset';globalThis.answer=[a,b]",
  {'.asset':'file'},{assetNames:'[name]-[hash]'});
const twinURLs=f09Value(twins);
assert.notEqual(twinURLs[0],twinURLs[1]);
const twinFiles=f09Outputs(twins);
assert.deepEqual(twinFiles.get(path.resolve(project,'out',twinURLs[0])),Buffer.from([7,0,255]));
assert.deepEqual(twinFiles.get(path.resolve(project,'out',twinURLs[1])),Buffer.from([8,0,255]));
// The asset directory token follows the source directory and keeps equal names apart.
const placed=await f09Bundle("import a from './first/twin.asset';import b from './second/twin.asset';globalThis.answer=[a,b]",
  {'.asset':'file'},{assetNames:'[dir]/[name]'});
assert.deepEqual([...f09Outputs(placed).keys()].filter(n=>n!==path.join(project,'out/main.js'))
  .map(n=>n.replace(/\.asset$/,'')).sort(),
  [path.join(project,'out/first/twin'),path.join(project,'out/second/twin')]);
// Filesystem delivery of assets keeps exact bytes, also for bytes that are not UTF-8.
for(const loader of ['file','copy']) {
  await f09Bundle("import a from './first/twin.asset';console.log(a)",{'.asset':loader},
    {write:true,format:'esm',outfile:'disk-'+loader+'/main.js',assetNames:'[name]'});
  assert.deepEqual(fs.readFileSync(path.join(project,'disk-'+loader,f06DiskFiles('disk-'+loader).find(n=>n!=='main.js'))),
    Buffer.from([7,0,255]));
}
// The same destination is valid for equal bytes, then fails for unequal bytes.
f06Put('a/same.asset',Buffer.from([1,0,255]));
f06Put('b/same.asset',Buffer.from([1,0,255]));
const pair="import a from './a/same.asset';import b from './b/same.asset';globalThis.answer=[a,b]";
for(const loader of ['file','copy']) {
  const settings={assetNames:'[name]'};
  const same=await f09Bundle(pair,{'.asset':loader},settings);
  const assets=[...f09Outputs(same)].filter(([name])=>name!==path.join(project,'out/main.js'));
  assert.equal(assets.length,1);
  assert.deepEqual(assets[0][1],Buffer.from([1,0,255]));
  f06Put('b/same.asset',Buffer.from([2,0,255]));
  await rejected(()=>f09Bundle(pair,{'.asset':loader},settings));
  // Permission to overwrite does not excuse the collision, and nothing is delivered.
  await rejected(()=>f09Bundle(pair,{'.asset':loader},{...settings,allowOverwrite:true,write:true,outfile:'collided/main.js'}));
  assert.deepEqual(f06DiskFiles('collided'),[]);
  f06Put('b/same.asset',Buffer.from([1,0,255]));
}
''')


def test_unsupported_asset_delivery_is_refused():
    f09_project({'data.unknownkind': 'export default 29;', 'entry.js': "import data from './data.unknownkind';globalThis.answer=data"}, r'''
// A successful configured build first proves the input and driver are usable.
const source="import x from './data.unknownkind';globalThis.answer=x";
const bytes=Buffer.from('export default 29;');
assert.deepEqual(Array.from(await f07Answer(source,{loader:{'.unknownkind':'binary'},target:'es2020'})),Array.from(bytes));
// Valid source distinguishes an unsupported type from a JavaScript parse error.
assert.equal(await f07Answer(source,{loader:{'.unknownkind':'js'}}),29);
for(const loader of ['file','copy']) {
  await assert.rejects(()=>api.transform(Uint8Array.from([0,255,1]),{loader,logLevel:'silent'}),
    error=>error instanceof Error);
  await rejected(()=>f06Build({entryPoints:['entry.js'],bundle:true,loader:{'.unknownkind':loader}}));
  // The same input succeeds when only the missing destination is supplied.
  const result=await f06Build({entryPoints:['entry.js'],bundle:true,outdir:'out',loader:{'.unknownkind':loader}});
  const assets=[...f09Outputs(result)].filter(([name])=>!name.endsWith('/entry.js'));
  assert.equal(assets.length,1);
  assert.deepEqual(assets[0][1],bytes);
}
await rejected(()=>f06Build({entryPoints:['entry.js'],bundle:true,outdir:'out'}));
// Every way of reaching the file meets the same refusal.
f06Put('required.js',"globalThis.answer=require('./data.unknownkind')");
f06Put('sheet.css','.a { background-image: url(./data.unknownkind); }');
for(const entry of ['data.unknownkind','required.js','sheet.css']) {
  await rejected(()=>f06Build({entryPoints:[entry],bundle:true,outdir:'out'}));
}
await rejected(()=>f06Build({entryPoints:['data.unknownkind'],outdir:'out'}));
''')
    for loader in ('file', 'copy'):
        refused = run_cli([F02_ROOT / 'velnora', f'--loader={loader}'], cwd=F02_ROOT, stdin=b'payload')
        assert refused.returncode == 1
        assert refused.stdout == b''
