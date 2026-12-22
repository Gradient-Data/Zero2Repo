# feature: F04
import json
from F04_helpers import f04_observe


def test_static_supergraph_loads_api_schema():
    sdl = f04_observe(r'''
const sdl = good([
  service('catalog','type Query { book: Book } type Book { title: String! }'),
  // Elements removed from the API must not reach the active gateway schema.
  service('weather',vel(['inaccessible']) +
    'type Query { temperature: Int secret: Vault @inaccessible } type Vault @inaccessible { code: Int }')
]).supergraphSdl;
emitObservation(JSON.stringify(sdl));
''')
    # FP-04.01: load the supplied artifact in a fresh consumer process.
    result = f04_observe('const sdl = ' + json.dumps(sdl) + ';\n' + r'''
const gateway = new OrivaneGateway(gatewayOptions({supergraphSdl:sdl}));
try {
  const loaded = await gateway.load();
  emitObservation(JSON.stringify({returned:apiFields(loaded.schema), active:apiFields(gateway.schema),
    title:String(gateway.schema.getType('Book').getFields().title.type),
    hidden:[loaded.schema, gateway.schema].map(s => !!s.getType('Vault')),
    valid:validate(loaded.schema, parse('{ book { title } temperature }')).length,
    executor:typeof loaded.executor}));
} finally {await gateway.stop();}
''')
    assert result == {
        'returned': {'book': 'Book', 'temperature': 'Int'},
        'active': {'book': 'Book', 'temperature': 'Int'},
        'title': 'String!', 'hidden': [False, False], 'valid': 0, 'executor': 'function',
    }


def test_local_subgraphs_are_composed_during_load():
    result = f04_observe(r'''
const gateway = new OrivaneGateway(gatewayOptions({localServiceList:[
  service('catalog',vel(['key']) + 'type Query { item: Item } type Item @key(fields:"id") { id: ID! title: String }'),
  service('stock',vel(['key']) + 'type Item @key(fields:"id") { id: ID! available: Boolean! }')
]}));
try {
  const loaded = await gateway.load();
  emitObservation(JSON.stringify({returned:apiFields(loaded.schema), active:apiFields(gateway.schema),
    fields:Object.fromEntries(Object.entries(loaded.schema.getType('Item').getFields()).map(([n,f]) => [n,String(f.type)])),
    valid:validate(loaded.schema, parse('{ item { id title available } }')).length}));
} finally {await gateway.stop();}
''')
    assert result == {
        'returned': {'item': 'Item'}, 'active': {'item': 'Item'},
        'fields': {'id': 'ID!', 'title': 'String', 'available': 'Boolean!'}, 'valid': 0,
    }


def test_introspection_loads_real_endpoints_without_health_checks():
    result = f04_observe(r'''
const endpoints = [await localEndpoint('books','type Query { books: [String!]! }'),
                   await localEndpoint('counts','type Query { count: Int! }')];
const records = [];
const gateway = new OrivaneGateway(gatewayOptions({
  serviceList:endpoints.map(({name,url}) => ({name,url})), serviceHealthCheck:false,
  buildService:recordingDataSources(records, endpoints)
}));
try {
  const loaded = await gateway.load();
  emitObservation(JSON.stringify({returned:apiFields(loaded.schema), active:apiFields(gateway.schema),
    loading:records.filter(r => r.kind === 'loading schema').map(r => r.name),
    health:records.filter(r => r.kind === 'health check').map(r => r.name),
     descriptions:records.filter(r => r.kind === 'loading schema').map(r => {
       const fields=[]; visit(r.document,{Field(node){fields.push(node.name.value)}});
       return {name:r.name,fields};
     })}));
} finally {await gateway.stop(); await Promise.all(endpoints.map(e => e.close()));}
''')
    assert result['returned'] == result['active'] == {'books': '[String!]!', 'count': 'Int!'}
    assert set(result['loading']) == {'books', 'counts'}
    assert result['health'] == []
    assert {r['name'] for r in result['descriptions']} == {'books', 'counts'}
    assert all('_service' in r['fields'] for r in result['descriptions'])


def test_caller_managed_source_drives_load_and_update():
    result = f04_observe(r'''
const first = good([service('values','type Query { previous: Int }'),
  service('alpha','type Query { reading: Int }')]).supergraphSdl;
const next = good([service('values','type Query { current: String! }'),
  service('beta','type Query { reading: Int }')]).supergraphSdl;
const moved = good([service('values','type Query { current: String! }'),
  {...service('beta','type Query { reading: Int }'),url:'http://moved-beta'}]).supergraphSdl;
// The same operation is owned by a different subgraph after the update, so a
// plan kept from before the update would read the wrong source.
const { LocalGraphQLDataSource } = require('./gateway-js/dist');
const readings = {alpha:1, beta:2}, calls = [];
let publish;
const gateway = new OrivaneGateway(gatewayOptions({supergraphSdl:async ({update}) => {
  publish = update;
  return {supergraphSdl:first};
}, buildService:({name,url}) => {
  const local = new LocalGraphQLDataSource(buildSubgraphSchema({typeDefs:parse('type Query { reading: Int }'),
    resolvers:{Query:{reading:() => url === 'http://moved-beta' ? 3 : readings[name]}}}));
  return {process:options => {calls.push(name); return local.process(options);}};
}}));
const read = async () => {
  const source = '{ reading }';
  const response = await gateway.executor({document:parse(source), source, request:{query:source, variables:{}},
    queryHash:'reading-operation', context:{}, logger:lifecycleLogger});
  return {data:response.data, errors:response.errors || [], calls:calls.splice(0)};
};
try {
  const loaded = await gateway.load();
  const before = apiFields(loaded.schema);
  const beforeRead = await read();
  await publish(next);
  const after=apiFields(gateway.schema), afterRead=await read();
  // Endpoint changes must apply even when service name and API stay the same.
  await publish(moved);
  const movedRead=await read();
  await publish(first);
  const returnedRead=await read();
  await publish(moved);
  emitObservation(JSON.stringify({before, beforeRead, after, afterRead, movedRead, returnedRead, againRead:await read(),
    valid:validate(gateway.schema,parse('{ current }')).length}));
} finally {await gateway.stop();}
''')
    assert result == {
        'before': {'previous': 'Int', 'reading': 'Int'},
        'beforeRead': {'data': {'reading': 1}, 'errors': [], 'calls': ['alpha']},
        'after': {'current': 'String!', 'reading': 'Int'},
        'afterRead': {'data': {'reading': 2}, 'errors': [], 'calls': ['beta']},
        'movedRead': {'data': {'reading': 3}, 'errors': [], 'calls': ['beta']},
        'returnedRead': {'data': {'reading': 1}, 'errors': [], 'calls': ['alpha']},
        'againRead': {'data': {'reading': 3}, 'errors': [], 'calls': ['beta']},
        'valid': 0,
    }


def test_invalid_initial_schemas_are_refused_without_activation():
    result = f04_observe(r'''
const idle = new OrivaneGateway(gatewayOptions({localServiceList:[service('idle','type Query { value:Int }')]}));
const idleStop = await outcome(() => idle.stop());
const idleSchema = apiFields(idle.schema);
const invalidConfigs = [
  {supergraphSdl:'type Query { broken: }'},
  {supergraphSdl:'type Query { ordinary: Int }'},
  {localServiceList:[service('bad',vel(['key']) +
    'type Query { item: Item } type Item @key(fields:"missing") { id: ID! }')]}
];
const observations = [];
for (const config of invalidConfigs) {
  const gateway = new OrivaneGateway(gatewayOptions(config));
  try {observations.push({load:await outcome(() => gateway.load()), active:apiFields(gateway.schema)});}
  finally {await gateway.stop();}
}
emitObservation(JSON.stringify({idleStop,idleSchema,observations}));
''')
    assert result['idleStop'] == {'status':'fulfilled'}
    assert result['idleSchema'] is None
    result = result['observations']
    assert len(result) == 3
    for observation in result:
        assert observation['load']['status'] == 'rejected'
        assert observation['active'] is None


def test_repeated_loading_and_updates_after_stop_are_refused():
    result = f04_observe(r'''
const initial = good([service('values','type Query { count: Int }')]).supergraphSdl;
const next = good([service('values','type Query { label: String }')]).supergraphSdl;
let publish;
let stopped = false;
const gateway = new OrivaneGateway(gatewayOptions({supergraphSdl:async ({update}) => {
  publish = update; return {supergraphSdl:initial};
}}));
try {
  await gateway.load();
  const before = apiFields(gateway.schema);
  const repeat = await outcome(() => gateway.load());
  const afterRepeat = apiFields(gateway.schema);
  await gateway.stop();
  stopped = true;
  const stoppedSchema = apiFields(gateway.schema);
  const stoppedUpdate = await outcome(() => publish(next));
  emitObservation(JSON.stringify({before, repeat, afterRepeat, stoppedSchema, stoppedUpdate, afterStop:apiFields(gateway.schema)}));
} finally {if (!stopped) await gateway.stop();}
''')
    assert result['before'] == result['afterRepeat'] == {'count': 'Int'}
    assert result['afterStop'] == result['stoppedSchema']
    assert result['repeat'] == {'status': 'rejected'}
    assert result['stoppedUpdate'] == {'status': 'rejected'}


def test_updates_replace_schema_notify_observers_and_preserve_on_failure():
    result = f04_observe(r'''
const initial = good([service('values','type Query { original: Int }')]).supergraphSdl;
const next = good([service('values','type Query { replacement: String! }')]).supergraphSdl;
const final = good([service('values','type Query { recovered: Boolean }')]).supergraphSdl;
let publish;
const events = [], changes = [];
const gateway = new OrivaneGateway(gatewayOptions({supergraphSdl:async ({update}) => {
  publish = update; return {supergraphSdl:initial};
}}));
gateway.onSchemaLoadOrUpdate(({apiSchema,coreSupergraphSdl}) => {
  events.push({fields:apiFields(apiSchema), description:apiFields(Supergraph.build(coreSupergraphSdl).apiSchema().toGraphQLJSSchema()),
    active:apiFields(gateway.schema)});
});
gateway.onSchemaChange(schema => changes.push({fields:apiFields(schema),active:apiFields(gateway.schema)}));
try {
  await gateway.load();
  const before = apiFields(gateway.schema);
  const loadedEvents = events.slice();
  events.length = 0; changes.length = 0;
  await publish(next);
  const replaced = apiFields(gateway.schema);
  const updateEvents = events.slice(), updateChanges = changes.slice();
  events.length = 0; changes.length = 0;
  const failures = [];
  for (const candidate of ['type Query { broken: }','type Query { ordinary: Int }']) {
    failures.push({failure:await outcome(() => publish(candidate)), retained:apiFields(gateway.schema)});
  }
  const failureEvents = events.slice(), failureChanges = changes.slice();
  events.length = 0; changes.length = 0;
  await publish(final);
  emitObservation(JSON.stringify({before, replaced, failures,
    loadObserved:loadedEvents.some(e => e.description.original === 'Int' && e.fields.original === 'Int'),
    updateEvents, updateChanges, failureEvents, failureChanges, finalEvents:events, finalChanges:changes,
    recovered:apiFields(gateway.schema),
    newQueryErrors:validate(gateway.schema,parse('{ recovered }')).length,
    oldQueryErrors:validate(gateway.schema,parse('{ original }')).length}));
} finally {await gateway.stop();}
''')
    assert result['before'] == {'original': 'Int'}
    assert result['replaced'] == {'replacement': 'String!'}
    assert len(result['failures']) == 2
    for observation in result['failures']:
        assert observation['failure']['status'] == 'rejected'
        assert observation['retained'] == {'replacement': 'String!'}
    assert result['loadObserved']
    replacement, recovered = {'replacement': 'String!'}, {'recovered': 'Boolean'}
    # Every successful update notifies both observers with the schema it activated,
    # including an update after refused ones; a refused candidate is never announced.
    for events, changes, expected in [(result['updateEvents'], result['updateChanges'], replacement),
                                      (result['finalEvents'], result['finalChanges'], recovered)]:
        assert events and changes
        assert all(e['fields'] == e['description'] == expected for e in events)
        assert all(e['fields'] == expected for e in changes)
    assert all(e['fields'] == e['description'] == replacement for e in result['failureEvents'])
    assert all(e['fields'] == replacement for e in result['failureChanges'])
    assert result['recovered'] == recovered
    assert result['newQueryErrors'] == 0
    assert result['oldQueryErrors'] > 0


def test_enabled_health_checks_cover_all_subgraphs_and_gate_activation():
    result = f04_observe(r'''
const bad = await localEndpoint('unavailable','type Query { base: Int }');
const healthy = await localEndpoint('healthy','type Query { healthy: Boolean }');
const endpoints = [bad,healthy], records = [];
const config = {serviceList:endpoints.map(({name,url}) => ({name,url})),
  serviceHealthCheck:true, buildService:recordingDataSources(records, endpoints)};
let gateway;
try {
  const initialResults = [];
  // Each service fails in turn so early exit cannot hide behind an incidental check order.
  for (const failing of endpoints) {
    endpoints.forEach(e => {e.failHealth = e === failing;});
    records.length = 0;
    const trial = new OrivaneGateway(gatewayOptions(config));
    try {
      initialResults.push({failing:failing.name, failure:await outcome(() => trial.load()), active:apiFields(trial.schema),
        checks:records.filter(r => r.kind === 'health check').map(r => r.name)});
    } finally {await trial.stop();}
  }
  endpoints.forEach(e => {e.failHealth = false;});
  records.length = 0;
  gateway = new OrivaneGateway(gatewayOptions({...config,pollIntervalInMs:60}));
  await gateway.load();
  const before = apiFields(gateway.schema);
  const baselineChecks = records.filter(r => r.kind === 'health check').map(r => r.name);
  records.length = 0;
  const logStart = lifecycleLogs.length;
  bad.setSchema('type Query { candidate: String }');
  healthy.failHealth = true;
  await waitFor(() => lifecycleLogs.slice(logStart).some(r => r.level === 'error') ||
    gateway.schema.getQueryType().getFields().candidate);
  const retained = apiFields(gateway.schema);
  const failedChecks = records.filter(r => r.kind === 'health check').map(r => r.name);
  const reported = lifecycleLogs.slice(logStart).filter(r => r.level === 'error').some(r => r.args.some(a => a.length > 0));
  // A different valid definition makes the next poll a new update even if the manager cached the failed candidate.
  healthy.failHealth = false;
  records.length = 0;
  bad.setSchema('type Query { recovery: Boolean! }');
  await waitFor(() => gateway.schema.getQueryType().getFields().recovery);
  emitObservation(JSON.stringify({initialResults,before,baselineChecks,
    retained,failedChecks,reported,recoveryChecks:records.filter(r=>r.kind === 'health check').map(r=>r.name),
    recovered:apiFields(gateway.schema)}));
} finally {
  if (gateway) await gateway.stop();
  await Promise.all(endpoints.map(e => e.close()));
}
''')
    assert len(result['initialResults']) == 2
    for observation in result['initialResults']:
        assert observation['failure']['status'] == 'rejected'
        assert observation['active'] is None
        assert observation['failing'] in observation['checks']
    assert set(result['baselineChecks']) == {'unavailable', 'healthy'}
    assert 'healthy' in result['failedChecks']
    assert set(result['recoveryChecks']) == {'unavailable','healthy'}
    assert result['before'] == result['retained'] == {'base': 'Int', 'healthy': 'Boolean'}
    assert result['reported']
    assert result['recovered'] == {'recovery': 'Boolean!', 'healthy': 'Boolean'}


def test_stop_ends_live_managed_polling_and_rejects_future_updates():
    result = f04_observe(r'''
const endpoint = await localEndpoint('source','type Query { initial: Int }');
const records = [], endpoints = [endpoint];
let stopped = false;
const manager = new IntrospectAndCompose({subgraphs:[{name:endpoint.name,url:endpoint.url}],
  pollIntervalInMs:50, logger:lifecycleLogger});
let publish;
const gateway = new OrivaneGateway(gatewayOptions({
  buildService:recordingDataSources(records, endpoints),
  supergraphSdl:async options => {
    publish = options.update;
    return manager.initialize(options);
  }
}));
try {
  await gateway.load();
  const before = apiFields(gateway.schema);
  endpoint.setSchema('type Query { polled: String! }');
  await waitFor(() => gateway.schema.getQueryType().getFields().polled);
  const live = apiFields(gateway.schema);
  const stop = await outcome(() => gateway.stop());
  stopped = stop.status === 'fulfilled';
  const stoppedSchema = apiFields(gateway.schema);
  const atStop = records.length;
  endpoint.setSchema('type Query { tooLate: Boolean }');
  // Three polling intervals give a live timer repeated opportunities to expose a missing cleanup.
  await pause(180);
  const afterWait = records.length;
  const next = good([service('source','type Query { forbidden: Float }')]).supergraphSdl;
  const late = await outcome(() => publish(next));
  emitObservation(JSON.stringify({before,live,stop,stoppedSchema,atStop,afterWait,late,after:apiFields(gateway.schema)}));
} finally {try {if (!stopped) await gateway.stop();} finally {await endpoint.close();}}
''')
    assert result['before'] == {'initial': 'Int'}
    assert result['live'] == {'polled': 'String!'}
    assert result['after'] == result['stoppedSchema']
    assert result['stop'] == {'status': 'fulfilled'}
    assert result['atStop'] >= 2
    assert result['afterWait'] == result['atStop']
    assert result['late'] == {'status': 'rejected'}
