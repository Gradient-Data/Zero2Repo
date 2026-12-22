# feature: F05
from collections import Counter
from F05_helpers import f05_observe
from _helpers import plan_nodes


def test_execution_merges_subgraphs_filters_support_fields_and_orders_response():
    result = f05_observe(r'''
const observations = [];
for (const mode of ['local','remote']) {
  const graph = await f05Graph(mode);
  try {
    // The requested order differs from alphabetical order and from the order
    // in which the owning subgraphs contribute the fields. The field owned by
    // the second subgraph is reached through a named fragment and a condition.
    const source = 'query($ids:[ID!]!,$show:Boolean!) { stable list:items(ids:$ids) { ...Stock title } }'
      + ' fragment Stock on Item { units:quantity @include(if:$show) }';
    const batches = [
      {ids:['3','1'],show:true,multiplier:7,titlePrefix:'Title '},
      // Same document and variables must see new data, even on a cached plan.
      {ids:['3','1'],show:true,multiplier:11,titlePrefix:'Revised '},
      {ids:['8','0','2','8'],show:true,multiplier:11,titlePrefix:'Revised '},
      {ids:['1'],show:false,multiplier:11,titlePrefix:'Revised '},
      {ids:[],show:true,multiplier:11,titlePrefix:'Revised '}
    ];
    for (const batch of batches) {
      const {ids,show,multiplier,titlePrefix} = batch;
      Object.assign(graph.control,{multiplier,titlePrefix,absentIds:['0']});
      graph.records.length = 0;
      const response = await graph.gateway.executor(f05Request(source, {ids,show}));
      observations.push({...batch, response:f05Summary(response), rootOrder:Object.keys(response.data),
        itemOrder:response.data.list.map(item => item && Object.keys(item)), records:graph.records.slice(),
        representations:graph.records.filter(r => r.name === 'stock')
          .flatMap(r => f05Argument(r,'_entities','representations').flat())});
    }
  } finally {await graph.close();}
}
emitObservation(JSON.stringify(observations));
''')
    assert len(result) == 10
    for observation in result:
        items = []
        for id in observation['ids']:
            if id == '0':
                items.append(None)
                continue
            item = {}
            if observation['show']:
                item['units'] = int(id) * observation['multiplier']
            item['title'] = observation['titlePrefix'] + id
            items.append(item)
        assert observation['response'] == {'data': {'stable': 'ready', 'list': items}, 'errors': []}
        assert observation['rootOrder'] == ['stable', 'list']
        assert observation['itemOrder'] == [None if item is None else list(item) for item in items]
        if not observation['show'] or not observation['ids']:
            continue
        records = observation['records']
        assert {r['name'] for r in records} == {'catalog', 'stock'}
        representations = observation['representations']
        assert {(r['__typename'], r['id']) for r in representations} == {
            ('Item', id) for id in observation['ids'] if id != '0'}


def test_execution_matches_graphql_variables_lists_and_null_propagation():
    result = f05_observe(r'''
const typeDefs = parse(`type Query { nullable:[Part] strict:[Part!] rootFailure:Part! echo(values:[Int!]!):[Int!]! stable:String! choices:[Choice!]! }
  type Part { required:String! optional:String } union Choice = Part | Other type Other { note:String! }`);
const root = {nullable:[{required:'yes',optional:null},{required:null}],
  strict:[{required:'yes'},{required:null}], rootFailure:{required:null},
  echo:({values}) => values, stable:'survives',
  choices:[{__typename:'Part',required:'first',optional:'detail'},{__typename:'Other',note:'second'}]};
const schema = buildSubgraphSchema({typeDefs,resolvers:{Query:Object.fromEntries(
  Object.entries(root).map(([name,value]) => [name,(_,args) => typeof value === 'function' ? value(args) : value]))}});
const local = new LocalGraphQLDataSource(schema);
const gateway = new OrivaneGateway(gatewayOptions({localServiceList:[{name:'values',typeDefs}],buildService:() => local}));
const observations = [];
try {
  await gateway.load();
  for (const [source,variables] of [
    ['query($v:[Int!]!,$show:Boolean!){ echo(values:$v) nullable { optional required } stable @include(if:$show) }',{v:9,show:true}],
    ['query($v:[Int!]! = [4,6],$show:Boolean! = false){ echo(values:$v) strict { required } stable @include(if:$show) }',{}],
    ['{ stable rootFailure { required } }',{}],
    ['{ choices { __typename ... on Part { required optional } ... on Other { note } } }',{}]
  ]) {
    const actual = await gateway.executor(f05Request(source,variables));
    observations.push(f05Summary(actual));
  }
  const graph = await f05Graph('local','Int!');
  let cross;
  try {
    graph.control.stockFailure = true;
    cross = f05Summary(await graph.gateway.executor(f05Request(
      '{ stable items(ids:["1","2"]) { title quantity } }')));
  } finally {await graph.close();}
  emitObservation(JSON.stringify({observations,cross}));
} finally {await gateway.stop();}
''')
    assert result['cross']['data'] == {'stable': 'ready', 'items': [None, None]}
    assert Counter(tuple(e['path']) for e in result['cross']['errors']) == Counter([
        ('items', 0, 'quantity'), ('items', 1, 'quantity')])
    result = result['observations']
    # FP-05.02: independent GraphQL outcomes; API-schema resolver choices are
    # not an oracle for executing artificial function-valued root objects.
    expected_data = [
        {'echo':[9], 'nullable':[{'optional':None,'required':'yes'},None], 'stable':'survives'},
        {'echo':[4,6], 'strict':None},
        None,
        {'choices':[{'__typename':'Part','required':'first','optional':'detail'},
                    {'__typename':'Other','note':'second'}]},
    ]
    expected_paths = [[('nullable',1,'required')], [('strict',1,'required')],
                      [('rootFailure','required')], []]
    assert len(result) == 4
    for observation, data, paths in zip(result, expected_data, expected_paths):
        assert observation['data'] == data
        assert Counter(tuple(e['path']) for e in observation['errors']) == Counter(paths)


def test_introspection_and_typenames_use_gateway_api_schema():
    result = f05_observe(r'''
const graph = await f05Graph();
try {
  const response = await graph.gateway.executor(f05Request(`{
    __typename __schema { queryType { name } }
    __type(name:"Item") { name fields { name } }
    items(ids:["2"]) { __typename title quantity }
  }`));
  emitObservation(JSON.stringify(f05Summary(response)));
} finally {await graph.close();}
''')
    assert result['errors'] == []
    data = result['data']
    assert data['__typename'] == 'Query'
    assert data['__schema']['queryType']['name'] == 'Query'
    assert data['__type']['name'] == 'Item'
    assert {f['name'] for f in data['__type']['fields']} == {'id', 'title', 'quantity'}
    assert data['items'] == [{'__typename': 'Item', 'title': 'Title 2', 'quantity': 14}]


def test_downstream_failures_keep_independent_data_and_response_paths():
    result = f05_observe(r'''
const observations = {};
const graph = await f05Graph('remote');
graph.control.absentIds = ['0'];
try {
  for (const failure of ['none','field','transport','recovered']) {
    graph.control.stockFailureIds = failure === 'field' ? ['5'] : [];
    graph.endpoints[1].unavailable = failure === 'transport';
    const source = 'query($ids:[ID!]!) { stable chosen:items(ids:$ids) { title amount:quantity } }';
    const response = await graph.gateway.executor(f05Request(source,{ids:['2','0','5']}));
    observations[failure === 'none' ? 'baseline' : failure] = f05Summary(response);
  }
} finally {await graph.close();}
emitObservation(JSON.stringify(observations));
''')
    assert result['baseline'] == {'data': {'stable': 'ready', 'chosen': [
        {'title': 'Title 2', 'amount': 14}, None, {'title': 'Title 5', 'amount': 35}]}, 'errors': []}
    assert result['field']['data'] == {'stable': 'ready', 'chosen': [
        {'title': 'Title 2', 'amount': 14}, None, {'title': 'Title 5', 'amount': None}]}
    assert result['field']['errors']
    assert Counter(tuple(e['path']) for e in result['field']['errors']) == Counter([
        ('chosen', 2, 'amount')])
    assert result['transport']['data'] == {'stable': 'ready', 'chosen': [
        {'title': 'Title 2', 'amount': None}, None, {'title': 'Title 5', 'amount': None}]}
    assert result['transport']['errors']
    assert result['recovered'] == result['baseline']


def test_invalid_requests_are_refused_before_downstream_execution():
    result = f05_observe(r'''
const graph = await f05Graph();
try {
  const valid = await graph.gateway.executor(f05Request('{ stable }'));
  const invalid = [];
  const missing = f05Request('{ stable }'); delete missing.document;
  for (const request of [missing,
    f05Request('query($ids:[ID!]!){ items(ids:$ids){title} }',{ids:[null]}),
    f05Request('{ absentFromSchema }')]) {
    graph.records.length = 0;
    try {
      const response = await graph.gateway.executor(request);
      invalid.push({carrier:'returned',errors:(response.errors || []).map(e =>
        e instanceof Error && typeof e.message === 'string' && e.message.length > 0),
        data:response.data, calls:graph.records.length});
    } catch (error) {
      if (!(error instanceof Error)) throw error;
      invalid.push({carrier:'thrown',calls:graph.records.length});
    }
  }
  emitObservation(JSON.stringify({valid:f05Summary(valid),invalid}));
} finally {await graph.close();}
''')
    assert result['valid'] == {'data': {'stable': 'ready'}, 'errors': []}
    assert len(result['invalid']) == 3
    for refusal in result['invalid']:
        assert refusal['calls'] == 0
        if refusal['carrier'] == 'returned':
            assert refusal['errors'] and all(refusal['errors'])
            assert refusal.get('data') is None
        else:
            assert refusal['carrier'] == 'thrown'


def test_remote_processing_receives_suboperations_variables_context_and_headers():
    result = f05_observe(r'''
const graph = await f05Graph('remote');
try {
  const seen = [];
  for (const [name,source] of Object.entries(graph.sources)) source.willSendRequest = async options => {
    // A microtask, not a wall-clock race: the hook must finish before the
    // request header collection is serialized for the outgoing HTTP request.
    await Promise.resolve();
    seen.push({name,context:options.context,
      incoming:options.incomingRequestContext.request.http.headers.get('x-client-token')});
    options.request.http.headers.set('x-forwarded-token',options.incomingRequestContext.request.http.headers.get('x-client-token'));
  };
  const observations=[];
  for (const [id,principal,token] of [['4','reader','client-secret'],['9','editor','second-token']]) {
   seen.length=0; graph.records.length=0;
   graph.endpoints.forEach(e => {e.requests.length=0;});
   const request=f05Request('query($ids:[ID!]!){ items(ids:$ids){ title quantity } }',{ids:[id]},{principal});
   request.request.http.headers.set('x-client-token',token);
   const response = await graph.gateway.executor(request);
   observations.push({id,principal,token,response:f05Summary(response),seen:seen.slice(),
    endpoints:graph.endpoints.map(e => e.requests.slice()),
    catalogIds:graph.endpoints[0].requests.flatMap(r => f05Argument(r,'items','ids')),
    stockRepresentations:graph.endpoints[1].requests.flatMap(r => f05Argument(r,'_entities','representations').flat())});
  }
  emitObservation(JSON.stringify(observations));
} finally {await graph.close();}
''')
    assert len(result) == 2
    for observation in result:
        id, token = observation['id'], observation['token']
        assert observation['response'] == {'data': {'items': [
            {'title': 'Title ' + id, 'quantity': int(id) * 7}]}, 'errors': []}
        assert {s['name'] for s in observation['seen']} == {'catalog', 'stock'}
        for seen in observation['seen']:
            assert seen['context'] == {'principal': observation['principal']}
            assert seen['incoming'] == token
        for requests in observation['endpoints']:
            assert requests
            assert all(r['headers'].get('x-forwarded-token') == token for r in requests)
        catalog, stock = observation['endpoints']
        assert observation['catalogIds'] == [[id]]
        assert {(r['__typename'], r['id']) for r in observation['stockRepresentations']} == {('Item', id)}
        for requests, required in [(catalog, {'items', 'title'}), (stock, {'_entities', 'quantity'})]:
            names = {f['name']['value'] for r in requests for f in plan_nodes(r['document'], 'Field')}
            assert required <= names


def test_local_remote_equivalence_and_enabled_cache_constraints():
    result = f05_observe(r'''
const observations = [];
for (const mode of ['local','remote']) {
  const settings = mode === 'local' ? [[undefined,undefined,true,300,'PUBLIC']] : [
    ['public, max-age=120','private, max-age=25',true,300,'PUBLIC'],
    ['public, max-age=12','public, max-age=80',true,300,'PUBLIC'],
    ['public, max-age=120',undefined,true,300,'PUBLIC'],
    ['public, max-age=120','private, max-age=25',false,300,'PUBLIC'],
    // The initial policy can already be stricter than every downstream response.
    ['public, max-age=120','public, max-age=80',true,10,'PRIVATE']];
  for (const [first,second,enabled,initialMaxAge,initialScope] of settings) {
    const graph = await f05Graph(mode);
    try {
      if (mode === 'remote') {
        graph.endpoints[0].cacheHeader = first; graph.endpoints[1].cacheHeader = second;
        Object.values(graph.sources).forEach(s => {s.honorSubgraphCacheControlHeader = enabled;});
      }
      const policy = f05CachePolicy(initialMaxAge,initialScope);
      const response = await graph.gateway.executor(f05Request(
        '{ items(ids:["6"]){ quantity title } }',{}, {},{overallCachePolicy:policy}));
      observations.push({mode,response:f05Summary(response),policy:{maxAge:policy.maxAge,scope:policy.scope}});
    } finally {await graph.close();}
  }
}
const contextualTypeDefs=parse('type Query { greeting(suffix:String!):String! }');
const contextualSource=new LocalGraphQLDataSource(buildSubgraphSchema({typeDefs:contextualTypeDefs,
 resolvers:{Query:{greeting:(_, {suffix}, context) => context.identity+suffix}}}));
const contextualGateway=new OrivaneGateway(gatewayOptions({
 localServiceList:[{name:'contextual',typeDefs:contextualTypeDefs}],buildService:()=>contextualSource}));
const localContexts=[];
try {
 await contextualGateway.load();
 for (const identity of ['first-reader','second-reader']) {
  localContexts.push(f05Summary(await contextualGateway.executor(f05Request(
    'query($suffix:String!){ greeting(suffix:$suffix) }',{suffix:'!'},{identity}))));
 }
} finally {await contextualGateway.stop();}
emitObservation(JSON.stringify({observations,localContexts}));
''')
    assert result['localContexts'] == [
        {'data': {'greeting': 'first-reader!'}, 'errors': []},
        {'data': {'greeting': 'second-reader!'}, 'errors': []},
    ]
    result = result['observations']
    assert len(result) == 6
    for observation in result:
        assert observation['response'] == {'data': {'items': [{'quantity': 42, 'title': 'Title 6'}]}, 'errors': []}
    assert [o['policy'] for o in result] == [
        {'maxAge': 300, 'scope': 'PUBLIC'}, {'maxAge': 25, 'scope': 'PRIVATE'},
        {'maxAge': 12, 'scope': 'PUBLIC'}, {'maxAge': 0, 'scope': 'PUBLIC'},
        {'maxAge': 300, 'scope': 'PUBLIC'}, {'maxAge': 10, 'scope': 'PRIVATE'}]
