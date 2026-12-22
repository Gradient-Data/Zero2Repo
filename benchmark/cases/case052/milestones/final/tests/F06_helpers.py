# feature: F06
"""Build delivery observations using the earlier real-product drivers."""

from _helpers import parse_json, run_command, temporary_project
from F02_helpers import F02_ROOT, f02_assert_completed
from F03_helpers import f03_execute
from F05_helpers import f05_declarations, f05_rules


F06_JS = r'''
const fs = require('node:fs');
const path = require('node:path');
async function f06Build(options={}) {
  return api.build({absWorkingDir:project, write:false, logLevel:'silent', ...options});
}
function f06Files(result) {
  const files = new Map();
  for (const file of result.outputFiles) {
    assert.ok(!files.has(file.path), 'Duplicate output path');
    assert.deepEqual(Buffer.from(file.contents), Buffer.from(file.text, 'utf8'));
    files.set(path.relative(project, file.path), file);
  }
  return files;
}
function f06Answer(file, supplied={}, format) {
  return (format==='cjs' ? executeCommonJS : execute)(file.text, supplied).answer;
}
function f06Exports(file) {
  const module={exports:{}};
  execute(file.text, {module, exports:module.exports});
  return plain(module.exports);
}
function f06Put(name, contents) {
  const destination=path.join(project,name);
  fs.mkdirSync(path.dirname(destination), {recursive:true});
  fs.writeFileSync(destination, contents);
}
function f06DiskFiles(name) {
  const root=path.join(project,name);
  if (fs.statSync(root,{throwIfNoEntry:false})===undefined) return [];
  function visit(directory) {
    return fs.readdirSync(directory,{withFileTypes:true}).flatMap(item=>{
      const file=path.join(directory,item.name);
      return item.isDirectory() ? visit(file) : [path.relative(root,file)];
    });
  }
  return visit(root).sort();
}
'''


def f06_execute(files, body, *, timeout=60.0):
    return f03_execute(files, F06_JS + body, timeout=timeout)


def f06_project(files, body):
    return f02_assert_completed(f06_execute(files, body))


def f06_go(source, files=None):
    """Run a real public Go API client in the product's module, offline."""
    with temporary_project({"probe.go": source, **(files or {})}, prefix="f06-go-") as project:
        result = run_command(
            ["go", "run", project / "probe.go", project], cwd=F02_ROOT, timeout=120,
        )
        assert result.returncode == 0, result.stderr.decode()
        return parse_json(result.stdout)


def f06_css_dimensions(source):
    """Read simple dimension declarations without fixing numeric spelling."""
    result = []
    for selector, body in f05_rules(source):
        declarations = []
        for name, value in f05_declarations(body):
            assert len(value) == 1 and isinstance(value[0], str), value
            assert value[0][-2:].lower() == "px", value
            declarations.append((name.lower(), float(value[0][:-2])))
        result.append((selector, declarations))
    return result
