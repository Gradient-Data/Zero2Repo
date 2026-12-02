# feature: F15
"""Acceptance checks for source attribution and public map delivery."""

import json

from _helpers import run_cli, temporary_project
from F02_helpers import F02_ROOT
from F15_helpers import f15_project


def test_revision3_javascript_css_attribution():
    f15_project({}, r'''
// Two statements share one original line, so attribution needs real columns.
// Astral and non-ASCII text precedes them on that line, and whitespace
// minification keeps it on their generated line: Revision-3 columns count
// UTF-16 code units in both the generated and the original source.
const js='function describe(originalParameter) {\n  console.log("猫'+'🌳'.repeat(12)+'"); console.log("amber", originalParameter); console.log("violet", originalParameter + 1);\n}\ndescribe(19);\n';
const transformed=await api.transform(js,{sourcemap:true,sourcefile:'named.js',minifyIdentifiers:true,minifyWhitespace:true,charset:'utf8'});
const decoded=f15Map(transformed.map);
for(const marker of ['amber','violet']) f15AssertLocation(decoded,transformed.code,marker,js,'named.js','console.log("'+marker);
// Names are optional; supplied associations must identify complete original bindings.
f15AssertNames(decoded,js,transformed.code);
const effects=[];
execute(transformed.code,{console:{log:(...args)=>effects.push(args)}});
assert.deepEqual(effects,[["猫"+'🌳'.repeat(12)],["amber",19],["violet",20]]);
const css='.orchid { color: red; } .cedar { width: 37px; }\n\n.birch { width: 3px; }\n';
const style=await api.transform(css,{loader:'css',sourcemap:true,sourcefile:'garden.css'});
const styleMap=f15Map(style.map);
for(const marker of ['.orchid','.cedar','.birch']) f15AssertLocation(styleMap,style.code,marker,css,'garden.css',marker);
f06Put('src/main.js','import "./leaf.js";\nconsole.log("mainMarker");\n');
f06Put('src/leaf.js','\nconsole.log("leafMarker");\n');
f06Put('src/main.css','@import "./leaf.css";\n.mainMarker { height: 11px; }\n');
f06Put('src/leaf.css','\n.leafMarker { height: 23px; }\n');
// Whitespace minification puts several source units on one generated line,
// so each unit's generated columns must still lead to its own source.
for(const extension of ['js','css']) for(const minifyWhitespace of [false,true]) {
  const result=await f06Build({entryPoints:['src/main.'+extension],bundle:true,outfile:'out/result.'+extension,sourcemap:'external',minifyWhitespace});
  const files=f06Files(result), code=files.get('out/result.'+extension).text;
  const map=f15Map(files.get('out/result.'+extension+'.map').text);
  for(const unit of ['main','leaf']) {
    const identity='../src/'+unit+'.'+extension;
    const source=fs.readFileSync(path.join(project,'src',unit+'.'+extension),'utf8');
    const needle=(extension==='css'?'.':'')+unit+'Marker';
    f15AssertLocation(map,code,needle,source,path.join(project,'src',unit+'.'+extension),extension==='css'?needle:'console.log("'+unit,require('node:url').pathToFileURL(path.join(project,'out/result.'+extension+'.map')).href);
  }
}
''')


def test_source_map_delivery_modes():
    f15_project({'entry.js': 'globalThis.answer = 43;'}, r'''
const source=fs.readFileSync(path.join(project,'entry.js'),'utf8');
// A true selection for a build with an output destination means a separate linked map.
for(const mode of [undefined,true,'inline','linked','external','both']) {
  const result=await f06Build({entryPoints:['entry.js'],outfile:'dist/code.js',...(mode===undefined?{}:{sourcemap:mode})});
  const files=f06Files(result), code=files.get('dist/code.js').text;
  f15AssertValue(code,43);
  const links=f15Links(code), separate=files.get('dist/code.js.map');
  assert.equal(files.size,mode===true||mode==='linked'||mode==='external'||mode==='both'?2:1);
  if(mode===undefined || mode==='external') assert.deepEqual(links,[]);
  else {
    assert.equal(links.length,1);
    if(mode==='linked'||mode===true) assert.equal(path.posix.normalize('dist/'+decodeURIComponent(links[0])),'dist/code.js.map');
    else f15AssertLocation(f15Inline(links[0]),code,'43',source,path.join(project,'entry.js'),undefined,require('node:url').pathToFileURL(path.join(project,'dist/code.js.map')).href);
  }
  if(separate) f15AssertLocation(f15Map(separate.text),code,'43',source,path.join(project,'entry.js'),undefined,require('node:url').pathToFileURL(path.join(project,'dist/code.js.map')).href);
}
// CSS output uses the same delivery modes with CSS link comments.
f06Put('entry.css','.cssMarker { width: 43px; }\n');
const style=fs.readFileSync(path.join(project,'entry.css'),'utf8');
for(const mode of [undefined,true,'inline','linked','external','both']) {
  const result=await f06Build({entryPoints:['entry.css'],outfile:'dist/code.css',...(mode===undefined?{}:{sourcemap:mode})});
  const files=f06Files(result), code=files.get('dist/code.css').text;
  const links=f15Links(code,true), separate=files.get('dist/code.css.map');
  assert.equal(files.size,mode===true||mode==='linked'||mode==='external'||mode==='both'?2:1);
  if(mode===undefined || mode==='external') assert.deepEqual(links,[]);
  else {
    assert.equal(links.length,1);
    if(mode==='linked'||mode===true) assert.equal(path.posix.normalize('dist/'+decodeURIComponent(links[0])),'dist/code.css.map');
    else f15AssertLocation(f15Inline(links[0]),code,'.cssMarker',style,path.join(project,'entry.css'),'.cssMarker',require('node:url').pathToFileURL(path.join(project,'dist/code.css.map')).href);
  }
  if(separate) f15AssertLocation(f15Map(separate.text),code,'.cssMarker',style,path.join(project,'entry.css'),'.cssMarker',require('node:url').pathToFileURL(path.join(project,'dist/code.css.map')).href);
}
for(const mode of [undefined,true,'inline','external','both']) {
  const result=await api.transform(source,{sourcefile:'memory.js',...(mode===undefined?{}:{sourcemap:mode})});
  f15AssertValue(result.code,43);
  const links=f15Links(result.code);
  assert.equal(Boolean(result.map),mode===true || mode==='external'||mode==='both');
  assert.equal(links.length,mode==='inline'||mode==='both'?1:0);
  if(result.map) f15AssertLocation(f15Map(result.map),result.code,'43',source,'memory.js');
  if(links.length) f15AssertLocation(f15Inline(links[0]),result.code,'43',source,'memory.js');
}
await rejected(()=>api.transform(source,{sourcefile:'memory.js',sourcemap:'linked',logLevel:'silent'}));
''')
    with temporary_project() as project:
        for mode in ['inline', 'external', 'linked', 'both']:
            result = run_cli(
                [F02_ROOT / 'velnora', '--sourcemap=' + mode, '--log-level=warning'],
                cwd=project, stdin='globalThis.answer = 59;',
            )
            if mode == 'inline':
                assert result.returncode == 0, result.stderr.decode()
                f15_project({}, 'const code=' + json.dumps(result.stdout.decode()) + r''';
f15AssertValue(code,59);
const links=f15Links(code); assert.equal(links.length,1);
const decoded=f15Inline(links[0]);
assert.ok(f15Original(decoded,code,'59').identity.length>0);
''')
            else:
                assert result.returncode == 1
                assert b'[ERROR]' in result.stderr


def test_source_identities_root_and_contents():
    f15_project({}, r'''
const source='globalThis.answer = 71;\n';
for(const contents of [undefined,false]) {
  const result=await api.transform(source,{sourcemap:true,sourcefile:'pkg/input.ts',sourceRoot:'https://sources.example/base/',...(contents===undefined?{}:{sourcesContent:contents})});
  const decoded=f15Map(result.map), mapped=f15Original(decoded,result.code,'71');
  assert.equal(new URL(mapped.identity,decoded.map.sourceRoot).href,'https://sources.example/base/pkg/input.ts');
  if(contents===undefined) assert.equal(decoded.map.sourcesContent[mapped.source],source);
  else assert.ok(decoded.map.sourcesContent===undefined || (Array.isArray(decoded.map.sourcesContent) && decoded.map.sourcesContent.every(value=>value===null)));
  f15AssertValue(result.code,71);
}
const anonymous=await api.transform(source,{sourcemap:true});
const map=f15Map(anonymous.map), location=f15Original(map,anonymous.code,'71');
assert.equal(typeof location.identity,'string'); assert.ok(location.identity.length>0);
assert.notEqual(location.identity,'pkg/input.ts');
assert.equal(map.map.sourcesContent[location.source],source);
''')


def test_input_map_composition_and_diagnostics():
    f15_project({}, r'''
// An independent Revision-3 vector: generated line one, column zero maps to
// original line four, column zero; generated column 24 maps to original line
// six, column two. Both statements share one generated line, so composition
// must use the generated column, and must keep the original column.
const original='// original source\n\n\nglobalThis.answer = 83;\n\n  globalThis.second = 89;\n';
const inputMap=JSON.stringify({version:3,sources:['https://sources.example/original/author.ts'],sourcesContent:[original],names:[],mappings:'AAGA,wBAEE'});
const source='globalThis.answer = 83; globalThis.second = 89;\n';
for(const delivery of ['inline','local']) {
  let result,code,map;
  if(delivery==='inline') {
    result=await api.transform(source+'//# sourceMappingURL=data:application/json;base64,'+Buffer.from(inputMap).toString('base64'),{sourcefile:'stage/input.js',sourcemap:true});
    code=result.code; map=f15Map(result.map);
  } else {
    f06Put('stage/input.js',source+'//# sourceMappingURL=input.js.map');
    f06Put('stage/input.js.map',inputMap);
    result=await f06Build({entryPoints:['stage/input.js'],outfile:'dist/out.js',sourcemap:'external'});
    const files=f06Files(result); code=files.get('dist/out.js').text;map=f15Map(files.get('dist/out.js.map').text);
  }
  for(const [needle,line,column] of [['83',3,0],['89',5,2]]) {
    const location=f15Original(map,code,needle);
    assert.equal(location.line,line);
    assert.equal(location.originalColumn,column);
    assert.equal(f15Identity(map,location.identity),'https://sources.example/original/author.ts');
    assert.equal(map.map.sourcesContent[location.source],original);
  }
  f15AssertValue(code,83); assert.deepEqual(result.warnings,[]);
}
for(const kind of ['malformed','unreadable','missing']) {
  f06Put('bad/'+kind+'.js',source+'//# sourceMappingURL='+kind+'.map');
  if(kind!=='missing') f06Put('bad/'+kind+'.map',kind==='malformed'?JSON.stringify({...JSON.parse(inputMap),mappings:'!'}):inputMap);
  if(kind==='unreadable') fs.chmodSync(path.join(project,'bad/unreadable.map'),0);
  try {
    const result=await f06Build({entryPoints:['bad/'+kind+'.js'],outfile:'dist/'+kind+'.js',sourcemap:'external'});
    f15AssertValue(f06Files(result).get('dist/'+kind+'.js').text,83);
    if(kind==='missing') assert.deepEqual(result.warnings,[]);
    else {
      assert.ok(result.warnings.length>0);
      assert.ok(result.warnings.some(w=>w.location && (w.location.file.endsWith(kind+'.map') || w.location.file.endsWith(kind+'.js'))),JSON.stringify(result.warnings));
    }
  } finally {if(kind==='unreadable') fs.chmodSync(path.join(project,'bad/unreadable.map'),0o600);}
}
f06Put('bad/invalid-json.js',source+'//# sourceMappingURL=invalid-json.map');
f06Put('bad/invalid-json.map','{');
await rejected(()=>f06Build({entryPoints:['bad/invalid-json.js'],outfile:'dist/invalid-json.js',sourcemap:'external'}));
''')
    with temporary_project({'entry.js': 'globalThis.answer = 97;\n//# sourceMappingURL=absent.map'}) as project:
        result = run_cli(
            [F02_ROOT / 'velnora', 'entry.js', '--sourcemap=inline', '--log-level=debug'],
            cwd=project,
        )
        assert result.returncode == 0, result.stderr.decode()
        assert b'[DEBUG]' in result.stderr and b'[missing-source-map]' in result.stderr
        assert b'absent.map' in result.stderr
        assert b'[WARNING]' not in result.stderr


def test_map_destinations_and_cross_directory_resolution():
    f15_project({'inputs/nested/entry.js': 'globalThis.answer = 107;\n'}, r'''
for(const sourcemap of ['linked','external','both']) {
  await rejected(()=>f06Build({stdin:{contents:'globalThis.answer = 107;',sourcefile:'memory.js'},sourcemap}));
}
const result=await f06Build({entryPoints:['inputs/nested/entry.js'],outfile:'build/deep/result.js',sourcemap:'linked'});
const files=f06Files(result), code=files.get('build/deep/result.js').text;
f15AssertValue(code,107);
const links=f15Links(code);assert.equal(links.length,1);
const mapPath=path.resolve(project,'build/deep',decodeURIComponent(links[0]));
const mapFile=files.get(path.relative(project,mapPath));assert.ok(mapFile);
const decoded=f15Map(mapFile.text), location=f15Original(decoded,code,'107');
const {pathToFileURL,fileURLToPath}=require('node:url');
const sourcePath=fileURLToPath(f15Identity(decoded,location.identity,pathToFileURL(mapPath).href));
assert.equal(sourcePath,path.join(project,'inputs/nested/entry.js'));
assert.equal(decoded.map.sourcesContent[location.source],fs.readFileSync(sourcePath,'utf8'));
// Builds honour the same source-root and contents choices as transformation.
const rooted=await f06Build({entryPoints:['inputs/nested/entry.js'],outfile:'build/deep/rooted.js',
  sourcemap:'external',sourceRoot:'https://sources.example/base/',sourcesContent:false});
const rootedFiles=f06Files(rooted), rootedCode=rootedFiles.get('build/deep/rooted.js').text;
const rootedMap=f15Map(rootedFiles.get('build/deep/rooted.js.map').text);
const rootedLocation=f15Original(rootedMap,rootedCode,'107');
assert.equal(new URL(rootedLocation.identity,rootedMap.map.sourceRoot).href,
  new URL(location.identity,'https://sources.example/base/').href);
assert.ok(rootedMap.map.sourcesContent===undefined || (Array.isArray(rootedMap.map.sourcesContent) &&
  rootedMap.map.sourcesContent.every(value=>value===null)));
''')
