# feature: F15
"""Acceptance of configuration loading and build orchestration."""

from F15_helpers import configuration_probe


def test_F15_T01():
    assert configuration_probe(r'''
const g = graph({'first.mjs': 'export const value=17', 'second.mjs': 'export const value=43'});
const setting = name => ({input:g.id(name), output:{format:'cjs', exports:'named'}});
const first = JSON.stringify(setting('first.mjs')), second = JSON.stringify(setting('second.mjs'));
const sources = [
  ['single.mjs', 'export default '+first, [17]],
  ['single.cjs', 'module.exports='+second, [43]],
  ['many.mjs', 'export default ['+first+','+second+']', [17,43]],
  ['promise.cjs', 'module.exports=Promise.resolve(['+second+','+first+'])', [43,17]],
  ['callback.mjs', 'export default async choices => {await Promise.resolve(); return choices.configPair !== false ? ['+first+','+second+'] : '+second+'}', [17,43]]
];
for (const [file, source, expected] of sources) {
  writeFileSync(g.id(file), source);
  const choices = file === 'callback.mjs' ? [true, false, true] : [true];
  for (const configPair of choices) {
    const values = file === 'callback.mjs' && !configPair ? [43] : expected;
    const loaded = await loadConfigFile(g.id(file), {configPair});
    assert.equal(loaded.options.length, values.length);
    assert.equal(loaded.warnings.count, 0);
    assert.deepEqual((await configuredValues(loaded.options)).map(v=>v.value).sort((a,b)=>a-b),
      [...values].sort((a,b)=>a-b));
  }
}
writeFileSync(g.id('warn.mjs'), 'export default {...'+first+', unrecognizedConfigurationChoice:true}');
const warned = await loadConfigFile(g.id('warn.mjs'), {silent:true});
assert.ok(warned.warnings.count > 0);
assert.equal(warned.warnings.warningOccurred, true);
assert.deepEqual(await configuredValues(warned.options), [{value:17}]);
''').value == {'type': 'boolean', 'value': True}


def test_F15_T02():
    assert configuration_probe(r'''
const g = graph({
  'a.mjs':'import {base} from "./dep.mjs"; export const value=base+__BONUS__',
  'dep.mjs':'export const base=19',
  'b.mjs':'export const value=31*__BONUS__'
});
const configs = [
  {input:g.id('a.mjs'), bonus:5, stem:'alpha', expected:24},
  {input:g.id('b.mjs'), bonus:3, stem:'beta', expected:93}
];
const text = configs.map(c => `{
 input:${JSON.stringify(c.input)},
 plugins:[{name:'per-config',transform(code){return code.replace('__BONUS__', ${JSON.stringify(String(c.bonus))})}}],
 output:[{file:${JSON.stringify(g.id(c.stem+'.mjs'))},format:'es'},
         {file:${JSON.stringify(g.id(c.stem+'.cjs'))},format:'cjs',exports:'named'}]
}`);
for (const [extension, prefix] of [['mjs','export default '],['cjs','module.exports=']]) {
  // Both public consumers must support the module systems; all deliveries are executed.
  const file='collection.'+extension;
  writeFileSync(g.id(file), prefix+'['+text.join(',')+']');
  cliSuccess(configCli(g, ['--config',g.id(file)]));
  for (const config of configs) for (const ext of ['mjs','cjs']) {
    // Read and execute each delivery from this CLI invocation.
    const path=config.stem+'.'+ext;
    assert.equal((await deliveredValue(g,path)).value, config.expected);
    rmSync(g.id(path));
  }
}
''').value == {'type': 'boolean', 'value': True}


def test_F15_T03():
    assert configuration_probe(r'''
const g=graph({'configured.mjs':'export const value=12','chosen.mjs':'export const value=58'});
const config='choice.mjs';
const file=g.id('result.mjs');
writeFileSync(g.id(config), `export default choices => {
  if(choices.configRemove) {delete choices.input; delete choices.format;}
  return {input:${JSON.stringify(g.id('configured.mjs'))},output:{file:${JSON.stringify(file)},format:'es',exports:'named'}};
}`);
for (const remove of [false,true]) {
  const choices={input:g.id('chosen.mjs'),format:'cjs',configRemove:remove};
  const loaded=await loadConfigFile(g.id(config),choices);
  assert.equal(loaded.options.length,1);
  const option=loaded.options[0];
  assert.equal(option.input,g.id(remove?'configured.mjs':'chosen.mjs'));
  assert.equal(option.output[0].format,remove?'es':'cjs');
  // Exercise loaded options with their selected format, then the actual CLI merge path.
  const bundle=await velora(option);
  try {
    const result=await bundle.generate(option.output[0]);
    if(remove) {
      const dir=g.id('generated');mkdirSync(dir,{recursive:true});
      assert.equal((await executeDelivered(result,dir)).value,12);
    } else assert.equal(execute(entryChunk(result)).value,58);
  } finally {await bundle.close()}
  const args=['--config',g.id(config),'--input',g.id('chosen.mjs'),'--format','cjs'];
  if(remove) args.push('--configRemove');
  args.push('--file',g.id('cli.mjs'));
  cliSuccess(configCli(g,args));
  const value=remove ? (await deliveredValue(g,'cli.mjs')).value
    : execute({code:readFileSync(g.id('cli.mjs'),'utf8')}).value;
  assert.equal(value,remove?12:58);
  rmSync(g.id('cli.mjs'));
}
''').value == {'type': 'boolean', 'value': True}


def test_F15_T04():
    assert configuration_probe(r'''
const g=graph({'entry.mjs':'export const settings=__SETTINGS__'});
writeFileSync(g.id('environment.mjs'), `const settings={
 mode:process.env.F15_MODE,flag:process.env.F15_FLAG,endpoint:process.env.F15_ENDPOINT
}; export default {
 input:${JSON.stringify(g.id('entry.mjs'))},
 plugins:[{name:'environment-consumer',transform(code){return code.replace('__SETTINGS__',JSON.stringify(settings))}}],
 output:{file:${JSON.stringify(g.id('environment.cjs'))},format:'cjs',exports:'named'}
}`);
cliSuccess(configCli(g,['--config',g.id('environment.mjs'),
 '--environment','F15_MODE:first,F15_FLAG:false,F15_ENDPOINT:local:9000',
 '--environment','F15_MODE:final,F15_FLAG'],
 {F15_MODE:'inherited',F15_FLAG:'inherited',F15_ENDPOINT:'inherited'}));
assert.deepEqual((await deliveredValue(g,'environment.cjs')).settings,
 {mode:'final',flag:'true',endpoint:'local:9000'});
''').value == {'type': 'boolean', 'value': True}


def test_F15_T05():
    assert configuration_probe(r'''
const g=graph({'entry.mjs':'export const value=__CONFIG_VALUE__'});
// A caller-supplied plugin gives this small non-JavaScript config language its semantics.
writeFileSync(g.id('syntax.cjs'), `module.exports=()=>({name:'config-language',transform(code,id){
 if(!id.endsWith('.recipe'))return null;
 const data=JSON.parse(code);
 return 'export default {input:'+JSON.stringify(data.entry)+',plugins:[{name:"from-config",transform(c){return c.replace("__CONFIG_VALUE__","76")}}],output:{file:'+JSON.stringify(data.destination)+',format:"cjs",exports:"named"}}';
}})`);
writeFileSync(g.id('settings.recipe'), JSON.stringify({entry:g.id('entry.mjs'),destination:g.id('built.cjs')}));
for (const asCjs of [false,true]) {
 const loaded=await loadConfigFile(g.id('settings.recipe'),{configPlugin:g.id('syntax.cjs'),bundleConfigAsCjs:asCjs});
 assert.equal(loaded.options[0].input,g.id('entry.mjs'));
 assert.equal(loaded.options[0].output[0].format,'cjs');
 assert.deepEqual(await configuredValues(loaded.options),[{value:76}]);
}
cliSuccess(configCli(g,['--config',g.id('settings.recipe'),'--configPlugin',g.id('syntax.cjs'),'--bundleConfigAsCjs']));
assert.equal((await deliveredValue(g,'built.cjs')).value,76);
// Requiring CommonJS execution has an observable use: CommonJS globals in bundled source.
writeFileSync(g.id('commonjs.mjs'), `module.exports={input:${JSON.stringify(g.id('entry.mjs'))},
 plugins:[{name:'commonjs-config',transform(c){return c.replace('__CONFIG_VALUE__','82')}}],
 output:{format:'cjs',exports:'named'}}`);
const commonjs=await loadConfigFile(g.id('commonjs.mjs'),{bundleConfigAsCjs:true});
assert.deepEqual(await configuredValues(commonjs.options),[{value:82}]);
''').value == {'type': 'boolean', 'value': True}


def test_F15_T06():
    assert configuration_probe(r'''
const g=graph({'entry.mjs':'export const value=29'});
writeFileSync(g.id('good.mjs'),`export default {input:${JSON.stringify(g.id('entry.mjs'))},output:{file:${JSON.stringify(g.id('good.cjs'))},format:'cjs',exports:'named'}}`);
const good=await loadConfigFile(g.id('good.mjs'));
assert.deepEqual(await configuredValues(good.options),[{value:29}]);
cliSuccess(configCli(g,['--config',g.id('good.mjs')]));
assert.equal((await deliveredValue(g,'good.cjs')).value,29);
writeFileSync(g.id('throws.mjs'),'throw Object.assign(new Error("F15 caller evaluation cause"),{code:"F15_CALLER_CAUSE"})');
writeFileSync(g.id('syntax.mjs'),'export default { broken: ; }');
writeFileSync(g.id('empty.mjs'),'export default []');
writeFileSync(g.id('object.mjs'),'export default {}');
for (const [file,code] of [['missing.mjs','ERR_MODULE_NOT_FOUND'],['throws.mjs','F15_CALLER_CAUSE'],
 ['syntax.mjs',null],['empty.mjs','MISSING_CONFIG'],['object.mjs','MISSING_CONFIG']]) {
 const error=await requestFailure(()=>loadConfigFile(g.id(file)));
 if(code)assert.equal(error.code,code);
 else assert.ok(error instanceof SyntaxError);
 if(file==='throws.mjs')assert.equal(error.message,'F15 caller evaluation cause');
 const cli=configCli(g,['--config',g.id(file)]);
 assert.equal(cli.status,1);
 assert.ok(cli.stderr.trim().length>0,'configuration failure is reported on stderr');
 if(file==='missing.mjs')assert.ok(cli.stderr.includes(g.id(file)));
 if(file==='syntax.mjs')assert.ok(cli.stderr.includes('SyntaxError:'));
 if(file==='throws.mjs')assert.ok(cli.stderr.includes('F15 caller evaluation cause'));
}
''').value == {'type': 'boolean', 'value': True}
