# feature: F09
"""Tree-shaking observations through public builds and independent syntax."""
from F05_helpers import plugin_probe


def shaking_probe(body):
    return plugin_probe(r'''
async function shake(source, treeshake, dependencies = {}) {
  const warnings = [];
  const built = await pluginBuild([virtual({entry: source, ...dependencies})],
    { ...(treeshake === undefined ? {} : {treeshake}), onwarn: w => warnings.push(w) });
  return {...built, warnings};
}
function literals(chunk) {
  return nodes(syntax(chunk.code), 'StringLiteral').map(n => n.value);
}
function runTrace(chunk, globals = {}) {
  const trace = [];
  const values = execute(chunk, {mark: value => {trace.push(value); return value;}, ...globals});
  return {trace, values};
}
''' + body)
