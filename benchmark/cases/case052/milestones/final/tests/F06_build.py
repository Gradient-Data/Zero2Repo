# feature: F06
"""Acceptance tests for build inputs, naming, and output delivery."""

import base64

from _helpers import run_cli, run_command, temporary_project
from F02_helpers import F02_ROOT, f02_node
from F05_helpers import f05_tokens
from F06_helpers import f06_css_dimensions, f06_go, f06_project


def test_f06_t01_files_supplied_source_and_independent_entries():
    f06_project({
        "selected/main.js": 'import {value} from "./dep.js"; globalThis.answer=value+4;',
        "selected/dep.js": "export const value=23;",
        "denied.js": "globalThis.answer=91;",
    }, r'''
const stdin={contents:'import {value} from "./dep.js"; const n:number=value*2; globalThis.answer=n;',
  loader:'ts', sourcefile:'memory.ts', resolveDir:path.join(project,'selected')};
// Omitted bundling and explicit false must both retain the dependency reference.
for (const bundling of [{}, {bundle:false}, {bundle:true}]) {
  for (const selection of [
    {entryPoints:['main.js']}, {stdin}, {entryPoints:['main.js'],stdin},
  ]) {
    const result=await f06Build({absWorkingDir:path.join(project,'selected'),
      outdir:'../out', format:'cjs', ...bundling, ...selection});
    const files=f06Files(result);
    const expected=[];
    if (selection.entryPoints) expected.push(['out/main.js',27]);
    if (selection.stdin) expected.push(['out/stdin.js',46]);
    assert.deepEqual([...files.keys()].sort(),expected.map(x=>x[0]).sort());
    for (const [name,value] of expected) {
      const references=[];
      const answer=f06Answer(files.get(name),{require(name) {
        references.push(name); assert.equal(name,'./dep.js'); return {value:23};
      }},'cjs');
      assert.equal(answer,value);
      assert.deepEqual(references,bundling.bundle ? [] : ['./dep.js']);
    }
  }
}
await rejected(()=>f06Build({entryPoints:['missing.js']}));
fs.chmodSync(path.join(project,'denied.js'),0);
try { await rejected(()=>f06Build({entryPoints:['denied.js']})); }
finally { fs.chmodSync(path.join(project,'denied.js'),0o600); }
''')


def test_f06_t02_content_interpretations_and_disabled_association():
    css = f06_project({
        "plain.js": "globalThis.answer=6*7;",
        "view.jsx": "globalThis.answer=<card size={9}/>;",
        "typed.ts": "const n:number=31; globalThis.answer=n;",
        "view.tsx": "const n:number=12; globalThis.answer=<card size={n}/>;",
        "style.css": ".panel { width: 17px; }",
        "scope.module.css": ".panel { width: 19px; }",
        "css-entry.js": 'import names from "./scope.module.css"; globalThis.answer=names;',
        "local-entry.js": 'import names from "./style.css"; globalThis.answer=names;',
        "data.json": '{"nested":[true,19,"value"]}',
        "words.txt": "first\nsecond Ω\n",
        "bare": "globalThis.answer=13+8;",
        "override.js": "const n:number=37; globalThis.answer=n;",
    }, r'''
for (const [entry,wanted] of [['plain.js',42],['typed.ts',31],['bare',21]]) {
  const r=await f06Build({entryPoints:[entry]});
  assert.equal(r.outputFiles.length,1);
  assert.equal(f06Answer(r.outputFiles[0]),wanted);
}
for (const [entry,wanted] of [['view.jsx',9],['view.tsx',12]]) {
  const r=await f06Build({entryPoints:[entry],jsxFactory:'element'});
  assert.deepEqual(plain(f06Answer(r.outputFiles[0],{
    element:(tag,props)=>({tag,props})})),{tag:'card',props:{size:wanted}});
}
const json=await f06Build({entryPoints:['data.json'],format:'cjs'});
assert.deepEqual(f06Exports(json.outputFiles[0]),{nested:[true,19,'value']});
const text=await f06Build({entryPoints:['words.txt'],format:'cjs'});
assert.equal(f06Exports(text.outputFiles[0]),'first\nsecond Ω\n');
await rejected(()=>f06Build({entryPoints:['override.js']}));
const overridden=await f06Build({entryPoints:['override.js'],loader:{'.js':'ts'}});
assert.equal(f06Answer(overridden.outputFiles[0]),37);
const memory=await f06Build({stdin:{contents:'const n:number=41; globalThis.answer=n;',loader:'ts'}});
assert.equal(f06Answer(memory.outputFiles[0]),41);
// Each designation selects its interpretation for supplied content, not just "ts".
const suppliedText='{"a":[1]}';
for (const [loader,wanted] of [
  ['json',{a:[1]}], ['text',suppliedText], ['base64',Buffer.from(suppliedText).toString('base64')],
]) {
  const r=await f06Build({stdin:{contents:suppliedText,loader},format:'cjs'});
  assert.deepEqual(f06Exports(r.outputFiles[0]),wanted);
}
for (const loader of ['jsx','tsx']) {
  const source=(loader==='tsx'?'const n:number=5;':'const n=5;')+'globalThis.answer=<card size={n}/>;';
  const r=await f06Build({stdin:{contents:source,loader},jsxFactory:'element'});
  assert.deepEqual(plain(f06Answer(r.outputFiles[0],{element:(tag,props)=>({tag,props})})),{tag:'card',props:{size:5}});
}
await rejected(()=>f06Build({stdin:{contents:'const n:number=5;',loader:'js'}}));
await rejected(()=>f06Build({stdin:{contents:'{"a":}',loader:'json'}}));
const emptied=await f06Build({stdin:{contents:'this is not valid source @@@',loader:'empty'},format:'cjs'});
assert.deepEqual(f06Exports(emptied.outputFiles[0]),{});
const suppliedCSS={};
for (const loader of ['css','global-css']) {
  suppliedCSS[loader]=(await f06Build({stdin:{contents:'.panel { width: 21px; }',loader}})).outputFiles[0].text;
}
// The more specific association is the one a caller overrides.
const globalChosen=await f06Build({entryPoints:['css-entry.js'],bundle:true,outdir:'out',loader:{'.module.css':'global-css'}});
const globalFiles=f06Files(globalChosen);
assert.deepEqual(plain(f06Answer(globalFiles.get('out/css-entry.js'))),{});
const globalCSS=await f06Build({entryPoints:['style.css']});
const localCSS=await f06Build({entryPoints:['css-entry.js'],bundle:true,outdir:'out'});
const files=f06Files(localCSS);
const names=plain(f06Answer(files.get('out/css-entry.js')));
assert.equal(typeof names.panel,'string');
// The "local-css" designation turns an ordinary stylesheet into a scoped module.
const chosen=await f06Build({entryPoints:['local-entry.js'],bundle:true,outdir:'out',loader:{'.css':'local-css'}});
const chosenFiles=f06Files(chosen);
const chosenNames=plain(f06Answer(chosenFiles.get('out/local-entry.js')));
assert.deepEqual(Object.keys(chosenNames),['panel']);
assert.equal(typeof chosenNames.panel,'string');
console.log(JSON.stringify({css:globalCSS.outputFiles[0].text,suppliedCSS,
  globalChosenCSS:globalFiles.get('out/css-entry.css').text,
  localCSS:files.get('out/css-entry.css').text,localName:names.panel,
  chosenCSS:chosenFiles.get('out/local-entry.css').text,chosenName:chosenNames.panel}));
''')
    assert f06_css_dimensions(css["css"]) == [(f05_tokens(".panel"), [("width", 17)])]
    assert f06_css_dimensions(css["globalChosenCSS"]) == [(f05_tokens(".panel"), [("width", 19)])]
    for loader in ("css", "global-css"):
        assert f06_css_dimensions(css["suppliedCSS"][loader]) == [(f05_tokens(".panel"), [("width", 21)])]
    local_rules = f06_css_dimensions(css["localCSS"])
    assert local_rules == [(f05_tokens("." + css["localName"]), [("width", 19)])]
    assert f06_css_dimensions(css["chosenCSS"]) == [(f05_tokens("." + css["chosenName"]), [("width", 17)])]

    disabled = f06_go(r'''
package main
import ("encoding/json"; "os"; "path/filepath"; "github.com/velnora-maintainers/velnora/pkg/api")
func main() {
  root:=os.Args[1]
  options:=api.BuildOptions{AbsWorkingDir:root, EntryPoints:[]string{"words.txt"}, LogLevel:api.LogLevelSilent}
  enabled:=api.Build(options)
  options.Loader=map[string]api.Loader{".txt":api.LoaderNone}
  disabled:=api.Build(options)
  // An import reaches the disabled type just as an entry does.
  imports:=api.BuildOptions{AbsWorkingDir:root, EntryPoints:[]string{"uses.js"}, Bundle:true, LogLevel:api.LogLevelSilent}
  importEnabled:=api.Build(imports)
  imports.Loader=map[string]api.Loader{".txt":api.LoaderNone}
  importDisabled:=api.Build(imports)
  json.NewEncoder(os.Stdout).Encode(map[string]interface{}{
    "enabled":enabled,"disabled":disabled,"importEnabled":importEnabled,"importDisabled":importDisabled,
    "input":filepath.Join(root,"words.txt")})
}
''', {"words.txt": "actual text", "uses.js": 'import words from "./words.txt"; console.log(words);'})
    assert not disabled["enabled"]["Errors"]
    assert len(disabled["enabled"]["OutputFiles"]) == 1
    assert disabled["disabled"]["Errors"]
    assert not disabled["disabled"]["OutputFiles"]
    assert not disabled["importEnabled"]["Errors"]
    assert disabled["importDisabled"]["Errors"]
    assert not disabled["importDisabled"]["OutputFiles"]


def test_f06_t03_ordinary_recursive_and_unmatched_entry_patterns():
    f06_project({
        "src/alpha.js": "globalThis.answer=11;",
        "src/beta.js": "globalThis.answer=22;",
        "src/nested/gamma.js": "globalThis.answer=33;",
        "src/nested/deep/delta.js": "globalThis.answer=44;",
        "src/ignored.txt": "not a JavaScript entry",
        "src/alpha.js.txt": "the whole name has to match the pattern",
        "elsewhere/other.js": "globalThis.answer=55;",
    }, r'''
for (const [pattern,expected] of [
  ['src/*.js',{'out/alpha.js':11,'out/beta.js':22}],
  ['src/a*.js',{'out/alpha.js':11}],
  // The fixed text after the wildcard must also match, and a leading "./" is ordinary.
  ['src/*ta.js',{'out/beta.js':22}],
  ['./src/a*.js',{'out/alpha.js':11}],
  ['**/g*.js',{'out/gamma.js':33}],
  ['src/**/deep/*.js',{'out/delta.js':44}],
  ['src/**/d*.js',{'out/delta.js':44}],
  ['src/**/*.js',{'out/alpha.js':11,'out/beta.js':22,
    'out/nested/gamma.js':33,'out/nested/deep/delta.js':44}],
]) {
  const r=await f06Build({entryPoints:[pattern],outdir:'out'});
  assert.deepEqual(r.warnings,[]);
  const actual=Object.fromEntries([...f06Files(r)].map(([name,file])=>[name,f06Answer(file)]));
  assert.deepEqual(actual,expected);
}
const unmatched=await f06Build({entryPoints:['src/*.absent'],outdir:'out'});
assert.deepEqual(unmatched.outputFiles,[]);
assert.ok(unmatched.warnings.some(w=>w.id==='empty-glob'));
await rejected(()=>f06Build({entryPoints:['unavailable/*.js'],outdir:'out'}));
const recursiveUnmatched=await f06Build({entryPoints:['src/**/*.absent'],outdir:'out'});
assert.deepEqual(recursiveUnmatched.outputFiles,[]);
assert.ok(recursiveUnmatched.warnings.some(w=>w.id==='empty-glob'));
await rejected(()=>f06Build({entryPoints:['unavailable/**/*.js'],outdir:'out'}));
// Patterns and plain paths combine; one unmatched pattern still warns beside a match.
const combined=await f06Build({entryPoints:['src/a*.js','src/nested/gamma.js'],outdir:'out'});
assert.deepEqual(Object.fromEntries([...f06Files(combined)].map(([name,file])=>[name,f06Answer(file)])),
  {'out/alpha.js':11,'out/nested/gamma.js':33});
const partly=await f06Build({entryPoints:['src/a*.js','src/*.absent'],outdir:'out'});
assert.deepEqual([...f06Files(partly).keys()],['out/alpha.js']);
assert.ok(partly.warnings.some(w=>w.id==='empty-glob'));
''')


def test_f06_t04_destinations_custom_names_extensions_and_conflicts():
    result = f06_project({
        "src/one.js": "globalThis.answer=17;",
        "src/two.js": "globalThis.answer=29;",
        "src/style.css": ".box { height: 23px; }",
    }, r'''
const single=await f06Build({entryPoints:['src/one.js'],outfile:'single/result.js'});
assert.deepEqual([...f06Files(single).keys()],['single/result.js']);
assert.equal(f06Answer(single.outputFiles[0]),17);
const directory=await f06Build({entryPoints:['src/one.js'],outdir:'single-dir'});
assert.deepEqual([...f06Files(directory).keys()],['single-dir/one.js']);
assert.equal(f06Answer(directory.outputFiles[0]),17);
const custom=await f06Build({entryPoints:[
  {in:'src/one.js',out:'chosen/first'}, {in:'src/two.js',out:'second'},
  {in:'src/style.css',out:'styles/theme'}],outdir:'out',
  outExtension:{'.js':'.mjs','.css':'.sheet'}});
const files=f06Files(custom);
assert.deepEqual([...files.keys()].sort(),['out/chosen/first.mjs','out/second.mjs','out/styles/theme.sheet']);
assert.equal(f06Answer(files.get('out/chosen/first.mjs')),17);
assert.equal(f06Answer(files.get('out/second.mjs')),29);
for (const options of [
  {entryPoints:['src/one.js'],outfile:'file.js',outdir:'out'},
  {entryPoints:['src/one.js','src/two.js']},
  {entryPoints:['src/one.js','src/two.js'],outfile:'file.js'},
  {entryPoints:['src/*.js']},
  {entryPoints:['src/*.js'],outfile:'file.js'},
  // A wildcard entry is refused for what it is, even if it happens to match one file.
  {entryPoints:['src/o*.js']},
  {entryPoints:['src/o*.js'],outfile:'file.js'},
  // Supplied content and a file are also multiple entries.
  {entryPoints:['src/one.js'],stdin:{contents:'globalThis.answer=1;'}},
]) await rejected(()=>f06Build(options));
assert.deepEqual([...f06Files(await f06Build({entryPoints:['src/o*.js'],outdir:'one-match'})).keys()],['one-match/one.js']);
console.log(JSON.stringify({css:files.get('out/styles/theme.sheet').text}));
''')
    assert f06_css_dimensions(result["css"]) == [(f05_tokens(".box"), [("height", 23)])]


def test_f06_t05_relative_structure_and_content_fingerprints():
    f06_project({
        "src/left/a.js": "globalThis.answer=15;",
        "src/right/b.js": "globalThis.answer=26;",
        "src/left/inner/c.js": "globalThis.answer=37;",
        "src/leftover/d.js": "globalThis.answer=48;",
    }, r'''
const entryPoints=['src/left/a.js','src/right/b.js'];
for (const [entries,extra,expected,answers] of [
  [entryPoints,{},['out/left/a.js','out/right/b.js'],[15,26]],
  [entryPoints,{outbase:'.'},['out/src/left/a.js','out/src/right/b.js'],[15,26]],
  // The common ancestor is the deepest shared directory, not a fixed level.
  [['src/left/a.js','src/left/inner/c.js'],{},['out/a.js','out/inner/c.js'],[15,37]],
  [['src/left/inner/c.js','src/left/a.js'],{outbase:'src'},['out/left/a.js','out/left/inner/c.js'],[15,37]],
  // Ancestors are whole directories: "left" and "leftover" share only "src".
  [['src/left/a.js','src/leftover/d.js'],{},['out/left/a.js','out/leftover/d.js'],[15,48]],
]) {
  const r=await f06Build({entryPoints:entries,outdir:'out',...extra});
  assert.deepEqual([...f06Files(r).keys()].sort(),expected.sort());
  assert.deepEqual(r.outputFiles.map(f=>f06Answer(f)).sort((a,b)=>a-b),answers);
}
const options={entryPoints,outdir:'named',outbase:'src',entryNames:'entries/[dir]/[name]-[hash]'};
async function snapshot() {
  const r=await f06Build(options), result={};
  for (const [name,file] of f06Files(r)) {
    const directory=path.dirname(name), base=path.basename(name,'.js');
    const side=directory==='named/entries/left'?'a':directory==='named/entries/right'?'b':null;
    assert.ok(side,'Relative directory token missing');
    assert.ok(base.startsWith(side+'-') && base.length>side.length+1,'Basename or fingerprint missing');
    result[side]={name,answer:f06Answer(file)};
  }
  assert.deepEqual(Object.keys(result).sort(),['a','b']);
  return result;
}
const before=await snapshot();
assert.equal(before.a.answer,15); assert.equal(before.b.answer,26);
assert.deepEqual(await snapshot(),before);
f06Put('src/left/a.js','globalThis.answer=74;');
const changed=await snapshot();
assert.equal(changed.a.answer,74);
assert.notEqual(changed.a.name,before.a.name);
assert.deepEqual(changed.b,before.b);
assert.deepEqual(await snapshot(),changed);
f06Put('src/left/a.js','globalThis.answer=15;');
assert.deepEqual(await snapshot(),before);
// A fingerprint follows the generated content: a bundled dependency and a stylesheet count.
f06Put('bundled/main.js','import {v} from "./dep.js";globalThis.answer=v;');
f06Put('bundled/dep.js','export const v=1;');
f06Put('bundled/sheet.css','.fingerprint { order: 1; }');
async function fingerprinted() {
  const r=await f06Build({entryPoints:['bundled/main.js','bundled/sheet.css'],bundle:true,outdir:'fp',entryNames:'[name]-[hash]'});
  const names=[...f06Files(r).keys()].map(name=>path.basename(name));
  const find=prefix=>{const m=names.filter(n=>n.startsWith(prefix+'-'));assert.equal(m.length,1);return m[0]};
  return {js:find('main'),css:find('sheet')};
}
const firstPrint=await fingerprinted();
assert.deepEqual(await fingerprinted(),firstPrint);
f06Put('bundled/dep.js','export const v=2;');
const dependencyPrint=await fingerprinted();
assert.notEqual(dependencyPrint.js,firstPrint.js);
f06Put('bundled/sheet.css','.fingerprint { order: 2; }');
assert.notEqual((await fingerprinted()).css,dependencyPrint.css);
''')


def test_f06_t06_delivery_defaults_bytes_and_input_protection():
    f06_project({"entry.js": "globalThis.answer=7*9;", "other.js": "globalThis.answer=18;"}, r'''
const options={entryPoints:['entry.js'],outfile:'deep/new/result.js'};
const returned=await f06Build(options);
assert.deepEqual([...f06Files(returned).keys()],['deep/new/result.js']);
assert.equal(f06Answer(returned.outputFiles[0]),63);
assert.equal(fs.existsSync(path.join(project,'deep')),false);
// Remove the helper's explicit write:false to exercise the Node default.
await api.build({absWorkingDir:project,logLevel:'silent',...options});
assert.deepEqual(fs.readFileSync(path.join(project,options.outfile)),Buffer.from(returned.outputFiles[0].contents));
const explicit=await f06Build({...options,outfile:'explicit/created/output.js',write:true});
assert.equal(execute(fs.readFileSync(path.join(project,'explicit/created/output.js'),'utf8')).answer,63);
const original=fs.readFileSync(path.join(project,'entry.js'));
await rejected(()=>f06Build({entryPoints:['entry.js'],outfile:'entry.js',write:true}));
assert.deepEqual(fs.readFileSync(path.join(project,'entry.js')),original);
await f06Build({entryPoints:['entry.js'],outfile:'entry.js',write:true,allowOverwrite:true});
const overwritten=fs.readFileSync(path.join(project,'entry.js'),'utf8');
assert.equal(execute(overwritten).answer,63);
// Each failed build also has a valid entry: even partial delivery is forbidden.
for (const [kind,source,extra] of [
  ['syntax','let x = ;',{}],
  ['resolution','import "./not-present.js";', {bundle:true}],
  ['conversion','let x=1;', {target:'es5'}],
]) {
  f06Put('broken.js',source);
  const outdir='failed-'+kind;
  await rejected(()=>f06Build({entryPoints:['other.js','broken.js'],outdir,write:true,...extra}));
  assert.deepEqual(f06DiskFiles(outdir),[]);
}
await rejected(()=>f06Build({entryPoints:[
  {in:'entry.js',out:'same'}, {in:'other.js',out:'same'}],outdir:'collision',write:true}));
assert.deepEqual(f06DiskFiles('collision'),[]);
// Different contents at one path stay refused with overwriting permitted and without writing.
await rejected(()=>f06Build({entryPoints:[
  {in:'entry.js',out:'same'}, {in:'other.js',out:'same'}],outdir:'collision',write:true,allowOverwrite:true}));
assert.deepEqual(f06DiskFiles('collision'),[]);
await rejected(()=>f06Build({entryPoints:[
  {in:'entry.js',out:'same'}, {in:'other.js',out:'same'}],outdir:'collision'}));
// Any input of the build is protected, not only its entry, and refusal is all-or-nothing.
f06Put('importer.js','import "./imported.js";globalThis.answer=1;');
f06Put('imported.js','globalThis.imported=2;');
const imported=fs.readFileSync(path.join(project,'imported.js'));
await rejected(()=>f06Build({entryPoints:['importer.js'],bundle:true,outfile:'imported.js',write:true}));
assert.deepEqual(fs.readFileSync(path.join(project,'imported.js')),imported);
await rejected(()=>f06Build({entryPoints:[{in:'other.js',out:'fresh'},{in:'imported.js',out:'imported'}],outdir:'.',write:true}));
assert.deepEqual(fs.readFileSync(path.join(project,'imported.js')),imported);
assert.equal(fs.existsSync(path.join(project,'fresh.js')),false);
await f06Build({entryPoints:['importer.js'],bundle:true,outfile:'imported.js',write:true,allowOverwrite:true});
const replaced=execute(fs.readFileSync(path.join(project,'imported.js'),'utf8'));
assert.equal(replaced.answer,1); assert.equal(replaced.imported,2);
// The Node default covers every generated file and the synchronous entry as well.
await api.build({absWorkingDir:project,logLevel:'silent',entryPoints:['entry.js','other.js'],outdir:'all'});
assert.deepEqual(f06DiskFiles('all'),['entry.js','other.js']);
assert.equal(execute(fs.readFileSync(path.join(project,'all/other.js'),'utf8')).answer,18);
api.buildSync({absWorkingDir:project,logLevel:'silent',entryPoints:['other.js'],outfile:'sync/new/out.js'});
assert.equal(execute(fs.readFileSync(path.join(project,'sync/new/out.js'),'utf8')).answer,18);
const syncReturned=api.buildSync({absWorkingDir:project,logLevel:'silent',entryPoints:['other.js'],outfile:'unwritten/out.js',write:false});
assert.equal(execute(syncReturned.outputFiles[0].text).answer,18);
assert.equal(fs.existsSync(path.join(project,'unwritten')),false);
''')

    with temporary_project({"entry.js": "globalThis.answer=8*8;"}, prefix="f06-cli-") as project:
        cli = run_cli([F02_ROOT / "velnora", "entry.js"], cwd=project)
        assert cli.returncode == 0, cli.stderr.decode()
        executed = run_command(
            ["node", "-e", cli.stdout.decode() + ";console.log(globalThis.answer)"], cwd=project,
        )
        assert executed.returncode == 0, executed.stderr.decode()
        assert executed.stdout == b"64\n"
        assert sorted(p.name for p in project.iterdir()) == ["entry.js"]
        # A destination takes delivery away from the channel; several entries need a directory.
        written = run_cli([F02_ROOT / "velnora", "entry.js", "--outfile=made/out.js"], cwd=project)
        assert written.returncode == 0, written.stderr.decode()
        executed = run_command(
            ["node", "-e", (project / "made/out.js").read_text() + ";console.log(globalThis.answer)"], cwd=project,
        )
        assert executed.stdout == b"64\n", executed.stderr.decode()
        (project / "second.js").write_text("globalThis.answer=1;")
        refused = run_cli([F02_ROOT / "velnora", "entry.js", "second.js"], cwd=project)
        assert refused.returncode == 1

    go = f06_go(r'''
package main
import ("encoding/json"; "os"; "path/filepath"; "github.com/velnora-maintainers/velnora/pkg/api")
func main() {
  root:=os.Args[1]
  options:=api.BuildOptions{AbsWorkingDir:root,EntryPoints:[]string{"entry.js"},
    Outfile:filepath.Join(root,"nested","output.js"),LogLevel:api.LogLevelSilent}
  returned:=api.Build(options)
  _,err:=os.Stat(options.Outfile)
  if !os.IsNotExist(err) { panic("Default Go build unexpectedly wrote output") }
  options.Write=true
  written:=api.Build(options)
  bytes,err:=os.ReadFile(options.Outfile); if err!=nil {panic(err)}
  json.NewEncoder(os.Stdout).Encode(map[string]interface{}{
    "returned":returned,"written":written,"bytes":bytes,"path":options.Outfile})
}
''', {"entry.js": "globalThis.answer=5*11;"})
    assert not go["returned"]["Errors"]
    assert not go["written"]["Errors"]
    assert len(go["returned"]["OutputFiles"]) == 1
    output = go["returned"]["OutputFiles"][0]
    assert output["Path"] == go["path"]
    assert output["Contents"] == go["bytes"]
    code = base64.b64decode(output["Contents"])
    executed = run_command(["node", "-e", code.decode() + ";console.log(globalThis.answer)"], cwd=F02_ROOT)
    assert executed.returncode == 0, executed.stderr.decode()
    assert executed.stdout == b"55\n"

    f02_node(r'''
const puppeteer=require('puppeteer'), fs=require('node:fs');
const browser=await puppeteer.launch({executablePath:'/opt/browser-runtime/chrome-linux64/chrome',
  headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
try {
  const page=await browser.newPage();
  await page.addScriptTag({content:fs.readFileSync('./npm/velnora-wasm/lib/browser.js','utf8')});
  const wasm=fs.readFileSync('./npm/velnora-wasm/velnora.wasm').toString('base64');
  const result=await page.evaluate(async wasm=>{
    await velnora.initialize({worker:false,wasmURL:'data:application/wasm;base64,'+wasm});
    const r=await velnora.build({stdin:{contents:'globalThis.answer=7*11;'},outfile:'/browser/result.js'});
    const file=r.outputFiles[0];
    (0,eval)(file.text);
    return {count:r.outputFiles.length,path:file.path,bytes:Array.from(file.contents),text:file.text,
      answer:globalThis.answer,noNode:typeof process==='undefined' && typeof require==='undefined'};
  },wasm);
  assert.equal(result.count,1); assert.equal(result.path,'/browser/result.js');
  assert.deepEqual(Buffer.from(result.bytes),Buffer.from(result.text));
  assert.equal(result.answer,77); assert.equal(result.noNode,true);
} finally {await browser.close();}
''', timeout=120)


def test_f06_t07_separate_javascript_and_css_introductory_and_trailing_text():
    result = f06_project({
        "entry.js": "globalThis.events.push('body');",
        "style.css": ".body { width: 27px; }",
        "linked.js": "import './style.css'; globalThis.events.push('body');",
        "plain.js": "globalThis.answer=3;",
    }, r'''
const r=await f06Build({entryPoints:['entry.js','style.css'],outdir:'out',
  banner:{js:"globalThis.events=['intro'];",css:'.intro { height: 31px; }'},
  footer:{js:"globalThis.events.push('trailer');",css:'.trailer { height: 43px; }'}});
const files=f06Files(r);
const js=files.get('out/entry.js').text;
assert.ok(js.startsWith("globalThis.events=['intro'];"));
assert.ok(js.trimEnd().endsWith("globalThis.events.push('trailer');"));
assert.deepEqual(plain(execute(js).events),['intro','body','trailer']);
// A generated companion stylesheet receives the CSS text, its JavaScript the JS text.
const linked=f06Files(await f06Build({entryPoints:['linked.js'],bundle:true,outdir:'linked',format:'cjs',
  banner:{js:"globalThis.events=['intro'];",css:'.intro { height: 31px; }'},
  footer:{js:"globalThis.events.push('trailer');",css:'.trailer { height: 43px; }'}}));
assert.deepEqual(plain(executeCommonJS(linked.get('linked/linked.js').text).events),['intro','body','trailer']);
// Each of the four texts is independent: it reaches only its own type and position.
for (const [options,inJS,inCSS] of [
  [{banner:{js:'/*a1*/'}},['/*a1*/'],[]],
  [{footer:{js:'/*a2*/'}},['/*a2*/'],[]],
  [{banner:{css:'/*a3*/'}},[],['/*a3*/']],
  [{footer:{css:'/*a4*/'}},[],['/*a4*/']],
]) {
  const only=f06Files(await f06Build({entryPoints:['plain.js','style.css'],outdir:'only',...options}));
  const onlyJS=only.get('only/plain.js').text, onlyCSS=only.get('only/style.css').text;
  assert.equal(execute(onlyJS).answer,3);
  for (const [text,present] of [[onlyJS,inJS],[onlyCSS,inCSS]]) {
    for (const marker of ['/*a1*/','/*a2*/','/*a3*/','/*a4*/']) {
      assert.equal(text.includes(marker),present.includes(marker),marker);
    }
    if (options.banner && present.length) assert.ok(text.startsWith(present[0]));
    if (options.footer && present.length) assert.ok(text.trimEnd().endsWith(present[0]));
  }
}
console.log(JSON.stringify({css:files.get('out/style.css').text,linkedCSS:linked.get('linked/linked.css').text}));
''')
    rules = f06_css_dimensions(result["css"])
    assert result["css"].startswith(".intro { height: 31px; }")
    assert result["css"].rstrip().endswith(".trailer { height: 43px; }")
    assert rules == [
        (f05_tokens(".intro"), [("height", 31)]),
        (f05_tokens(".body"), [("width", 27)]),
        (f05_tokens(".trailer"), [("height", 43)]),
    ]
    assert f06_css_dimensions(result["linkedCSS"]) == rules
    assert result["linkedCSS"].startswith(".intro { height: 31px; }")
    assert result["linkedCSS"].rstrip().endswith(".trailer { height: 43px; }")
