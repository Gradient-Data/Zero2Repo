# feature: F16
"""CLI stdin transport and bounded ownership of delayed-entry commands."""

from F15_helpers import configuration_probe


def pipeline_probe(body):
    return configuration_probe(r'''
const {spawn} = await import('node:child_process');
function pipedCli(g, args, input) {
  const result = spawnSync(process.execPath, [cliPath, ...args], {
    cwd:g.root, input, encoding:'utf8', timeout:15000,
    env:{...process.env, FORCE_COLOR:'0', NO_COLOR:'1', VELORA_FILTER_LOGS:''}
  });
  if(result.error) throw result.error;
  assert.equal(result.signal,null);
  return result;
}
function cliFailure(result) {
  assert.equal(result.status,1);
  assert.ok(result.stderr.trim().length>0,'failure must be reported on stderr');
}
const pause = ms => new Promise(resolve=>setTimeout(resolve,ms));
async function delayedCli(g, args, action) {
  const child=spawn(process.execPath,[cliPath,...args],{
    cwd:g.root,stdio:['ignore','pipe','pipe'],
    env:{...process.env,FORCE_COLOR:'0',NO_COLOR:'1',VELORA_FILTER_LOGS:''}
  });
  let stdout='',stderr='',ended=false;
  child.stdout.setEncoding('utf8');child.stderr.setEncoding('utf8');
  child.stdout.on('data',s=>stdout+=s);child.stderr.on('data',s=>stderr+=s);
  let timer;
  const completion=new Promise((resolve,reject)=>{
    child.once('error',reject);
    child.once('close',(status,signal)=>{ended=true;resolve({status,signal,stdout,stderr})});
  });
  const deadline=new Promise((_,reject)=>{
    timer=setTimeout(()=>reject(new Error('delayed CLI did not complete')),12000);
  });
  try {
    return await Promise.race([(async()=>{
      await action({alive:()=>!ended,output:()=>({stdout,stderr})});
      const result=await completion;
      assert.equal(result.signal,null);
      return result;
    })(),deadline]);
  } finally {
    clearTimeout(timer);
    if(!ended) {child.kill('SIGKILL');await completion;}
  }
}
''' + body)
