# feature: F17
"""Acceptance tests of public watch builds and their delivered behavior."""
from F17_helpers import watch_probe


def test_F17_T01():
    assert watch_probe(r'''
const g=graph({'main.js':"import {value} from './dep.js'; export const answer=value*3;",'dep.js':'export const value=7;'});
const s=trackedWatch(watchOptions(g));await s.ready();
assert.deepEqual(fileValue(g),{answer:21});
await nextEdit(s,g,'dep.js','export const value=11;');
assert.deepEqual(fileValue(g),{answer:33});
await nextEdit(s,g,'dep.js','export const value = ;');
assert.ok(s.events.some(r=>r.event.code==='ERROR' && r.event.error),'failed run is observable');
const completed=s.count('BUNDLE_END');
await nextEdit(s,g,'dep.js','export const value=13;');
assert.ok(s.count('BUNDLE_END')>completed,'watch recovers');
assert.deepEqual(fileValue(g),{answer:39});
''').value == {'type': 'boolean', 'value': True}


def test_F17_T02():
    assert watch_probe(r'''
const g=graph({'main.js':'export const value=17;','watched/seed':'seed'});
const s=trackedWatch(watchOptions(g,{plugins:[{name:'directory',buildStart(){this.addWatchFile(g.id('watched'));}}]}));
await s.ready();
for(const code of ['START','BUNDLE_START','BUNDLE_END','END']) assert.ok(s.count(code)>0,code);
const start=s.events.find(r=>r.event.code==='BUNDLE_START').event;
const end=s.events.find(r=>r.event.code==='BUNDLE_END').event;
assert.equal(start.input,g.id('main.js'));assert.deepEqual(start.output,[g.id('out.cjs')]);
assert.equal(end.input,g.id('main.js'));assert.deepEqual(end.output,[g.id('out.cjs')]);
assert.deepEqual(await generatedValue(end.result),{value:17});
await nextEdit(s,g,'watched/new','one');
assert.ok(s.changes.some(c=>c.id===g.id('watched/new') && c.event==='create'));
await nextEdit(s,g,'watched/new','two');
assert.ok(s.changes.some(c=>c.id===g.id('watched/new') && c.event==='update'));
let n=s.count('END');unlinkSync(g.id('watched/new'));await s.ready(n);
assert.ok(s.changes.some(c=>c.id===g.id('watched/new') && c.event==='delete'));
await nextEdit(s,g,'main.js','export const value = ;');
const failure=s.events.find(r=>r.event.code==='ERROR').event;
assert.ok(failure.error instanceof Error);
''').value == {'type': 'boolean', 'value': True}


def test_F17_T03():
    assert watch_probe(r'''
// The module text stays fixed: only the registered transform dependency changes.
const g=graph({'main.js':'export const value=0;','extra.txt':'23','folder/item':'a','asset.txt':'first'});
const s=trackedWatch(watchOptions(g,{plugins:[{name:'dependencies',
  transform(code,id){if(id===g.id('main.js')){this.addWatchFile(g.id('extra.txt'));this.addWatchFile(g.id('folder'));
    return 'export const value='+Number(readFileSync(g.id('extra.txt'),'utf8'))+'; export const files='+JSON.stringify(readdirSync(g.id('folder')).sort())+';';}},
  buildStart(){this.emitFile({type:'asset',fileName:'data.txt',originalFileName:g.id('asset.txt'),source:readFileSync(g.id('asset.txt'),'utf8')});}
}]}));await s.ready();
assert.deepEqual(fileValue(g),{value:23,files:['item']});assert.equal(readFileSync(g.id('data.txt'),'utf8'),'first');
await nextEdit(s,g,'extra.txt','29');assert.deepEqual(fileValue(g),{value:29,files:['item']});
await nextEdit(s,g,'folder/added','b');assert.deepEqual(fileValue(g),{value:29,files:['added','item']});
await nextEdit(s,g,'asset.txt','revised');assert.equal(readFileSync(g.id('data.txt'),'utf8'),'revised');
// Registration in a build hook (rather than a transformation) also triggers useful work.
const h=graph({'main.js':'export const value=1;','side.txt':'old'});
const t=trackedWatch(watchOptions(h,{plugins:[{name:'file',buildStart(){this.addWatchFile(h.id('side.txt'));this.emitFile({type:'asset',fileName:'side.out',source:readFileSync(h.id('side.txt'),'utf8')});}}]}));
await t.ready();assert.equal(readFileSync(h.id('side.out'),'utf8'),'old');
await nextEdit(t,h,'side.txt','new');assert.equal(readFileSync(h.id('side.out'),'utf8'),'new');
''').value == {'type': 'boolean', 'value': True}


def test_F17_T04():
    assert watch_probe(r'''
const g=graph({'main.js':"import {v} from './blocked.js'; export const value=v;",'blocked.js':'export const v=2;','unrelated.js':'export const v=3;'});
const disabled=graph({'main.js':'export const value=90;'});
const live=graph({'main.js':'export const value=4;'});
const records=[],invalid=[];
const s=trackedWatch([watchOptions(g,{watch:{include:g.id('**/*.js'),exclude:g.id('blocked.js'),onInvalidate:id=>invalid.push(id)},plugins:[{name:'effects',buildStart(){records.push('build');}}]}),watchOptions(disabled,{watch:false,plugins:[{name:'disabled-evidence',buildStart(){records.push('disabled');}}]})]);
const control=trackedWatch(watchOptions(live));await s.ready();await control.ready();
assert.deepEqual(fileValue(g),{value:2});assert.deepEqual(fileValue(live),{value:4});
assert.equal(existsSync(disabled.id('out.cjs')),false);assert.ok(!records.includes('disabled'));
const baseline={events:s.events.length,changes:s.changes.length,invalid:invalid.length,builds:records.length,bytes:readFileSync(g.id('out.cjs'),'utf8')};
writeFileSync(g.id('blocked.js'),'export const v=5;');writeFileSync(g.id('unrelated.js'),'export const v=6;');writeFileSync(disabled.id('main.js'),'export const value=91;');
await nextEdit(control,live,'main.js','export const value=8;');assert.deepEqual(fileValue(live),{value:8});await pause(450);
assert.equal(s.events.length,baseline.events);assert.equal(s.changes.length,baseline.changes);assert.equal(invalid.length,baseline.invalid);assert.equal(records.length,baseline.builds);
assert.equal(readFileSync(g.id('out.cjs'),'utf8'),baseline.bytes);assert.equal(existsSync(disabled.id('out.cjs')),false);
await nextEdit(s,g,'main.js',"import {v} from './blocked.js'; export const value=v+10;");
assert.equal(fileValue(g).value,15);assert.ok(invalid.includes(g.id('main.js')));assert.ok(records.length>baseline.builds);
// include restricts real dependencies as well, rather than merely excluding by name.
const h=graph({'main.js':"import {v} from './dep.js';export const value=v;",'dep.js':'export const v=12;'});
const t=trackedWatch(watchOptions(h,{watch:{include:h.id('main.js')}}));await t.ready();
const before=t.events.length;writeFileSync(h.id('dep.js'),'export const v=14;');
await nextEdit(control,live,'main.js','export const value=9;');await pause(450);
assert.equal(t.events.length,before);assert.equal(fileValue(h).value,12);
await nextEdit(t,h,'main.js',"import {v} from './dep.js';export const value=v+1;");assert.equal(fileValue(h).value,15);
''').value == {'type': 'boolean', 'value': True}


def test_F17_T05():
    assert watch_probe(r'''
const a=graph({'main.js':'export const value=1;'}),b=graph({'main.js':'export const value=2;'});
const s=trackedWatch([watchOptions(a,{watch:{buildDelay:250}}),watchOptions(b,{watch:{buildDelay:750}})]);
await s.ready();const ends=s.count('END'),offset=s.events.length;
// Timestamps precede the actual writes. Change delivery is deliberately not the clock origin.
const first=performance.now();writeFileSync(a.id('main.js'),'export const value=3;');
await pause(400);const latest=performance.now();writeFileSync(a.id('main.js'),'export const value=5;');
await s.ready(ends);
const starts=s.events.slice(offset).filter(r=>r.event.code==='START');assert.ok(starts.length>0);
// 30ms permits timer/clock granularity; reference clears this with roughly 750ms.
assert.ok(starts[0].time-first>=720,'longest configured quiet period');
assert.ok(starts[0].time-latest>=720,'quiet period resets from latest mutation');
assert.deepEqual(fileValue(a),{value:5});assert.deepEqual(fileValue(b),{value:2});
// The default is judged by progress during edits, not by an internal timer
// value or a fixed maximum build latency. Keep editing until a fresh build
// completes, including when the assertion fails (the bounded wait then fails).
const live=graph({'main.js':'export const value=0;'});
const defaultWatch=trackedWatch(watchOptions(live));await defaultWatch.ready();
assert.deepEqual(fileValue(live),{value:0});
let edits=0;
const writer=setInterval(()=>{
  edits++;
  writeFileSync(live.id('main.js'),'export const value='+edits+';');
},20);
try {
  await eventually(()=>edits>=10,'continuing source edits');
  const completed=defaultWatch.count('BUNDLE_END');
  await eventually(()=>defaultWatch.count('BUNDLE_END')>completed && fileValue(live).value>=10,
    'default watch completes useful work while edits continue');
  const value=fileValue(live).value;
  assert.ok(Number.isInteger(value) && value>=10 && value<=edits);
  assert.ok(defaultWatch.changes.length>=2,'recurring changes reached the watcher');
} finally {clearInterval(writer);}

''').value == {'type': 'boolean', 'value': True}


def test_F17_T06():
    assert watch_probe(r'''
for(const skipWrite of [false,true]) {
  const g=graph({'main.js':'export const value=31;','out.cjs':'module.exports={sentinel:true};'}),invalid=[];
  const s=trackedWatch(watchOptions(g,{watch:{skipWrite,onInvalidate:id=>invalid.push(id)}}));await s.ready();
  assert.deepEqual(await generatedValue(s.results.at(-1)),{value:31});
  assert.deepEqual(fileValue(g),skipWrite?{sentinel:true}:{value:31});
  await nextEdit(s,g,'main.js','export const value=37;');
  assert.ok(invalid.includes(g.id('main.js')));
  assert.deepEqual(await generatedValue(s.results.at(-1)),{value:37});
  assert.deepEqual(fileValue(g),skipWrite?{sentinel:true}:{value:37});
}
''').value == {'type': 'boolean', 'value': True}


def test_F17_T07():
    assert watch_probe(r'''
const g=graph({'main.js':'export const value=41;','notify.cjs':"require('node:fs').appendFileSync(process.argv[2], process.argv[3]+'\\n');"});
const log=g.id('notifications');
const commands=['onStart','onBundleStart','onBundleEnd','onEnd','onError'];
const args=['main.js','--file','out.cjs','--format','cjs','--watch'];
for(const name of commands) args.push('--watch.'+name,`${process.execPath} ${g.id('notify.cjs')} ${log} ${name}`);
const child=startWatchCli(g,args);
const lines=()=>existsSync(log)?readFileSync(log,'utf8').trim().split('\n'):[];
await eventually(()=>{child.check();return existsSync(g.id('out.cjs')) && commands.slice(0,4).every(name=>lines().includes(name));});
assert.deepEqual(fileValue(g),{value:41});
for(const name of commands.slice(0,4)) assert.ok(lines().includes(name),name);
assert.ok(!lines().includes('onError'),'successful build does not signal failure');
const completed=lines().filter(name=>name==='onBundleEnd').length;
writeFileSync(g.id('main.js'),'export const value = ;');
await eventually(()=>{child.check();return lines().includes('onError');});
assert.ok(child.stderr.trim().length>0,'CLI reports failed build on stderr');
assert.equal(lines().filter(name=>name==='onBundleEnd').length,completed);
assert.equal(fileValue(g).value,41);await pause(150);
writeFileSync(g.id('main.js'),'export const value=43;');
await eventually(()=>{child.check();return lines().filter(name=>name==='onBundleEnd').length>completed;});
assert.equal(fileValue(g).value,43);
''').value == {'type': 'boolean', 'value': True}


def test_F17_T08():
    assert watch_probe(r'''
const g=graph({'main.js':'export const value=1;'});let entered=false,release,gate=false;const invalidations=[];
const s=trackedWatch(watchOptions(g,{watch:{onInvalidate:id=>invalidations.push(id)},plugins:[{name:'gate',async buildStart(){if(gate){gate=false;entered=true;await new Promise(r=>release=r);}}}]}));
await s.ready();assert.equal(fileValue(g).value,1);
const ends=s.count('END');gate=true;writeFileSync(g.id('main.js'),'export const value=2;');
await eventually(()=>entered,'gated build entered');
// Keep the build gated past native filesystem event coalescing, then observe
// the second invalidation positively before releasing the build.
await pause(200);const before=invalidations.length;
writeFileSync(g.id('main.js'),'export const value=3;');
await eventually(()=>invalidations.length>before,'invalidation during active build');release();
await eventually(()=>s.count('END')>=ends+2,'subsequent build after active invalidation');
assert.equal(fileValue(g).value,3);
''').value == {'type': 'boolean', 'value': True}


def test_F17_T09():
    assert watch_probe(r'''
const g=graph({'main.js':'export const value=1;'});
const s=trackedWatch(watchOptions(g));let release,entered=false;
s.watcher.on('event',async e=>{if(e.code==='START' && !entered){entered=true;await new Promise(r=>release=r);}});
await eventually(()=>entered,'START subscriber entered');
await pause(250);assert.equal(s.count('BUNDLE_START'),0,'next notification awaits START subscriber');
release();await s.ready();assert.equal(fileValue(g).value,1);
let changeEntered=false,changeRelease;const marks=[];
s.watcher.on('change',async()=>{marks.push('entered');changeEntered=true;await new Promise(r=>changeRelease=r);marks.push('settled');});
const offset=s.events.length,ends=s.count('END');writeFileSync(g.id('main.js'),'export const value=7;');
await eventually(()=>changeEntered,'change subscriber entered');
await pause(250);assert.equal(s.events.length,offset,'build notifications await change subscriber');
assert.deepEqual(marks,['entered']);changeRelease();await s.ready(ends);
assert.deepEqual(marks,['entered','settled']);assert.equal(fileValue(g).value,7);
''').value == {'type': 'boolean', 'value': True}


def test_F17_T10():
    assert watch_probe(r'''
const g=graph({'main.js':'export const value=1;'}),live=graph({'main.js':'export const value=1;'});
let subscriberClosed=false,pluginClosed=false;
const hookFile=g.id('builds');writeFileSync(hookFile,'');
const s=trackedWatch(watchOptions(g,{plugins:[{name:'persistent-evidence',buildStart(){appendFileSync(hookFile,'build\n');},closeWatcher(){pluginClosed=true;}}]}));
s.watcher.on('close',()=>{subscriberClosed=true;});
const control=trackedWatch(watchOptions(live));await s.ready();await control.ready();
await nextEdit(s,g,'main.js','export const value=2;');assert.equal(fileValue(g).value,2);
await s.stop();assert.equal(subscriberClosed,true);assert.equal(pluginClosed,true);
const before={events:s.events.length,bytes:readFileSync(g.id('out.cjs'),'utf8'),hooks:readFileSync(hookFile,'utf8')};
writeFileSync(g.id('main.js'),'export const value=3;');
await nextEdit(control,live,'main.js','export const value=3;');assert.equal(fileValue(live).value,3);await pause(500);
assert.equal(s.events.length,before.events);assert.equal(readFileSync(g.id('out.cjs'),'utf8'),before.bytes);
assert.equal(readFileSync(hookFile,'utf8'),before.hooks,'closing stops actual plugin work as well as delivery');
''').value == {'type': 'boolean', 'value': True}


def test_F17_T11():
    assert watch_probe(r'''
const g=graph({'main.js':'export const value=11;','other.js':'export const value=19;',
  'notify.cjs':"require('node:fs').appendFileSync(process.argv[2], 'end\\n');",
  'velora.config.mjs':"export default {input:'main.js',output:{file:'out.cjs',format:'cjs'}};"});
const log=g.id('completed');
const child=startWatchCli(g,['--config','velora.config.mjs','--watch','--watch.onEnd',`${process.execPath} ${g.id('notify.cjs')} ${log}`]);
const completions=()=>existsSync(log)?readFileSync(log,'utf8').trim().split('\n').length:0;
await eventually(()=>{child.check();return completions()>=1;});assert.equal(fileValue(g).value,11);await pause(200);
writeFileSync(g.id('velora.config.mjs'),"export default {input:'other.js',output:{file:'revised.cjs',format:'cjs'}};");
await eventually(()=>{child.check();return completions()>=2;});assert.equal(fileValue(g,'revised.cjs').value,19);
const h=graph({'main.js':'export const value=23;'});
const control=trackedWatch(watchOptions(h));await control.ready();assert.equal(fileValue(h).value,23);await control.stop();
const invalid=trackedWatch(watchOptions(h,{input:h.id('out.cjs')}));await invalid.ready();
assert.ok(invalid.events.some(r=>r.event.code==='ERROR' && r.event.error instanceof Error),'generated output input is refused through ERROR');
assert.equal(invalid.count('BUNDLE_END'),0);
''').value == {'type': 'boolean', 'value': True}
