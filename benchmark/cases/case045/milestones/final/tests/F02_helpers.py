# feature: F02
from _helpers import compose_services


F02_PREAMBLE = r'''
const { composeServices } = require('./composition-js/dist');
const { Supergraph, operationFromDocument } = require('./internals-js/dist');
const { QueryPlanner } = require('./query-planner-js/dist');
const { parse, visit, valueFromASTUntyped, GraphQLError } = require('graphql');
const vel = (imports, version = '2.12') => `extend schema @link(url: "https://specs.orivane.dev/velunex/v${version}", import: [${imports.map(x => '"@' + x + '"').join(',')}])\n`;
const service = (name, sdl) => ({name, url: 'http://' + name, typeDefs: parse(sdl)});
function good(services) {
  const r = composeServices(services);
  if (r.errors !== undefined) throw new Error(JSON.stringify(r.errors));
  if (!Array.isArray(r.hints)) throw new Error('Missing hints array');
  if (!r.schema || !r.supergraphSdl) throw new Error('Missing composition output');
  return r;
}
function plan(r, source) {
  const sg = Supergraph.build(r.supergraphSdl);
  return new QueryPlanner(sg).buildQueryPlan(operationFromDocument(sg.apiSchema(), parse(source)));
}
function failure(services) {
  const r = composeServices(services);
  // composeServices contract: failure carries GraphQLError[] and no success members.
  if (!Array.isArray(r.errors) || !r.errors.length || r.errors.some(e =>
    !(e instanceof GraphQLError) || typeof e.message !== 'string' || !e.message.trim() ||
    !e.extensions || typeof e.extensions.code !== 'string')) throw new Error('Invalid failure diagnostics');
  return {schema: r.schema !== undefined, sdl: r.supergraphSdl !== undefined, errors: r.errors.map(e => ({
    code: e.extensions.code, message: e.message
  }))};
}
function directives(sdl, type, field) {
  const definitions = parse(sdl).definitions.filter(d =>
    ['ObjectTypeDefinition','ObjectTypeExtension'].includes(d.kind) && d.name.value === type);
  if (!definitions.length) throw new Error('Missing type ' + type);
  const elements = field ? definitions.flatMap(d => (d.fields || []).filter(f => f.name.value === field)) : definitions;
  if (!elements.length) throw new Error('Missing field ' + field);
  return elements.flatMap(e => e.directives || []).map(d => ({name:d.name.value, args:Object.fromEntries(d.arguments.map(a => [a.name.value,valueFromASTUntyped(a.value)]))}));
}
'''


def f02_observe(body):
    return compose_services(["node"], F02_PREAMBLE + "\n(async () => {\n" + body + "\n})().catch(e => { console.error(e); process.exit(1); });")
