# feature: F08
"""Plugin observations layered on the existing build and execution drivers."""

from F02_helpers import f02_assert_completed
from F07_helpers import f07_execute


F08_JS = r'''
async function f08Failure(operation, pluginName, text) {
  const error=await rejected(operation);
  const diagnostic=error.errors.find(item=>item.pluginName===pluginName && item.text===text);
  assert.ok(diagnostic, 'Missing attributed plugin diagnostic: '+JSON.stringify(error.errors));
  return error;
}
async function f08Bounded(promise) {
  let timer;
  try {
    return await Promise.race([promise,new Promise((_,reject)=>{
      timer=setTimeout(()=>reject(new Error('Plugin notification did not arrive')),10000);
    })]);
  } finally { clearTimeout(timer); }
}
'''


def f08_execute(files, body, *, timeout=60.0):
    return f07_execute(files, F08_JS + body, timeout=timeout)


def f08_project(files, body):
    return f02_assert_completed(f08_execute(files, body))
