# feature: F10
"""CSS bundle observations using the earlier build, asset and CSS tools."""

from F05_helpers import f05_declarations, f05_rules
from F02_helpers import f02_assert_completed
from F09_helpers import f09_execute


F10_JS = r'''
function f10CSS(result, name='out/main.css') {
  const file=f09Outputs(result).get(path.join(project,name));
  assert.ok(file, 'Missing requested CSS output');
  return file.toString('utf8');
}
async function f10RejectAt(operation, importer, token, information=[]) {
  const error=await rejected(operation);
  // FP-01.02 and Message location: source position denotes the real importer construct.
  const source=fs.readFileSync(path.join(project,importer),'utf8');
  const constructs=[...source.matchAll(/@import\b[^;]*;|(?:composes|background-image)\s*:[^;]*;/g)]
    .filter(m=>m[0].includes(token));
  assert.equal(constructs.length,1,'Unambiguous offending construct');
  const construct=constructs[0];
  const begin=Buffer.byteLength(source.slice(0,construct.index));
  const end=begin+Buffer.byteLength(construct[0]);
  const lines=source.split('\n');
  assert.ok(error.errors.some(d=> {
    if (!d.location || d.location.file!==importer) return false;
    const loc=d.location;
    if(!Number.isInteger(loc.line) || loc.line<1 || loc.line>lines.length ||
       !Number.isInteger(loc.column) || loc.column<0 || !Number.isInteger(loc.length) || loc.length<0 ||
       loc.lineText!==lines[loc.line-1] || loc.column>=Buffer.byteLength(loc.lineText)) return false;
    const offset=Buffer.byteLength(lines.slice(0,loc.line-1).map(line=>line+'\n').join(''))+loc.column;
    const message=[d.text,...d.notes.map(n=>n.text)].join('\n');
    return offset>=begin && offset<end && information.every(item=>message.includes(item));
  }), JSON.stringify(error.errors));
  return error;
}
'''


def f10_execute(files, body):
    """Consume actual output files and programmatic failures from a real build."""
    return f09_execute(files, F10_JS + body)


def f10_project(files, body):
    return f02_assert_completed(f10_execute(files, body))


def f10_style_leaves(css, conditions=()):
    """Read ordered style rules and the conditional blocks enclosing each one."""
    leaves = []
    for prelude, body in f05_rules(css):
        if prelude[:4] == ('@', 'media', 'all', 'and'):
            prelude = prelude[:2] + prelude[4:]
        if prelude[0] == '@':
            assert prelude[1] in ('media', 'supports', 'layer'), prelude
            if body is None and prelude[1] == 'layer':
                continue  # A layer-order statement holds no style rule.
            assert body is not None, prelude
            leaves.extend(f10_style_leaves(body, conditions + (prelude,)))
        else:
            assert body is not None, prelude
            leaves.append((prelude, dict(f05_declarations(body)), conditions))
    return leaves


def f10_ordered_styles(css):
    """Index simple rules by their supplied order declaration, retaining selectors."""
    result = {}
    for prelude, body in f05_rules(css):
        if prelude[:2] == ('@', 'keyframes'):
            continue
        assert body is not None, prelude
        declarations = dict(f05_declarations(body))
        order = int(declarations['order'][0])
        assert order not in result, 'Repeated style identity'
        result[order] = (prelude, declarations)
    return result
