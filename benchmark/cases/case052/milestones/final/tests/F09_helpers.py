# feature: F09
"""Asset observations extending the existing build and execution drivers."""

from F02_helpers import f02_assert_completed
from F07_helpers import f07_execute


F09_JS = r'''
async function f09Bundle(source, loaders, options={}) {
  return f06Build({bundle:true, format:'cjs', target:'es2020',
    outfile:'out/main.js', loader:loaders,
    stdin:{contents:source, resolveDir:project, sourcefile:'entry.js'}, ...options});
}
function f09Outputs(result) {
  const files=new Map();
  for(const file of result.outputFiles) {
    assert.ok(!files.has(file.path), 'Duplicate output path');
    files.set(file.path,Buffer.from(file.contents));
  }
  return files;
}
function f09Main(result) {
  const file=result.outputFiles.find(f=>f.path===path.join(project,'out/main.js'));
  assert.ok(file, 'Missing requested JavaScript output');
  return file.text;
}
function f09Value(result) {
  const module={exports:{}};
  return execute(f09Main(result),{module,exports:module.exports,Buffer}).answer;
}
async function f09TransformValue(input, loader, options={}) {
  const result=await api.transform(input,{loader,format:'cjs',target:'es2020',...options});
  const module={exports:{}};
  execute(result.code,{module,exports:module.exports,Buffer});
  return module.exports;
}
function f09DataURL(value) {
  assert.equal(typeof value,'string');
  assert.ok(value.startsWith('data:'), 'Expected a self-contained data URL');
  const comma=value.indexOf(',');
  assert.ok(comma>=5, 'Missing data URL separator');
  const header=value.slice(5,comma).split(';');
  const payload=value.slice(comma+1);
  const base64=header.slice(1).some(p=>p.toLowerCase()==='base64');
  // Percent escapes represent bytes, including non-UTF-8 bytes. Literal text
  // represents its UTF-8 bytes. Decode the URL grammar, not product internals.
  const pieces=payload.split(/(%[0-9a-fA-F]{2})/).map(p=>
    /^%[0-9a-fA-F]{2}$/.test(p) ? Buffer.from([parseInt(p.slice(1),16)]) : Buffer.from(p));
  const decoded=Buffer.concat(pieces);
  return {type:header[0].toLowerCase(), bytes:base64 ? Buffer.from(atob(decoded.toString()),'latin1') : decoded};
}
'''


def f09_execute(files, body):
    return f07_execute(files, F09_JS + body)


def f09_project(files, body):
    return f02_assert_completed(f09_execute(files, body))
