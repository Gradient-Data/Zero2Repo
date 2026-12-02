# feature: F05
from _helpers import start_gateway
from F04_helpers import F04_PREAMBLE


F05_PREAMBLE = F04_PREAMBLE + r'''
const { LocalGraphQLDataSource } = require('./gateway-js/dist');
const { Headers } = require('node-fetch');
const { createHash } = require('crypto');
// This is the caller's working cache policy, independent of product internals.
// The product supplies restrictions through the documented collaborator interface.
function f05CachePolicy(maxAge, scope) {
  return {
    maxAge, scope,
    restrict(hint) {
      if (hint.maxAge !== undefined) {
        if (!Number.isFinite(hint.maxAge) || hint.maxAge < 0) {
          throw new TypeError('Invalid cache lifetime restriction');
        }
        this.maxAge = Math.min(this.maxAge, hint.maxAge);
      }
      if (hint.scope !== undefined) {
        if (hint.scope !== 'PUBLIC' && hint.scope !== 'PRIVATE') {
          throw new TypeError('Invalid cache scope restriction');
        }
        if (hint.scope === 'PRIVATE') this.scope = 'PRIVATE';
      }
    }
  };
}
function f05Request(source, variables = {}, context = {}, extra = {}) {
  return {request:{query:source, variables, http:{headers:new Headers({'x-client-token':'client-secret'})}},
    document:parse(source), queryHash:createHash('sha256').update(source).digest('hex'),
    context, metrics:{}, logger:lifecycleLogger, ...extra};
}
async function f05Endpoint(schema) {
  const state = {requests:[], failures:[], cacheHeader:undefined, unavailable:false};
  const server = http.createServer(async (req,res) => {
    try {
      let text = '';
      for await (const chunk of req) text += chunk;
      let payload;
      if (req.method === 'GET') {
        const params = new URL(req.url,'http://localhost').searchParams;
        payload = {query:params.get('query'), operationName:params.get('operationName') || undefined,
          variables:params.has('variables') ? JSON.parse(params.get('variables')) : undefined};
      } else {payload = JSON.parse(text);}
      state.requests.push({document:parse(payload.query), variables:payload.variables, headers:req.headers});
      if (state.unavailable) {res.writeHead(503); res.end('Service unavailable'); return;}
      const result = await graphql({schema,source:payload.query,variableValues:payload.variables,
        operationName:payload.operationName});
      const headers = {'content-type':'application/json'};
      if (state.cacheHeader !== undefined) headers['cache-control'] = state.cacheHeader;
      res.writeHead(200,headers); res.end(JSON.stringify(result));
    } catch (error) {state.failures.push(error); res.writeHead(500); res.end(String(error));}
  });
  await new Promise((resolve,reject) => {server.once('error',reject); server.listen(0,'127.0.0.1',resolve);});
  state.url = 'http://127.0.0.1:' + server.address().port;
  state.close = async () => {
    await new Promise((resolve,reject) => server.close(e => e ? reject(e) : resolve()));
    if (state.failures.length) throw state.failures[0];
  };
  return state;
}
async function f05Graph(mode = 'local', quantityType = 'Int') {
  const control = {stockFailure:false, stockFailureIds:[], absentIds:[], multiplier:7, titlePrefix:'Title '};
  const definitions = [
    {name:'catalog', typeDefs:parse(vel(['key']) + `
      type Query { items(ids:[ID!]!): [Item]! stable: String! }
      type Item @key(fields:"id") { id:ID! title:String! }
    `), resolvers:{Query:{items:(_, {ids}) => ids.map(id => control.absentIds.includes(id)
      ? null : ({id,title:control.titlePrefix+id})), stable:() => 'ready'}}},
    {name:'stock', typeDefs:parse(vel(['key']) + `
      type Item @key(fields:"id") { id:ID! quantity:${quantityType} }
    `), resolvers:{Item:{__resolveReference:({id}) => ({id,quantity:Number(id)*control.multiplier}),
      quantity:item => {
        if (control.stockFailure || control.stockFailureIds.includes(item.id)) throw new GraphQLError('Stock lookup failed');
        return item.quantity;
      }}}}
  ];
  const records = [], endpoints = [], sources = {};
  for (const def of definitions) {
    const schema = buildSubgraphSchema({typeDefs:def.typeDefs,resolvers:def.resolvers});
    if (mode === 'remote') {
      const endpoint = await f05Endpoint(schema); endpoints.push(endpoint);
      def.url = endpoint.url;
      sources[def.name] = new RemoteGraphQLDataSource({url:endpoint.url});
    } else {
      def.url = 'http://' + def.name;
      sources[def.name] = new LocalGraphQLDataSource(schema);
    }
  }
  const gateway = new OrivaneGateway(gatewayOptions({supergraphSdl:good(definitions).supergraphSdl,
    buildService:({name}) => ({process:options => {
      records.push({name,kind:options.kind,document:parse(options.request.query),
        variables:options.request.variables,context:options.context,
        incomingHeader:options.incomingRequestContext?.request.http?.headers.get('x-client-token')});
      return sources[name].process(options);
    }})}));
  await gateway.load();
  return {gateway,records,endpoints,sources,control,close:async () => {
    try {await gateway.stop();} finally {await Promise.all(endpoints.map(e => e.close()));}
  }};
}
function f05Argument(record, fieldName, argumentName) {
  const values = [];
  visit(record.document, {Field(node) {
    if (node.name.value !== fieldName) return;
    const argument = node.arguments.find(a => a.name.value === argumentName);
    if (!argument) throw new Error('Missing GraphQL argument: ' + argumentName);
    values.push(valueFromASTUntyped(argument.value, record.variables));
  }});
  if (!values.length) throw new Error('Missing GraphQL field: ' + fieldName);
  return values;
}
function f05Summary(result) {
  for (const error of result.errors || []) {
    if (typeof error.message !== 'string' || !error.message.length)
      throw new TypeError('GraphQL error has no diagnostic message');
  }
  return {data:result.data, errors:(result.errors || []).map(e => ({path:e.path}))};
}
'''


def f05_observe(body):
    return start_gateway(
        ['node'], F05_PREAMBLE + '\n(async () => {\n' + body
        + '\n})().catch(e => {console.error(e); process.exit(1)});', timeout=40)
