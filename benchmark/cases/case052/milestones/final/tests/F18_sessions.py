# feature: F18
"""Acceptance tests for persistent rebuild, watch, and disposal behavior."""

from F18_helpers import f18_project


def test_explicit_rebuild_edits_failures_repair_and_invalid_configuration():
    f18_project({
        'entry.js': "import value from './choice';globalThis.answer=value;",
        'choice/index.js': 'export default 17;',
        'manifest.js': "import value from './pkg';globalThis.answer=value;",
        'pkg/package.json': '{"main":"first.js"}',
        'pkg/first.js': 'export default 101;',
        'pkg/second.js': 'export default 202;',
    }, r'''
await assert.rejects(()=>f18Context({format:'invalid-format'}),Error);
await assert.rejects(()=>f18Context({entryPoints:['entry.js','choice/index.js'],outfile:'out.js'}),Error);
const ctx=await f18Context();
try {
  assert.equal(f18Value(await ctx.rebuild()),17);
  f18Edit('choice/index.js','export default 29;');
  assert.equal(f18Value(await ctx.rebuild()),29);
  f18Edit('choice.js','export default 43;');
  assert.equal(f18Value(await ctx.rebuild()),43);
  f18Edit('choice.js','export default ;');
  await rejected(()=>ctx.rebuild());
  f18Edit('choice.js','export default 61;');
  assert.equal(f18Value(await ctx.rebuild()),61);
  fs.unlinkSync(path.join(project,'choice.js'));
  assert.equal(f18Value(await ctx.rebuild()),29);
  f18Edit('entry.js',"import value from './choice';globalThis.answer=[value,7];");
  assert.deepEqual(f18Value(await ctx.rebuild()),[29,7]);
} finally {await ctx.dispose();}
// A manifest edit changes resolution even though no source file changes.
const manifest=await f18Context({entryPoints:['manifest.js']});
try {
  assert.equal(f18Value(await manifest.rebuild()),101);
  f18Edit('pkg/package.json','{"main":"second.js"}');
  assert.equal(f18Value(await manifest.rebuild()),202);
} finally {await manifest.dispose();}
// Delivery to disk happens on every rebuild, not only the first.
const written=await f18Context({entryPoints:['manifest.js'],write:true,outfile:'delivered.js'});
try {
  await written.rebuild();
  assert.equal(executeCommonJS(fs.readFileSync(path.join(project,'delivered.js'),'utf8')).answer,202);
  f18Edit('pkg/second.js','export default 303;');
  await written.rebuild();
  assert.equal(executeCommonJS(fs.readFileSync(path.join(project,'delivered.js'),'utf8')).answer,303);
} finally {await written.dispose();}
''')


def test_active_cancellation_overlapping_requests_and_later_recovery():
    f18_project({}, r'''
let entered,release,generation=0,hold=true;
const ctx=await f18Context({entryPoints:['virtual'],plugins:[{
  name:'controlled-source',setup(build) {
    build.onStart(()=>{generation++});
    build.onResolve({filter:/^virtual$/},()=>({path:'source',namespace:'controlled'}));
    build.onLoad({filter:/.*/,namespace:'controlled'},async()=>{
      const current=generation;
      if(hold) {entered.resolve();await release.promise;}
      return {contents:`globalThis.answer=${current}`};
    });
  }
}]});
const settled=promise=>promise.then(value=>({value}),error=>({error}));
// Cancel a held build. Nothing outside the product shows when cancellation has taken effect,
// and a build that finishes first was simply not interrupted, so that outcome is measured
// again with a longer hold; a cancel that never interrupts anything runs out of attempts.
async function interrupt(overlap) {
  for(let grace=50;;grace*=2) {
    const before=generation;
    hold=true;entered=f18Deferred();release=f18Deferred();
    const requests=[settled(ctx.rebuild())];
    await f08Bounded(entered.promise);
    // An overlapping request shares the fate of the build that gets cancelled.
    if(overlap) requests.push(settled(ctx.rebuild()));
    const cancellation=ctx.cancel();
    await Promise.race([cancellation,f18Pause(grace)]);
    hold=false;release.resolve();
    await f08Bounded(cancellation);
    // Once cancellation has completed the session is usable at once: this request starts a
    // new build instead of joining the one that was cancelled.
    const later=await f08Bounded(settled(ctx.rebuild()));
    const outcomes=await f08Bounded(Promise.all(requests));
    assert.equal(later.error,undefined);
    assert.equal(f18Value(later.value),before+2);
    assert.equal(generation,before+2);
    assert.equal(new Set(outcomes.map(outcome=>'error' in outcome)).size,1);
    if('error' in outcomes[0]) {
      for(const {error} of outcomes) {
        assert.ok(error instanceof Error&&Array.isArray(error.errors)&&error.errors.length>0);
      }
      return;
    }
    for(const {value} of outcomes) assert.equal(f18Value(value),before+1);
    assert.ok(grace<3200,'Cancellation never interrupted an active build');
  }
}
try {
  entered=f18Deferred();release=f18Deferred();
  const first=ctx.rebuild(),second=ctx.rebuild();
  await f08Bounded(entered.promise);
  // This request arrives while the build is demonstrably in progress.
  const third=ctx.rebuild();
  release.resolve();
  const merged=await f08Bounded(Promise.all([first,second,third]));
  assert.deepEqual(merged.map(f18Value),[1,1,1]);
  assert.equal(generation,1);

  await interrupt(true);
  // With nothing active there is nothing to interrupt: the next rebuild is unaffected.
  const idle=generation;
  assert.equal(f18Value(await ctx.rebuild()),idle+1);
  await f08Bounded(ctx.cancel());
  assert.equal(f18Value(await ctx.rebuild()),idle+2);
  // Merging and cancellation keep working after they have been used once.
  hold=true;entered=f18Deferred();release=f18Deferred();
  const again=[ctx.rebuild(),ctx.rebuild()];
  await f08Bounded(entered.promise);
  release.resolve();
  assert.deepEqual((await f08Bounded(Promise.all(again))).map(f18Value),[idle+3,idle+3]);
  await interrupt(false);
  assert.equal(f18Value(await ctx.rebuild()),generation);
} finally {if(release) release.resolve();await ctx.dispose();}
''')


def test_watch_initial_edits_dependency_changes_resolution_and_repair():
    f18_project({
        'entry.js': "import value from './choice';globalThis.answer=value;",
        'pkg/package.json': '{"main":"first.js"}',
        'pkg/first.js': 'export default 3;',
        'pkg/second.js': 'export default 5;',
    }, r'''
const events=f18Events(),ctx=await f18Context({plugins:[events.plugin]});
try {
  await ctx.watch();
  await events.until(f18Failed);
  f18Edit('choice/index.js','export default 13;');
  await events.until(f18Is(13));
  f18Edit('choice/index.js','export default 23;');
  await events.until(f18Is(23));
  // An in-place, same-size edit keeps the file's identity and length.
  await f18Pause(20);
  fs.writeFileSync(path.join(project,'choice/index.js'),'export default 29;');
  await events.until(f18Is(29));
  f18Edit('choice.js','export default 37;');
  await events.until(f18Is(37));
  fs.unlinkSync(path.join(project,'choice.js'));
  await events.until(f18Is(29));
  f18Edit('entry.js',"import value from './new.js';globalThis.answer=value*2;");
  await events.until(f18Failed);
  f18Edit('new.js','export default 41;');
  await events.until(f18Is(82));
  fs.unlinkSync(path.join(project,'new.js'));
  await events.until(f18Failed);
  f18Edit('new.js','export default ;');
  await events.until(f18Failed);
  f18Edit('new.js','export default 53;');
  await events.until(f18Is(106));
  // A manifest that no source mentions by name still decides resolution.
  f18Edit('entry.js',"import value from './pkg';globalThis.answer=value;");
  await events.until(f18Is(3));
  f18Edit('pkg/package.json','{"main":"second.js"}');
  await events.until(f18Is(5));
} finally {await ctx.dispose();}
''')


def test_plugin_watched_files_directories_and_requested_delay():
    f18_project({'content.txt':'17','other.txt':'0','listing/a.txt':'a','second/c.txt':'c'}, r'''
const entry=(name,contents)=>fs.writeFileSync(path.join(project,name),contents);
const move=(from,to)=>fs.renameSync(path.join(project,from),path.join(project,to));
const first=[
  [()=>f18Edit('content.txt','31'),[31,['a.txt','c.txt']]],
  // In place and with the same length: neither the file identity nor its size changes.
  [()=>entry('content.txt','59'),[59,['a.txt','c.txt']]],
  [()=>entry('listing/b.txt','b'),[59,['a.txt','b.txt','c.txt']]],
  [()=>fs.unlinkSync(path.join(project,'listing/b.txt')),[59,['a.txt','c.txt']]],
];
const all=[...first,
  // A declared file keeps triggering, and later list entries count like the first.
  [()=>f18Edit('content.txt','47'),[47,['a.txt','c.txt']]],
  [()=>f18Edit('other.txt','100'),[147,['a.txt','c.txt']]],
  [()=>entry('second/d.txt','d'),[147,['a.txt','c.txt','d.txt']]],
  // A rename changes which entries exist without changing how many there are.
  [()=>move('listing/a.txt','listing/z.txt'),[147,['c.txt','d.txt','z.txt']]],
  [()=>move('listing/z.txt','listing/a.txt'),[147,['a.txt','c.txt','d.txt']]],
];
// One watch session; returns the time from each edit to its matching completion.
async function session(options, steps) {
  f18Edit('content.txt','17');f18Edit('other.txt','0');
  if(fs.existsSync(path.join(project,'listing/b.txt'))) fs.unlinkSync(path.join(project,'listing/b.txt'));
  if(fs.existsSync(path.join(project,'second/d.txt'))) fs.unlinkSync(path.join(project,'second/d.txt'));
  const events=f18Events(),starts=[],reactions=[];
  const ctx=await f18Context({entryPoints:['virtual'],plugins:[events.plugin,{
    name:'declared-inputs',setup(build) {
      build.onStart(()=>{starts.push(performance.now())});
      build.onResolve({filter:/^virtual$/},()=>({path:'source',namespace:'declared'}));
      build.onLoad({filter:/.*/,namespace:'declared'},()=>({
        contents:'globalThis.answer='+JSON.stringify([
          Number(fs.readFileSync(path.join(project,'content.txt'),'utf8'))+
            Number(fs.readFileSync(path.join(project,'other.txt'),'utf8')),
          [...fs.readdirSync(path.join(project,'listing')),...fs.readdirSync(path.join(project,'second'))].sort()]),
        watchFiles:[path.join(project,'content.txt'),path.join(project,'other.txt')],
        watchDirs:[path.join(project,'listing'),path.join(project,'second')],
      }));
    }
  }]});
  try {
    await ctx.watch(options);
    await events.until(f18Is([17,['a.txt','c.txt']]));
    const delay=options.delay||0;
    for(const [index,[edit,expected]] of steps.entries()) {
      const last=reactions.length ? reactions[reactions.length-1] : 0;
      // A selected long delay: one edit can reach a watcher as several events and a correct
      // watcher may run a further delayed build, so wait that out as measured on this
      // watcher; a start inside this edit's window can then only belong to this edit.
      // Otherwise vary where the edit falls relative to a polling watcher's cycle, so its
      // detection time is sampled rather than locked to one phase.
      await f18Pause(delay>1 ? (last||delay) : Math.max(20,last*[0.25,0.5,0.75][index%3]));
      const edited=performance.now();
      edit();
      await events.until(f18Is(expected));
      reactions.push(performance.now()-edited);
      // No automatic build may start inside the requested delay after an edit. A build
      // already under way before the edit is not a violation, so only starts at or
      // after the edit count; the matching completion proves a rebuild did follow.
      const early=starts.filter(time=>time>=edited&&time<edited+delay);
      assert.deepEqual(early,[],'Automatic rebuild started before the requested delay');
    }
  } finally {await ctx.dispose();}
  return reactions;
}
const omitted=await session({},all),zero=await session({delay:0},first),smallest=await session({delay:1},first);
// Zero additional delay by default, compared with the same watcher under a selected delay of
// a single millisecond rather than against a clock. Both sample the same detection time, so
// the default cannot be persistently slower; a loaded host may measure again.
for(const [options,reactions] of [[{},omitted],[{delay:0},zero]]) {
  let fastest=Math.min(...reactions);
  for(let round=0;fastest>2*Math.max(...smallest)&&round<3;round++) {
    smallest.push(...await session({delay:1},first));
    fastest=Math.min(fastest,...await session(options,first));
  }
  assert.ok(fastest<=2*Math.max(...smallest),'Default watch reaction exceeds that of a selected 1ms delay');
}
// The selected delay exceeds anything this watcher's own reaction time could account for, so
// a fixed internal wait that ignores the caller's value starts a build inside the window.
const slowest=Math.max(...omitted,...zero,...smallest);
await session({delay:Math.min(3000,Math.max(600,Math.ceil(2*slowest)))},first);
''')


def test_disposal_active_work_watch_server_and_cli_input_lifetime():
    f18_project({'entry.js':'globalThis.answer=19;'}, r'''
const http=require('node:http'),{spawn}=require('node:child_process');
function get(port) {
  return new Promise((resolve,reject)=>{
    const request=http.get({host:'127.0.0.1',port,path:'/output.js'},response=>{
      let body='';response.setEncoding('utf8');response.on('data',chunk=>body+=chunk);
      response.on('error',reject);response.on('end',()=>resolve({status:response.statusCode,body}));
    });
    request.on('error',reject);request.setTimeout(3000,()=>request.destroy(new Error('HTTP timeout')));
  });
}
// A reader can catch a file between truncation and rewrite. Retry incomplete
// syntax within the existing bound, retaining its cause if it never becomes valid.
function delivered(name, format) {
  let code;
  try {code=fs.readFileSync(path.join(project,name),'utf8');}
  catch(error) {if(error.code==='ENOENT') return undefined;throw error;}
  return (format==='cjs' ? executeCommonJS : execute)(code).answer;
}
const untilDelivered=probe=>f18Until(probe,error=>error.name==='SyntaxError');
const events=f18Events(),entered=f18Deferred(),release=f18Deferred();
let hold=false,starts=0;
const ctx=await f18Context({write:true,outfile:'output.js',plugins:[events.plugin,{
  name:'disposal-gate',setup(build) {
    build.onStart(async()=>{starts++;if(hold){entered.resolve();await release.promise;}});
  }
}]});
try {
  await ctx.watch();
  assert.deepEqual((await events.next()).errors,[]);
  await untilDelivered(()=>delivered('output.js','cjs')===19);
  const server=await ctx.serve({host:'127.0.0.1',port:0});
  const response=await f08Bounded(get(server.port));
  assert.equal(response.status,200);assert.equal(executeCommonJS(response.body).answer,19);
  // Prove the watcher and the server are live, and how fast this watcher reacts.
  const liveEdit=performance.now();
  f18Edit('entry.js','globalThis.answer=23;');
  await untilDelivered(()=>delivered('output.js','cjs')===23);
  const reaction=performance.now()-liveEdit;
  const live=await f08Bounded(get(server.port));
  assert.equal(live.status,200);assert.equal(executeCommonJS(live.body).answer,23);
  hold=true;
  const active=ctx.rebuild().then(result=>({result}),error=>({error}));
  await f08Bounded(entered.promise);
  const disposing=ctx.dispose();
  release.resolve();
  await f08Bounded(disposing);
  const settled=await f08Bounded(active);
  if(settled.error) assert.ok(Array.isArray(settled.error.errors)&&settled.error.errors.length>0);
  else assert.deepEqual(settled.result.errors,[]);
  await assert.rejects(()=>ctx.rebuild(),Error);
  await ctx.dispose();
  const finalBytes=fs.readFileSync(path.join(project,'output.js'));
  const finalStarts=starts;
  f18Edit('entry.js','globalThis.answer=73;');
  // The quiet window covers several reaction times of this very watcher, so a
  // slowly polling watcher that survived disposal cannot finish outside it.
  await f18Pause(Math.min(10000,Math.max(1000,3*reaction)));
  assert.equal(starts,finalStarts);
  assert.deepEqual(fs.readFileSync(path.join(project,'output.js')),finalBytes);
  await assert.rejects(()=>get(server.port),error=>error.code==='ECONNREFUSED');
} finally {release.resolve();await ctx.dispose();}

for(const forever of [false,true]) {
  f18Edit('entry.js','globalThis.answer=29;');
  const destination=forever?'forever.js':'ordinary.js';
  const child=spawn(path.join(process.cwd(),'velnora'),['entry.js','--outfile='+destination,
    forever?'--watch=forever':'--watch','--log-level=silent'],{cwd:project,stdio:['pipe','pipe','pipe']});
  let stderr='',closed=false;
  child.stdout.resume();child.stderr.on('data',data=>stderr+=data);
  const exit=new Promise((resolve,reject)=>{
    child.on('error',reject);child.on('exit',(code,signal)=>{closed=true;resolve({code,signal});});
  });
  const value=()=>{
    assert.equal(closed,false,'CLI exited before expected: '+stderr);
    return delivered(destination);
  };
  try {
    await untilDelivered(()=>value()===29);
    // Both modes must really watch while input is open, not build once and wait.
    f18Edit('entry.js','globalThis.answer=31;');
    await untilDelivered(()=>value()===31);
    child.stdin.end();
    if(forever) {
      // Prove continued work, rather than only a surviving process.
      await f18Pause(100);
      f18Edit('entry.js','globalThis.answer=47;');
      await untilDelivered(()=>value()===47);
      f18Edit('entry.js','globalThis.answer=53;');
      await untilDelivered(()=>value()===53);
    } else {
      assert.deepEqual(await f08Bounded(exit),{code:0,signal:null});
    }
  } finally {
    if(!closed) child.kill('SIGTERM');
    await f08Bounded(exit);
  }
}
''')
