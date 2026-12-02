# feature: F06
from F05_helpers import plugin_probe
from _helpers import run_observation


def test_F06_T01():
    assert plugin_probe(r'''
const g=graph({'main.mjs':'import "missing-package"; export const value=17'});
for(const handler of ['onLog','onwarn']) {
  const logs=[];
  const built=await pluginBuild([], {input:g.id('main.mjs'),
    [handler]: handler==='onLog' ? (level,log)=>logs.push({level,log}) : log=>logs.push({level:'warn',log})});
  assert.equal(execute(built.chunk, {require:()=>({})}).value,17);
  const unresolved=logs.find(x=>x.log.code==='UNRESOLVED_IMPORT');
  assert.ok(unresolved); assert.equal(unresolved.level,'warn');
  assert.equal(unresolved.log.exporter,'missing-package'); assert.equal(unresolved.log.id,g.id('main.mjs'));
}
const cycle=graph({'a.mjs':'import {b} from "./b.mjs"; export const a=()=>b;','b.mjs':'import {a} from "./a.mjs"; export const b=()=>a;'});
const cyc=await bundled(cycle,'a.mjs');
const warning=cyc.warnings.find(w=>w.code==='CIRCULAR_DEPENDENCY'); assert.ok(warning);
assert.equal(warning.ids[0],warning.ids.at(-1));
assert.deepEqual(new Set(warning.ids),new Set([cycle.id('a.mjs'),cycle.id('b.mjs')]));
const bad=graph({'bad.mjs':'export const x = ;'});
const syntaxError=await requestFailure(()=>velora({input:bad.id('bad.mjs')}),'PARSE_ERROR');
assert.equal(syntaxError.id,bad.id('bad.mjs')); assert.equal(syntaxError.loc.file,bad.id('bad.mjs'));
assert.equal(syntaxError.loc.line,1); assert.equal(syntaxError.loc.column,17);
const logs=[];
const source='export const value=\n  23;';
const built=await pluginBuild([virtual({entry:source}),{name:'positioned',transform(code){
 this.warn({code:'SOURCE_NOTE',message:'position note'},code.indexOf('23')); return null;
}}],{onLog:(level,log)=>logs.push({level,log})});
assert.equal(execute(built.chunk).value,23);
const note=logs.find(x=>x.log.pluginCode==='SOURCE_NOTE'); assert.ok(note);
assert.equal(note.level,'warn'); assert.equal(note.log.code,'PLUGIN_WARNING');
assert.equal(note.log.plugin,'positioned'); assert.equal(note.log.id,'entry');
assert.equal(note.log.loc.file,'entry'); assert.equal(note.log.loc.line,2); assert.equal(note.log.loc.column,2);
const fatal=await requestFailure(()=>pluginBuild([virtual({entry:source}),{name:'fatal-source',transform(code){
 this.error({code:'SOURCE_FATAL',message:'fatal note'},code.indexOf('23'));
}}]),'PLUGIN_ERROR');
assert.equal(fatal.plugin,'fatal-source'); assert.equal(fatal.pluginCode,'SOURCE_FATAL');
assert.equal(fatal.id,'entry'); assert.equal(fatal.loc.line,2); assert.equal(fatal.loc.column,2);
''').value == {'type': 'boolean', 'value': True}


def test_F06_T02():
    assert plugin_probe(r'''
for(const [level,expected] of [[undefined,['info','warn']],['debug',['debug','info','warn']],
 ['info',['info','warn']],['warn',['warn']],['silent',[]]]) {
 const seen=[], intercepted=[];
 const settings={onLog:(level,log)=>seen.push([level,log.pluginCode])};
 if(level!==undefined) settings.logLevel=level;
 const built=await pluginBuild([virtual({entry:'export const value=31'}),
 {name:'emitter',buildStart(){for(const severity of ['debug','info','warn']) this[severity]({code:severity,message:severity});}},
 {name:'listener',onLog(level,log){intercepted.push([level,log.pluginCode]);}}],settings);
 assert.equal(execute(built.chunk).value,31);
 assert.deepEqual(seen,expected.map(x=>[x,x])); assert.deepEqual(intercepted,expected.map(x=>[x,x]));
 const error=await requestFailure(()=>pluginBuild([virtual({entry:'export const value=31'}),
 {name:'fatal',buildStart(){this.error({code:'STOP',message:'stop'});}}],settings),'PLUGIN_ERROR');
 assert.equal(error.pluginCode,'STOP'); assert.equal(error.plugin,'fatal');
}
''').value == {'type': 'boolean', 'value': True}


def test_F06_T03():
    # The default reporter's real process channels are retained by the bridge.
    result = run_observation('node', r'''
const bundle=await velora({input:'entry',logLevel:'debug',plugins:[{name:'reporter',
 resolveId(id){return id;},load(){return 'export const value=13'},
 buildStart(){for(const kind of ['debug','info','warn'])this[kind]('F06_DEFAULT_'+kind);}}]});
await bundle.generate({format:'es'}); await bundle.close();
for(const action of ['suppress','forward','change','warning-forward']) {
 const b=await velora({input:'entry',plugins:[{name:'reporter',resolveId(id){return id;},
 load(){return 'export const value=13'},buildStart(){this.warn('F06_'+action);}}],
 onLog(level,log,handler){if(action==='forward'||action==='warning-forward')handler(level,log);if(action==='change')handler('info',log);},
 ...(action==='warning-forward'?{onwarn(log,handler){handler(log);}}:{})});
 await b.generate({format:'es'});await b.close();
}
return success(true);
''', imports="import {velora} from 'velora';")
    assert result.status == 'success'
    assert 'F06_DEFAULT_warn' in result.process.stderr
    assert 'F06_DEFAULT_info' in result.process.stdout
    assert 'F06_DEFAULT_debug' in result.process.stdout
    assert 'F06_forward' in result.process.stderr
    assert 'F06_warning-forward' in result.process.stderr
    assert 'F06_change' in result.process.stdout
    assert 'F06_change' not in result.process.stderr
    assert 'F06_suppress' not in result.process.stdout + result.process.stderr
    assert plugin_probe(r'''
for(const action of ['suppress','forward','change','promote']) {
 const general=[], warnings=[];
 const task=()=>pluginBuild([virtual({entry:'export const value=37'}),{name:'origin',buildStart(){
 this.info({code:'INFO',message:'informational'}); this.warn({code:'WARN',message:'warning'});
 }}],{onLog(level,log,handler){general.push([level,log.pluginCode]);
   if(action==='forward') handler(level,log);
   if(action==='change') handler(level==='info'?'warn':'info',log);
   if(action==='promote' && level==='warn') handler('error',log);
 },onwarn(log){warnings.push(log.pluginCode);}});
 if(action==='promote') {const e=await requestFailure(task,'PLUGIN_ERROR'); assert.equal(e.pluginCode,'WARN');}
 else {const built=await task(); assert.equal(execute(built.chunk).value,37);}
 assert.deepEqual(general,[['info','INFO'],['warn','WARN']]);
 assert.deepEqual(warnings,action==='forward'?['WARN']:action==='change'?['INFO']:[]);
}
''').value == {'type': 'boolean', 'value': True}


def test_F06_T04():
    assert plugin_probe(r'''
const seen=[], deliveries=[];
const built=await pluginBuild([virtual({entry:'export const value=43'}),
 {name:'origin',buildStart(){this.warn({code:'REPLACE',message:'replace'});this.warn({code:'HIDE',message:'hide'});}},
 {name:'first',onLog(level,log){seen.push(['first',level,log.pluginCode]);
  if(log.pluginCode==='HIDE')return false;
  this.info({...log}); return false;
 }},
 {name:'second',onLog(level,log){seen.push(['second',level,log.pluginCode]);
  this.debug({...log}); return false;
 }}],{logLevel:'debug',onLog:(level,log)=>deliveries.push([level,log.pluginCode])});
assert.equal(execute(built.chunk).value,43);
assert.deepEqual(seen,[['first','warn','REPLACE'],['second','info','REPLACE'],['first','warn','HIDE']]);
assert.deepEqual(deliveries,[['debug','REPLACE']]);
const error=await requestFailure(()=>pluginBuild([virtual({entry:'export const value=43'}),
 {name:'origin',buildStart(){this.info({code:'DENY',message:'deny'});}},
 {name:'gate',onLog(level,log){this.error({code:'GATE_FAILURE',message:'blocked'});}}]),'PLUGIN_ERROR');
assert.equal(error.pluginCode,'GATE_FAILURE');
''').value == {'type': 'boolean', 'value': True}


def test_F06_T05():
    assert plugin_probe(r'''
const {getLogFilter}=await import('velora/getLogFilter');
const cases=[
 ['message:alpha', {message:'alpha'},true],['message:alpha',{message:'xalphax'},false],
 ['loc.file:src/main.mjs',{loc:{file:'src/main.mjs'}},true],
 ['loc.file:src/main.mjs',{loc:{file:'src/other.mjs'}},false],
 ['message:a*b*c',{message:'abc'},true],['message:a*b*c',{message:'a12b34c'},true],
 ['message:a*b*c',{message:'xa12b34c'},false],['message:a*b*c',{message:'a12b34cx'},false],
 ['message:a*b*c',{message:'acb'},false],['message:ab*bc',{message:'abc'},false],
 ['message:*mid*',{message:'amidb'},true],['message:*mid',{message:'amid'},true],
 ['message:mid*',{message:'middle'},true],['message:a**b',{message:'ab'},true],
 ['message:scheme:part',{message:'scheme:part'},true]];
for(const [filter,log,expected] of cases) assert.equal(getLogFilter([filter])(log),expected,filter+JSON.stringify(log));
''').value == {'type': 'boolean', 'value': True}


def test_F06_T06():
    assert plugin_probe(r'''
const {getLogFilter}=await import('velora/getLogFilter');
for(const [filters,log,expected] of [
 [[],{},true],[['code:X'],{},false],[['loc.file:*'],{loc:null},false],
 [['!code:X'],{},true],[['!code:X'],{code:'X'},false],[['!code:X'],{code:'Y'},true],
 [['code:X&plugin:p'],{code:'X',plugin:'p'},true],
 [['code:X&plugin:p'],{code:'X',plugin:'q'},false],
 [['code:X&plugin:p'],{code:'Y',plugin:'p'},false],
 [['!code:X&plugin:p'],{code:'Y',plugin:'q'},false],
 [['!code:X&plugin:p'],{code:'Y',plugin:'p'},true],
 [['code:X','plugin:p'],{code:'Y',plugin:'p'},true],
 [['code:X','plugin:p'],{code:'X'},true],
 [['code:X','plugin:p'],{code:'Y',plugin:'q'},false]])
 assert.equal(getLogFilter(filters)(log),expected,JSON.stringify([filters,log]));
const admitted=[],warnings=[];
const filter=getLogFilter(['pluginCode:KEEP&plugin:origin']);
const built=await pluginBuild([virtual({entry:'export const value=47'}),{name:'origin',buildStart(){
 this.warn({code:'KEEP',message:'kept'}); this.warn({code:'DROP',message:'dropped'});
}}],{onLog(level,log,handler){if(filter(log)){admitted.push(log.pluginCode);handler(level,log);}},
 onwarn(log){warnings.push(log.pluginCode);}});
assert.equal(execute(built.chunk).value,47);assert.deepEqual(admitted,['KEEP']);assert.deepEqual(warnings,['KEEP']);
''').value == {'type': 'boolean', 'value': True}


def test_F06_T07():
    assert plugin_probe(r'''
for(const unknown of [false,true]) {
 const logs=[];
 const built=await pluginBuild([virtual({entry:'export const value=53'})],
 {onLog:(level,log)=>logs.push({level,log}),...(unknown?{unknownInputAlpha:true,unknownInputBeta:1}:{})},
 {format:'cjs',exports:'named',...(unknown?{unknownOutputGamma:true}:{})});
 assert.equal(execute(built.chunk).value,53);
 const warnings=logs.filter(x=>x.log.code==='UNKNOWN_OPTION');
 if(unknown){
  for(const name of ['unknownInputAlpha','unknownInputBeta','unknownOutputGamma'])
   assert.ok(warnings.some(x=>x.level==='warn' && x.log.message.includes(name)),name);
 }else assert.deepEqual(warnings,[]);
}
''').value == {'type': 'boolean', 'value': True}


def test_F06_T08():
    assert plugin_probe(r'''
for(const facility of ['output','transform']) for(const strict of [false,true]) {
 const warnings=[];
 const action=()=>pluginBuild([virtual({entry:'export const value=59'}),
 ...(facility==='transform'?[{name:'deprecated-transform',transform(code){return {code,attributes:{type:'javascript'}};}}]:[])],
 {strictDeprecations:strict,onwarn:log=>warnings.push(log)},
 {format:'cjs',exports:'named',...(facility==='output'?{externalImportAssertions:true}:{})});
 if(strict) {const e=await requestFailure(action,facility==='output'?'DEPRECATED_FEATURE':'PLUGIN_ERROR');
  if(facility==='transform') {
   assert.equal(e.pluginCode,'DEPRECATED_FEATURE');
   assert.equal(e.plugin,'deprecated-transform'); assert.equal(e.hook,'transform');
  }}
 else {const built=await action();assert.equal(execute(built.chunk).value,59);
  if(facility==='output')assert.ok(warnings.some(x=>x.code==='DEPRECATED_FEATURE'));
  else assert.equal(warnings.filter(x=>x.code==='DEPRECATED_FEATURE').length,0);}
}
''').value == {'type': 'boolean', 'value': True}
