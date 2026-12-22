# feature: F16
"""Command-line builds observed through executed deliveries and process channels."""
import json

from _helpers import workspace, read_json
from F13_helpers import inline_map, sourcemap_prelude
from F16_helpers import pipeline_probe


def test_F16_T01():
    assert pipeline_probe(r'''
const g=graph({
 'left.mjs':'import {base} from "./dep.mjs"; export const value=base+__BONUS__',
 'dep.mjs':'export const base=23',
 'right.mjs':'export const value=7*__BONUS__'
});
const plugin=`module.exports=settings=>({name:'settings-transform',transform(code){
 return code.replaceAll('__BONUS__',String(settings.bonus));
}})`;
writeFileSync(g.id('custom.cjs'),plugin);
mkdirSync(g.id('node_modules/velora-plugin-f16-local'),{recursive:true});
writeFileSync(g.id('node_modules/velora-plugin-f16-local/index.js'),plugin);
writeFileSync(g.id('settings.mjs'),`export default {input:'left.mjs',output:{format:'cjs',exports:'named'}}`);
for(const [args,expected] of [
 [['left.mjs','--format','cjs','--plugin','./custom.cjs={bonus:9}'],32],
 [['--config','settings.mjs','--plugin','./custom.cjs={bonus:14}'],37],
 [['left.mjs','--format','cjs','--plugin','velora-plugin-f16-local={bonus:6}'],29]
]) {
 const result=configCli(g,args,{NODE_PATH:g.id('node_modules')});
 cliSuccess(result);
 assert.equal(execute({code:result.stdout}).value,expected);
}
// Positional multiple entries retain their entry basenames; assigned names control deliveries.
for(const named of [false,true]) {
 const dir=named?'named':'multiple';
 const entries=named?['alpha=left.mjs','beta=right.mjs']:['left.mjs','right.mjs'];
 const result=configCli(g,[...entries,'--format','cjs','--dir',dir,
   '--plugin','./custom.cjs={bonus:4}']);
 cliSuccess(result);
 assert.equal((await deliveredValue(g,dir+'/'+(named?'alpha':'left')+'.js')).value,27);
 assert.equal((await deliveredValue(g,dir+'/'+(named?'beta':'right')+'.js')).value,28);
}
''').value == {'type': 'boolean', 'value': True}


def test_F16_T02():
    with workspace() as record_dir:
        record = record_dir / 'map.json'
        assert pipeline_probe(sourcemap_prelude() + 'const mapRecord=' + json.dumps(str(record)) + ';\n' + r'''
const source='\nimport {n} from "./dep.mjs";\nexport const value=n*3';
const dependency='\n\nexport const n=globalThis.F16_seed+17;';
const g=graph({'entry.mjs':source,'dep.mjs':dependency});
const args=['entry.mjs','--format','cjs'];
const stdout=configCli(g,args);
cliSuccess(stdout);
assert.equal(execute({code:stdout.stdout},{F16_seed:0}).value,51);
const file=configCli(g,[...args,'--file','nested/bundle.cjs']);
cliSuccess(file);
assert.equal(file.stdout,'');
assert.equal(execute({code:readFileSync(g.id('nested/bundle.cjs'),'utf8')},{F16_seed:0}).value,51);
const inline=configCli(g,[...args,'--sourcemap','inline']);
cliSuccess(inline);
assert.equal(execute({code:inline.stdout},{F16_seed:0}).value,51);
const references=[...inline.stdout.matchAll(/^\/\/# sourceMappingURL=(.+)$/gm)];
assert.equal(references.length,1);
const inlinePrefix='data:application/json;charset=utf-8;base64,';
assert.ok(references[0][1].startsWith(inlinePrefix));
const map=JSON.parse(Buffer.from(references[0][1].slice(inlinePrefix.length),'base64').toString('utf8'));
// FP-16.02 delivery and FP-13.01/.03: decode the actual stdout payload.
traces(map,inline.stdout,'n*3',source,'entry.mjs');
traces(map,inline.stdout,'globalThis.F16_seed+17',dependency,'dep.mjs');
writeFileSync(mapRecord,JSON.stringify({reference:references[0][1],source}));
for(const choice of [['--sourcemap'],['--sourcemap','hidden']]) {
 cliFailure(configCli(g,[...args,...choice]));
}
''').value == {'type': 'boolean', 'value': True}
        result = read_json(record)
        mapping = inline_map(result['reference'])
        assert mapping['version'] == 3
        assert result['source'] in mapping['sourcesContent']
        assert any(name.endswith('entry.mjs') for name in mapping['sources'])
        assert mapping['mappings']


def test_F16_T03():
    assert pipeline_probe(r'''
const g=graph({
 'dep.mjs':'export const base=34',
 'importer.mjs':'import value from "-"; export const answer=value+5',
 '-':'export default 61'
});
const source='import {base} from "./dep.mjs"; export default base*2';
for(const args of [[],['-']]) {
 const result=pipedCli(g,[...args,'--format','cjs'],source);
 cliSuccess(result); assert.equal(execute({code:result.stdout}),68);
}
const imported=pipedCli(g,['importer.mjs','--format','cjs'],source);
cliSuccess(imported);assert.equal(execute({code:imported.stdout}).answer,73);
writeFileSync(g.id('settings.mjs'),`export default {input:'-',output:{format:'cjs'}}`);
const configured=pipedCli(g,['--config','settings.mjs'],source);
cliSuccess(configured);assert.equal(execute({code:configured.stdout}),68);
writeFileSync(g.id('language.cjs'),`module.exports=()=>({name:'extension-language',transform(code,id){
 if(!id.endsWith('.recipe'))return null;
 const data=JSON.parse(code);return 'export default '+JSON.stringify(data.left+data.right);
}})`);
const translated=pipedCli(g,['--stdin=recipe','--format','cjs','--plugin','./language.cjs'],
 JSON.stringify({left:18,right:39}));
cliSuccess(translated);assert.equal(execute({code:translated.stdout}),57);
const ordinary=pipedCli(g,['-','--format','cjs','--no-stdin'],source);
cliSuccess(ordinary);assert.equal(execute({code:ordinary.stdout}),61);
''').value == {'type': 'boolean', 'value': True}


def test_F16_T04():
    assert pipeline_probe(r'''
const g=graph({'entry.mjs':'export const value=48','bad.mjs':'export const value=;'});
writeFileSync(g.id('warning.cjs'),`module.exports=()=>({name:'warning-producer',buildStart(){
 this.warn({code:'F16_NOTICE',message:'caller supplied notice'});
}})`);
const base=['entry.mjs','--format','cjs'];
for(const fail of [false,true]) {
 const clean=configCli(g,[...base,'--file',`clean-${fail}.cjs`,...(fail?['--failAfterWarnings']:[])]);
 cliSuccess(clean);
 assert.equal((await deliveredValue(g,`clean-${fail}.cjs`)).value,48);
 const warned=configCli(g,[...base,'--file',`warn-${fail}.cjs`,'--plugin','./warning.cjs',
   ...(fail?['--failAfterWarnings']:[])]);
 if(fail)cliFailure(warned);else {cliSuccess(warned);assert.ok(warned.stderr.trim().length>0)}
 assert.equal((await deliveredValue(g,`warn-${fail}.cjs`)).value,48);
}
for(const entry of ['missing.mjs','bad.mjs']) {
 cliFailure(configCli(g,[entry,'--format','cjs','--file','failed.cjs']));
}
''').value == {'type': 'boolean', 'value': True}


def test_F16_T05():
    assert pipeline_probe(r'''
const g=graph({'entry.mjs':'export const value=84'});
writeFileSync(g.id('settings.mjs'),`import {appendFileSync} from 'node:fs';
export default {input:'entry.mjs',output:{format:'cjs'},
 onwarn(warning,defaultHandler){
  appendFileSync('received.jsonl',JSON.stringify({code:warning.code,pluginCode:warning.pluginCode})+'\\n');
  defaultHandler(warning);
 },plugins:[{name:'notice',buildStart(){this.warn({code:'F16_OBSERVED',message:'caller visible notice'})}}]}`);
for(const silent of [false,true]) {
 writeFileSync(g.id('received.jsonl'),'');
 const result=configCli(g,['--config','settings.mjs',...(silent?['--silent']:[])]);
 cliSuccess(result);assert.equal(execute({code:result.stdout}).value,84);
 const text=readFileSync(g.id('received.jsonl'),'utf8').trim();
 const records=text ? text.split('\n').map(s=>JSON.parse(s)) : [];
 assert.deepEqual(records,[{code:'PLUGIN_WARNING',pluginCode:'F16_OBSERVED'}]);
 if(silent)assert.doesNotMatch(result.stderr,/^\(!\) /m);
 else assert.match(result.stderr,/^\(!\) /m,'live warning label, without fixing warning prose');
}
''').value == {'type': 'boolean', 'value': True}


def test_F16_T06():
    assert pipeline_probe(r'''
const g=graph({});
const args=['first.mjs','second.mjs','--format','cjs','--dir','out'];
cliFailure(configCli(g,args));
const result=await delayedCli(g,[...args,'--waitForBundleInput'],async child=>{
 for(const [file,value] of [['first.mjs',26],['second.mjs',93]]) {
  await pause(500); // observation dwell, not a bound on startup or polling cadence
  assert.equal(child.alive(),true,JSON.stringify(child.output()));
  for(const output of ['out/first.js','out/second.js']) assert.equal(existsSync(g.id(output)),false);
  writeFileSync(g.id(file),'export const value='+value);
 }
});
cliSuccess(result);
assert.equal((await deliveredValue(g,'out/first.js')).value,26);
assert.equal((await deliveredValue(g,'out/second.js')).value,93);
''').value == {'type': 'boolean', 'value': True}
