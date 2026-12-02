# feature: F18
"""Bounded session observations using the existing plugin and project driver."""

from F02_helpers import f02_assert_completed
from F08_helpers import f08_execute


F18_JS = r'''
function f18Deferred() {
  let resolve;
  const promise=new Promise(r=>resolve=r);
  return {promise,resolve};
}
const f18Pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function f18Until(probe, retryError) {
  const deadline=performance.now()+10000;
  let pendingError;
  do {
    try {
      const ready=await probe();
      pendingError=undefined;
      if(ready) return;
    } catch(error) {
      if(!retryError || !retryError(error)) throw error;
      pendingError=error;
    }
    await f18Pause(20);
  } while(performance.now()<deadline);
  if(pendingError) throw pendingError;
  throw new Error('Expected observable did not arrive');
}
function f18Events() {
  const pending=[];
  let wake;
  return {
    plugin:{name:'session-observer',setup(build) {
      build.onEnd(result=>{
        pending.push(result);
        if(wake) {wake();wake=undefined;}
      });
    }},
    async next() {
      if(!pending.length) await f08Bounded(new Promise(resolve=>wake=resolve));
      assert.ok(pending.length>0);
      return pending.shift();
    },
    // Consume completions until one satisfies check. Extra intermediate builds a
    // correct watcher may run (e.g. after mkdir, before the atomic rename) are
    // skipped; a stale or missing rebuild ends as a bounded failure that reports
    // the last mismatch.
    async until(check) {
      const deadline=performance.now()+10000;
      let mismatch=new Error('No build completion arrived');
      while(performance.now()<deadline) {
        if(!pending.length) {
          let timer;
          await Promise.race([new Promise(resolve=>wake=resolve),
            new Promise(resolve=>timer=setTimeout(resolve,Math.max(1,deadline-performance.now())))]);
          clearTimeout(timer);
          if(!pending.length) break;
        }
        const result=pending.shift();
        try {check(result);return result;} catch(error) {mismatch=error;}
      }
      throw mismatch;
    },
  };
}
function f18Is(expected) {
  return result=>assert.deepEqual(f18Value(result),expected);
}
function f18Failed(result) {
  assert.ok(result.errors.length>0,'Expected a failed build completion');
}
function f18Value(result) {
  assert.deepEqual(result.errors,[]);
  assert.equal(result.outputFiles.length,1);
  return plain(f07Scope(result).answer);
}
function f18Edit(name, contents) {
  const file=path.join(project,name);
  fs.mkdirSync(path.dirname(file),{recursive:true});
  fs.writeFileSync(file+'.pending',contents);
  fs.renameSync(file+'.pending',file);
}
async function f18Context(options={}) {
  return api.context({absWorkingDir:project,entryPoints:['entry.js'],bundle:true,
    format:'cjs',write:false,logLevel:'silent',...options});
}
'''


def f18_execute(files, body):
    return f08_execute(files, F18_JS + body, timeout=300.0)


def f18_project(files, body):
    return f02_assert_completed(f18_execute(files, body))
