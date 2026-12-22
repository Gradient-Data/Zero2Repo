# feature: F17
"""Bounded public watcher observations, reusing graph, execution and CLI probes."""
from F16_helpers import pipeline_probe


def watch_probe(body):
    return pipeline_probe(r'''
const {watch} = await import('velora');
const {unlinkSync, appendFileSync} = await import('node:fs');
const {performance} = await import('node:perf_hooks');
const ownedWatches = [];
const ownedCliWatches = [];
async function eventually(predicate, label = 'watch observation', timeout = 10000) {
  const deadline = performance.now() + timeout;
  while (!predicate()) {
    assert.ok(performance.now() < deadline, 'Timed out: ' + label);
    await pause(20);
  }
}
function watchOptions(g, extra = {}) {
  return {input:g.id('main.js'),output:{file:g.id('out.cjs'),format:'cjs',exports:'named'},
    onwarn() {},...extra};
}
function trackedWatch(options) {
  const state = {events:[], changes:[], results:[], closed:false};
  state.watcher = watch(options);
  ownedWatches.push(state);
  state.watcher.on('event', e => {
    state.events.push({event:e,time:performance.now()});
    if (e.code === 'BUNDLE_END') state.results.push(e.result);
  });
  state.watcher.on('change',(id,details)=>state.changes.push({id,event:details.event}));
  state.count = code => state.events.filter(r=>r.event.code===code).length;
  state.ready = async (after=0) => {
    await eventually(()=>state.count('END')>after, 'watch END');
    // Allow the native filesystem watcher to become ready before controlled edits.
    await pause(150);
  };
  state.stop = async () => {
    if (!state.closed) { await state.watcher.close(); state.closed=true; }
  };
  return state;
}
function fileValue(g, file='out.cjs') {
  return plain(execute({code:readFileSync(g.id(file),'utf8')}));
}
async function generatedValue(result) {
  const output=await result.generate({format:'cjs',exports:'named'});
  return plain(execute(entryChunk(output)));
}
async function nextEdit(state,g,name,text) {
  const ends=state.count('END');
  writeFileSync(g.id(name),text);
  await state.ready(ends);
}
function startWatchCli(g,args) {
  const child=spawn(process.execPath,[cliPath,...args],{
    cwd:g.root,stdio:['ignore','pipe','pipe'],
    env:{...process.env,FORCE_COLOR:'0',NO_COLOR:'1',VELORA_FILTER_LOGS:''}
  });
  const state={child,stdout:'',stderr:'',ended:false,error:null};
  child.stdout.setEncoding('utf8');child.stderr.setEncoding('utf8');
  child.stdout.on('data',s=>state.stdout+=s);child.stderr.on('data',s=>state.stderr+=s);
  state.done=new Promise(resolve=>{
    child.once('error',error=>{state.error=error;resolve();});
    child.once('close',()=>{state.ended=true;resolve();});
  });
  ownedCliWatches.push(state);
  state.check=()=>{if(state.error) throw state.error; assert.ok(!state.ended,state.stderr);};
  return state;
}
try {
''' + body + r'''
} finally {
  for (const state of ownedWatches) {
    await state.stop();
    for (const result of state.results) await result.close();
  }
  for (const state of ownedCliWatches) {
    if (!state.ended) state.child.kill('SIGTERM');
    await Promise.race([state.done,pause(1500)]);
    if (!state.ended) {state.child.kill('SIGKILL');await state.done;}
    if(state.error) throw state.error;
  }
}
''')
