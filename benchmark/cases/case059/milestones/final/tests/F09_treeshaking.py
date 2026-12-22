# feature: F09
from F09_helpers import shaking_probe


def test_F09_T01():
    assert shaking_probe(r'''
const source = `import {needed} from 'dep';
const unused='unused-literal'; function uncalled(){return 'uncalled-body'}
if(false) mark('excluded-branch');
mark('entry-effect'); export const answer=needed*3;`;
const dep = `export const needed=7; export const unused='unused-export'; mark('dep-effect');`;
for (const setting of [undefined, false]) {
  const built=await shake(source,setting,{dep});
  assert.deepEqual(built.chunk.exports,['answer']);
  const observed=runTrace(built.chunk);
  assert.equal(observed.values.answer,21);
  assert.deepEqual(observed.trace,['dep-effect','entry-effect']);
  for(const marker of ['unused-literal','uncalled-body','excluded-branch','unused-export'])
    assert.equal(literals(built.chunk).includes(marker),setting===false,marker);
}
''').value == {'type': 'boolean', 'value': True}


def test_F09_T02():
    assert shaking_probe(r'''
const source=`import 'a'; import 'b'; import 'outside'; export const answer=19;`;
for(const [setting,expected,external] of [
 [undefined,['a','b'],true], [{moduleSideEffects:true},['a','b'],true],
 [{moduleSideEffects:false},[],false], [{moduleSideEffects:'no-external'},['a','b'],false],
 [{moduleSideEffects:['b','outside']},['b'],true],
 [{moduleSideEffects:(id,isExternal)=>id==='a'||isExternal},['a'],true]]) {
 const b=await pluginBuild([virtual({entry:source,a:"mark('a')",b:"mark('b')"})],
   {external:['outside'],...(setting?{treeshake:setting}:{})});
 const loaded=[];
 const observed=runTrace(b.chunk,{require(id){loaded.push(id);return {}}});
 assert.equal(observed.values.answer,19);assert.deepEqual(observed.trace,expected);
 assert.deepEqual(loaded,external?['outside']:[]);
 assert.deepEqual(b.chunk.imports,external?['outside']:[]);
 for(const id of ['a','b'])assert.equal(Object.hasOwn(b.chunk.modules,id),expected.includes(id));
 const present=literals(b.chunk);
 for(const id of ['a','b'])assert.equal(present.includes(id),expected.includes(id));
}
''').value == {'type': 'boolean', 'value': True}


def test_F09_T03():
    assert shaking_probe(r'''
for(const [resolved,loaded,transforms,expected] of [
 [false,undefined,[],false],[true,undefined,[],true],
 [false,true,[],true],[true,false,[],false],
 [false,true,[false,true],true],[true,false,[true,false],false],
 [false,undefined,['no-treeshake'],true]]) {
 const provider={name:'side-effects',resolveId(id){return {id,moduleSideEffects:id==='dep'?resolved:true}},
 load(id){return id==='entry'?"import 'dep';export const answer=23":
 {code:"const dormant='exempt-declaration';mark('dependency')",...(loaded===undefined?{}:{moduleSideEffects:loaded})}}};
 const b=await pluginBuild([provider,...transforms.map((choice,i)=>({name:'transform-'+i,
 transform(code,id){if(id==='dep')return {code,moduleSideEffects:choice}}}))]);
 assert.equal(runTrace(b.chunk).values.answer,23);
 assert.deepEqual(runTrace(b.chunk).trace,expected?['dependency']:[]);
 assert.equal(Object.hasOwn(b.chunk.modules,'dep'),expected);
 if(transforms.includes('no-treeshake'))assert.ok(literals(b.chunk).includes('exempt-declaration'));
}
''').value == {'type': 'boolean', 'value': True}


def test_F09_T04():
    assert shaking_probe(r'''
const source=`/*@__PURE__*/ invoke('call');
/*#__PURE__*/ new Construct('constructor');
/*@__PURE__*/ /* intervening */ ((invoke('wrapped')));
/*@__PURE__*/ invoke(mark('argument'));`;
const functions=`/*@__NO_SIDE_EFFECTS__*/ function declared(){mark('declaration')}
/*#__NO_SIDE_EFFECTS__*/ const arrow=()=>mark('constant');
declared(); arrow();`;
for(const annotations of [true,false]) {
 const b=await shake(source+'export const answer=29;',{annotations});const trace=[];
 const values=execute(b.chunk,{mark:x=>{trace.push(x);return x},
 invoke:x=>trace.push(x==='argument'?'argument-call':x),
 Construct:function(x){trace.push(x)}});
 assert.equal(values.answer,29);
 if(annotations) {
   assert.ok(['["argument"]','["argument","argument-call"]'].includes(JSON.stringify(trace)));
 } else assert.deepEqual(trace,
 ['call','constructor','wrapped','argument','argument-call']);
 for(const marker of ['call','constructor','wrapped'])
 assert.equal(literals(b.chunk).includes(marker),!annotations);
}
const functionBuild=await shake(functions+'export const answer=29;');
assert.equal(runTrace(functionBuild.chunk).values.answer,29);
assert.deepEqual(runTrace(functionBuild.chunk).trace,[]);
for(const marker of ['declaration','constant'])assert.ok(!literals(functionBuild.chunk).includes(marker));
for(const token of ['@__PURE__','#__NO_SIDE_EFFECTS__']) {
const bad='/*'+token+"*/ const value=mark('not-pure'); export const answer=79;";
const b=await shake(bad);
assert.equal(runTrace(b.chunk).values.answer,79);
assert.deepEqual(runTrace(b.chunk).trace,['not-pure']);
const warning=b.warnings.find(w=>w.code==='INVALID_ANNOTATION');assert.ok(warning);
assert.equal(warning.id,'entry');assert.equal(warning.loc.file,'entry');
assert.equal(warning.loc.line,1);assert.equal(warning.loc.column,0);
assert.equal(warning.pos,0);
assert.ok(!b.chunk.code.includes(token));
}
''').value == {'type': 'boolean', 'value': True}


def test_F09_T05():
    assert shaking_probe(r'''
const source=`pure('named');pure.member('property');pure('factory')('returned');
pure(mark('argument'));other('ordinary');export const answer=31;`;
for(const manualPureFunctions of [[],['pure']]) {
 const b=await shake(source,{manualPureFunctions});const trace=[];
 const pure=x=>{trace.push(x);return y=>trace.push(y)};
 pure.member=x=>trace.push(x);
 const values=execute(b.chunk,{pure,other:x=>trace.push(x),mark:x=>{trace.push(x);return 'argument-value'}});
 assert.equal(values.answer,31);
 const enabled=manualPureFunctions.length>0;
 assert.deepEqual(trace,enabled?['argument','argument-value','ordinary']:
 ['named','property','factory','returned','argument','argument-value','ordinary']);
 for(const marker of ['named','property','factory','returned'])
 assert.equal(literals(b.chunk).includes(marker),!enabled);
}
''').value == {'type': 'boolean', 'value': True}


def test_F09_T06():
    assert shaking_probe(r'''
for(const setting of [undefined,true,'always',false]) {
 const b=await shake(`const object={get value(){mark('getter');return 1}};
 object.value; export const answer=37;`,setting===undefined?undefined:{propertyReadSideEffects:setting});
 assert.equal(runTrace(b.chunk).values.answer,37);
 assert.deepEqual(runTrace(b.chunk).trace,setting===false?[]:['getter']);
 for(const value of ['null','undefined']) {
 const access=await shake(`${value}.missing;export const answer=41;`,
 setting===undefined?undefined:{propertyReadSideEffects:setting});
 if(setting===false)assert.equal(execute(access.chunk).answer,41);
 else assert.throws(()=>execute(access.chunk),e=>e.name==='TypeError');
 }
}
const all=await shake('const object={safe:1};object.safe;export const answer=42',
 {propertyReadSideEffects:'always'});
assert.equal(execute(all.chunk).answer,42);
assert.ok(nodes(syntax(all.chunk.code),'MemberExpression').some(n=>n.property.name==='safe'));
for(const expression of ['foreign.value','const {value}=foreign']) {
 const b=await shake(expression+';export const answer=43',{propertyReadSideEffects:'always'});
 let reads=0;const foreign={get value(){reads++;return 1}};
 assert.equal(execute(b.chunk,{foreign}).answer,43);assert.equal(reads,1);
 assert.ok(nodes(syntax(b.chunk.code),'MemberExpression').length+
 nodes(syntax(b.chunk.code),'ObjectPattern').length>0);
}
''').value == {'type': 'boolean', 'value': True}


def test_F09_T07():
    assert shaking_probe(r'''
for(const setting of [undefined,{unknownGlobalSideEffects:true},{unknownGlobalSideEffects:false}]) {
 const b=await shake('missingFeature;export const answer=47',setting);
 if(setting?.unknownGlobalSideEffects!==false) {
 assert.throws(()=>execute(b.chunk),e=>e.name==='ReferenceError');
 assert.ok(nodes(syntax(b.chunk.code),'Identifier').some(n=>n.name==='missingFeature'));
 } else { // Permission to prune is not a requirement to prune.
 try {assert.equal(execute(b.chunk).answer,47)} catch(e){assert.equal(e.name,'ReferenceError')}
 }
}
for(const setting of [undefined,{tryCatchDeoptimization:true},{tryCatchDeoptimization:false}]) {
 const b=await shake(`try {Object.create(1)} catch(e){mark('detected')} export const answer=53`,setting);
 const observed=runTrace(b.chunk);
 assert.equal(observed.values.answer,53);
 if(setting?.tryCatchDeoptimization!==false) {
 assert.deepEqual(observed.trace,['detected']);
 assert.ok(nodes(syntax(b.chunk.code),'CallExpression').some(n=>n.callee.type==='MemberExpression'));
 } else assert.ok(observed.trace.length===0||JSON.stringify(observed.trace)==='["detected"]');
}
''').value == {'type': 'boolean', 'value': True}


def test_F09_T08():
    assert shaking_probe(r'''
const b=await shake(`let enabled=false;
function check(){if(enabled) log();var ready=true;
 function log(){if(!ready) mark('before-initialization')}}
check();enabled=true;check();export const answer=59;`,{correctVarValueBeforeDeclaration:true});
assert.equal(runTrace(b.chunk).values.answer,59);
assert.deepEqual(runTrace(b.chunk).trace,['before-initialization']);
''').value == {'type': 'boolean', 'value': True}


def test_F09_T09():
    assert shaking_probe(r'''
for(const preset of ['recommended','safest','smallest']) {
 const source=`import 'dep'; const o={get x(){mark('getter');return 1}};o.x;
 /*@__PURE__*/ mark('pure'); export const answer=61;`;
 for(const override of [false,true]) {
 const setting=override?{preset,moduleSideEffects:true,propertyReadSideEffects:true,annotations:false}:preset;
 const b=await shake(source,setting,{dep:"mark('module')"});
 const result=runTrace(b.chunk);assert.equal(result.values.answer,61);
 assert.deepEqual(result.trace,override?['module','getter','pure']:
 preset==='smallest'?[]:['module','getter']);
 assert.equal(literals(b.chunk).includes('pure'),override);
 }
 const detection=await shake(`try{Object.create(1)}catch(e){mark('detected')}export const answer=67`,preset);
 const observed=runTrace(detection.chunk);
 assert.equal(observed.values.answer,67);
 if(preset!=='smallest')assert.deepEqual(observed.trace,['detected']);
 if(preset==='safest') {
 const global=await shake('missingFeature;export const answer=71',preset);
 assert.throws(()=>execute(global.chunk),e=>e.name==='ReferenceError');
 const before=await shake(`function f(){if(!x) mark('early');var x=true}f();export const answer=73`,preset);
 assert.deepEqual(runTrace(before.chunk).trace,['early']);
 }
}
const protectedBuild=await shake(`function f(){if(!x)mark('early');var x=true}f();
try{Object.create(1)}catch(e){mark('detected')}export const answer=83;`,
 {preset:'smallest',unknownGlobalSideEffects:true,correctVarValueBeforeDeclaration:true,tryCatchDeoptimization:true});
const protectedResult=runTrace(protectedBuild.chunk);
assert.equal(protectedResult.values.answer,83);
assert.deepEqual(protectedResult.trace,['early','detected']);
const globalOverride=await shake('missingFeature;export const answer=89',
 {preset:'smallest',unknownGlobalSideEffects:true});
assert.throws(()=>execute(globalOverride.chunk),e=>e.name==='ReferenceError');
for(const choice of ['unrecognized',{preset:'unrecognized'}])
 await requestFailure(()=>velora({input:'entry',treeshake:choice,plugins:[virtual({entry:'export const value=1'})]}),'INVALID_OPTION');
''').value == {'type': 'boolean', 'value': True}
