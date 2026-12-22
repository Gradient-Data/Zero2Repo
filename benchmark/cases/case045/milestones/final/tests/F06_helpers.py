# feature: F06
import re

from _helpers import start_gateway
from F05_helpers import F05_PREAMBLE


F06_PREAMBLE = F05_PREAMBLE + r'''
const { prettyFormatQueryPlan } = require('./query-planner-js/dist');
function f06Request(source, format = 'prettified', context = {}) {
  const request = f05Request(source, {}, context);
  request.request.http.headers.set('Orivane-Query-Plan-Experimental', 'true');
  request.request.http.headers.set('Orivane-Query-Plan-Experimental-Format', format);
  return request;
}
function f06ResponseView(response) {
  const plan = response.extensions.__queryPlanExperimental;
  const fetches = [];
  function read(node) {
    if (!node || typeof node !== 'object') return;
    if (node.kind === 'Fetch') {
      const document = parse(node.operation, {noLocation:true});
      fetches.push({service:node.serviceName, operationKind:node.operationKind, document});
    }
    for (const value of Object.values(node)) {
      if (Array.isArray(value)) value.forEach(read); else read(value);
    }
  }
  read(plan);
  return {...f05Summary(response), plan:{kind:plan.kind, fetches, tree:plan}};
}
async function f06Live(observed) {
  const first = 'type Query { value: Int! }';
  const second = 'type Query { value: Int! extra: String! }';
  const local = new LocalGraphQLDataSource(buildSubgraphSchema({
    typeDefs:parse(second), resolvers:{Query:{value:() => 37, extra:() => 'updated'}}
  }));
  const descriptions = [first,second].map(sdl => good([service('values',sdl)]).supergraphSdl);
  const events = {schemas:[], changes:[], plans:[]};
  let publish;
  const requests=[];
  const config = {__exposeQueryPlanExperimental:true, buildService:() => ({process:options=>{
    requests.push({document:parse(options.request.query,{noLocation:true}),variables:options.request.variables});
    return local.process(options);
  }}),
    supergraphSdl:async ({update}) => {publish=update;return {supergraphSdl:descriptions[0]};}};
  if (observed) config.experimental_didResolveQueryPlan = event => {
    events.plans.push({plan:event.queryPlan,
      operation:event.operationContext.operation.name.value,
      source:event.requestContext.request.query,
      context:event.requestContext.context,
      schema:apiFields(event.operationContext.schema),
      services:Object.keys(event.serviceMap)});
  };
  const gateway = new OrivaneGateway(gatewayOptions(config));
  if (observed) {
    gateway.onSchemaLoadOrUpdate(({apiSchema,coreSupergraphSdl}) => events.schemas.push({
      fields:apiFields(apiSchema),
      description:apiFields(Supergraph.build(coreSupergraphSdl).apiSchema().toGraphQLJSSchema())}));
    gateway.onSchemaChange(schema => events.changes.push(apiFields(schema)));
  }
  await gateway.load();
  return {gateway,events,requests,update:() => publish(descriptions[1]),close:() => gateway.stop()};
}
'''


def f06_observe(body):
    return start_gateway(
        ['node'], F06_PREAMBLE + '\n(async () => {\n' + body
        + '\n})().catch(e => {console.error(e); process.exit(1)});', timeout=40)


def f06_marker_count(text, marker):
    """Read complete formatter labels without depending on whitespace or layout."""
    return len(re.findall(r'(?<![\w])' + re.escape(marker) + r'(?![\w])', text))


FETCH_HEADER = re.compile(r'\bFetch\s*\(\s*service\s*:\s*"([^"\n]*)"\s*(?:,\s*id\s*:\s*([^\s,)]+)\s*)?\)')


def f06_fetch_headers(text):
    """Parse documented service/id carriers and associate each with its own body."""
    markers = list(FETCH_HEADER.finditer(text))
    ends = [marker.start() for marker in markers[1:]] + [len(text)]
    return [(marker.group(1), marker.group(2), text[marker.start():end])
            for marker, end in zip(markers, ends)]


def f06_fetch_displays(text):
    return [display for _, _, display in f06_fetch_headers(text)]


def f06_defer_sections(text):
    """Read the labeled sections of the single defer used by these probes."""
    return f06_sections(text, ['Primary', 'Deferred'])


def f06_sections(text, labels):
    """Read complete section labels without relying on braces or indentation."""
    markers = list(re.finditer(r'(?<![\w])(' + '|'.join(map(re.escape, labels)) + r')(?![\w])', text))
    ends = [marker.start() for marker in markers[1:]] + [len(text)]
    return [(marker.group(1), text[marker.end():end])
            for marker, end in zip(markers, ends)]


def f06_flatten_paths(text):
    """Read the quoted path from the documented Flatten header."""
    return re.findall(r'\bFlatten\s*\(\s*path\s*:\s*"([^"]*)"\s*\)', text)


def f06_fetch_ids(text):
    """Read fetch identifiers from their header attribute, not selections."""
    return [identifier for _, identifier, _ in f06_fetch_headers(text) if identifier is not None]


def f06_deferred_headers(text):
    """Read dependency tokens and query paths from deferred-section headers."""
    return [(set(part.strip() for part in ids.split(',') if part.strip()), path)
            for ids, path in re.findall(
                r'\bDeferred\s*\(\s*depends\s*:\s*\[([^\]]*)\]\s*,\s*path\s*:\s*"([^"]*)"', text)]
