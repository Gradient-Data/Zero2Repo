# feature: F04
from _helpers import start_gateway
from F02_helpers import F02_PREAMBLE


F04_PREAMBLE = F02_PREAMBLE + r'''
const { OrivaneGateway, IntrospectAndCompose, RemoteGraphQLDataSource } = require('./gateway-js/dist');
const { buildSubgraphSchema } = require('./subgraph-js/dist');
const { graphql, validate } = require('graphql');
const http = require('http');
const lifecycleLogs = [];
const lifecycleLogger = Object.fromEntries(['debug','info','warn','error'].map(level =>
  [level, (...args) => lifecycleLogs.push({level, args: args.map(String)})]));
const gatewayOptions = config => ({logger:lifecycleLogger, serviceHealthCheck:false, ...config});
const apiFields = schema => schema ? Object.fromEntries(Object.entries(
  schema.getQueryType().getFields()).map(([name, f]) => [name, String(f.type)])) : null;
async function outcome(action) {
  try { await action(); return {status:'fulfilled'}; }
  catch (error) {
    if (!(error instanceof Error)) throw error;
    return {status:'rejected'};
  }
}
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
async function waitFor(predicate) {
  const deadline = Date.now() + 60000;
  while (!predicate()) {
    if (Date.now() >= deadline) throw new Error('Timed out waiting for gateway observation');
    await pause(10);
  }
}
async function localEndpoint(name, text) {
  const state = {name, schema:buildSubgraphSchema(parse(text)), failHealth:false, rejectRequests:false,
    requests:[], failures:[]};
  const server = http.createServer(async (req, res) => {
    try {
      let body = '';
      for await (const chunk of req) body += chunk;
      let payload;
      if (req.method === 'GET') {
        const params = new URL(req.url, 'http://localhost').searchParams;
        payload = {query:params.get('query'), operationName:params.get('operationName') || undefined,
          variables:params.has('variables') ? JSON.parse(params.get('variables')) : undefined};
      } else {payload = JSON.parse(body);}
      const document = parse(payload.query);
      state.requests.push(document);
      if (state.rejectRequests) {
        res.writeHead(503, {'content-type':'text/plain'});
        res.end('Endpoint unavailable during health check');
        return;
      }
      const result = await graphql({schema:state.schema, source:payload.query,
        variableValues:payload.variables, operationName:payload.operationName});
      res.writeHead(200, {'content-type':'application/json'});
      res.end(JSON.stringify(result));
    } catch (error) {
      state.failures.push(error);
      res.writeHead(500, {'content-type':'text/plain'});
      res.end(String(error));
    }
  });
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  state.url = 'http://127.0.0.1:' + server.address().port;
  state.setSchema = text => {state.schema = buildSubgraphSchema(parse(text));};
  state.close = async () => {
    await new Promise((resolve, reject) => server.close(e => e ? reject(e) : resolve()));
    if (state.failures.length) throw state.failures[0];
  };
  return state;
}
function recordingDataSources(records, endpoints) {
  return ({name, url}) => {
    const source = new RemoteGraphQLDataSource({url});
    const endpoint = endpoints.find(e => e.name === name && e.url === url);
    if (!endpoint) throw new Error('Missing configured local endpoint: ' + name);
    return {process: options => {
      records.push({name, kind:options.kind, document:parse(options.request.query)});
      // Inject a real HTTP outage by public request kind, independent of the chosen probe query.
      endpoint.rejectRequests = options.kind === 'health check' && endpoint.failHealth;
      return source.process(options);
    }};
  };
}
'''


def f04_observe(body):
    # The guard covers dependency imports, the scenario and cleanup. Allow
    # shared-host startup headroom without asserting a loading-speed promise.
    # A hung child still raises TimeoutExpired; all result checks remain strict.
    return start_gateway(
        ['node'], F04_PREAMBLE + '\n(async () => {\n' + body
        + '\n})().catch(e => {console.error(e); process.exit(1)});', timeout=300)
