# feature: F03
from _helpers import plan_nodes
from F03_helpers import (f03_observe, f03_fields, f03_field_names, f03_fetches)


def test_cross_subgraph_entity_handoff():
    observed = f03_observe('''
const p = inspectPlan(makePlan(handoffServices(), '{ item { title cost label } }'));
const {buildSubgraphSchema} = require('./subgraph-js/dist');
const services = [
 service('shelves',vel(['key']) + `
  type Query { shelves(ids:[ID!]!):[Shelf] single:Item }
  type Shelf { entries:[Item] }
  type Item @key(fields:"sku") { sku:ID! weight:Int title:String }`),
 service('costs',vel(['key','external','requires']) + `
  type Item @key(fields:"sku") { sku:ID! weight:Int @external cost:Int @requires(fields:"weight") }`)
];
const item = id => ({sku:id, weight:Number(id), title:'Entry '+id});
const schemas = Object.fromEntries(services.map(s => [s.name,buildSubgraphSchema({typeDefs:s.typeDefs,
 resolvers:s.name === 'shelves' ? {Query:{
  shelves:(_, {ids}) => ids.map(id => id === '0' ? null : {entries:[item(id),null,item(String(Number(id)+1))]}),
  single:() => item('11')
 }} : {Item:{__resolveReference:r => r, cost:r => r.weight*5}}
})]));
// Two locations of the same entity type, nested lists, null elements and aliases
// force the plan to identify the right merge destinations, not just the type.
const source='query($ids:[ID!]!){ chosen:shelves(ids:$ids){ rows:entries { title charge:cost } } lone:single { charge:cost } }';
const nestedPlan=makePlan(services,source), executions=[];
for (const ids of [['3','0','8'],['5'],[]]) {
 const execution=await executeDistributedPlan(nestedPlan,schemas,{ids});
 executions.push(await projectPlanData(services,source,execution.final,{ids}));
}
// A dependent chain, rather than a star, needs every intermediate field even
// though the client requests only the last one.
const chain=[service('start',vel(['key']) +
 'type Query { parcel:Parcel } type Parcel @key(fields:"id") { id:ID! step0:Int }')];
for (let i=1;i<=4;i++) chain.push(service('stage'+i,vel(['key','external','requires']) +
 `type Parcel @key(fields:"id") { id:ID! step${i-1}:Int @external step${i}:Int @requires(fields:"step${i-1}") }`));
const chainSchemas=Object.fromEntries(chain.map((s,i) => [s.name,buildSubgraphSchema({typeDefs:s.typeDefs,
 resolvers:i === 0 ? {Query:{parcel:()=>({id:'chain',step0:2})}} : {Parcel:{
  __resolveReference:r=>r,['step'+i]:r => r['step'+(i-1)]*2+i
 }}
})]));
const chainSource='{ parcel { result:step4 } }';
const chainExecution=await executeDistributedPlan(makePlan(chain,chainSource),chainSchemas);
emitObservation(JSON.stringify({p,executions,chain:await projectPlanData(chain,chainSource,chainExecution.final)}));
''')
    p = observed['p']
    assert observed['chain'] == {'parcel': {'result': 58}}
    for response, ids in zip(observed['executions'], [['3', '0', '8'], ['5'], []]):
        assert response == {
            'chosen': [None if id == '0' else {'rows': [
                {'title': f'Entry {id}', 'charge': int(id) * 5}, None,
                {'title': f'Entry {int(id) + 1}', 'charge': (int(id) + 1) * 5},
            ]} for id in ids],
            'lone': {'charge': 55},
        }
    assert {f['serviceName'] for f in plan_nodes(p, 'Fetch')} == {'catalog', 'shipping', 'labels'}
    catalog_fields = set().union(*(f03_field_names(f) for f in f03_fetches(p, 'catalog')))
    assert {'item', 'title', 'sku', '__typename', 'weight'} <= catalog_fields
    for service, field in [('shipping', 'cost'), ('labels', 'label')]:
        contributing = [f for f in f03_fetches(p, service) if field in f03_field_names(f)]
        assert contributing
        for f in contributing:
            assert '_entities' in f03_field_names(f)
            assert {'sku', '__typename'} <= {n['name'] for n in plan_nodes(f['requires'], 'Field')}
            # Representation inputs are selected on the entity type they identify.
            assert all(n.get('typeCondition') in (None, 'Item')
                       for n in plan_nodes(f['requires'], 'InlineFragment'))
            entities = next(n for n in f03_fields(f) if n['name']['value'] == '_entities')
            arg = next(a for a in entities['arguments'] if a['name']['value'] == 'representations')
            var = arg['value']['name']['value']
            op = next(d for d in f['document']['definitions'] if d['kind'] == 'OperationDefinition')
            assert any(d['variable']['name']['value'] == var for d in op['variableDefinitions'])


def test_only_contributing_subgraphs_are_fetched():
    results = f03_observe('''
emitObservation(JSON.stringify(['{ item { title } }','{ temperature }','{ item { label } }'].map(q=>inspectPlan(makePlan(handoffServices(),q)))));
''')
    for p, expected in zip(results, [
        {'catalog': {'item', 'title'}},
        {'weather': {'temperature'}},
        {'catalog': {'item', 'sku'}, 'labels': {'_entities', 'label'}},
    ]):
        assert {f['serviceName'] for f in plan_nodes(p, 'Fetch')} == set(expected)
        for service, fields in expected.items():
            actual = set().union(*(f03_field_names(f) for f in f03_fetches(p, service)))
            assert fields <= actual


def test_alias_fragments_variables_and_conditions():
    r = f03_observe('''
const {buildSchema, execute} = require('graphql');
const sdl='type Query { item(id:ID!):Item } type Item { title:String pages:Int }';
const services=[service('books',sdl)];
const sources=[
 'query Lookup($id:ID! = "default-book",$show:Boolean!){ chosen:item(id:$id){ ...Details } } fragment Details on Item { heading:title pages @include(if:$show) }',
 'query Lookup($id:ID! = "default-book",$show:Boolean!){ chosen:item(id:$id){ ... on Item { heading:title pages @skip(if:$show) } } }'
];
const results=[];
const rootValue={item:({id})=>({title:id,pages:80})};
for (const source of sources) {
 const p=inspectPlan(makePlan(services,source));
 const data=[], direct=[];
 for (const variableValues of [{id:'book-7',show:false},{id:'book-7',show:true},{show:false}]) {
  data.push(await executeLocalPlan(p,buildSchema(sdl),rootValue,variableValues));
  // Independent oracle: the client operation executed directly by graphql-js.
  direct.push(await execute({schema:buildSchema(sdl),document:parse(source),rootValue,variableValues}));
 }
 results.push({p,data,direct});
}
emitObservation(JSON.stringify(results));
''')
    for item, pages_when in zip(r, [True, False]):
        fetches = plan_nodes(item['p'], 'Fetch')
        assert any(n.get('alias', {}).get('value') == 'chosen' for f in fetches for n in f03_fields(f))
        assert any(n.get('alias', {}).get('value') == 'heading' for f in fetches for n in f03_fields(f))
        # A Condition may consume a request variable without forwarding it to
        # any fetch. Execution checks both branch selection and fetch variables.
        for response, direct, show, title in zip(item['data'], item['direct'],
                                                 [False, True, False],
                                                 ['book-7', 'book-7', 'default-book']):
            expected = {'heading': title}
            if show == pages_when:
                expected['pages'] = 80
            assert not response.get('errors') and not direct.get('errors')
            # Support selections inside a contributing fetch are not client output.
            # Still check the conditional response name before projecting anything.
            actual = response['data']['chosen']
            assert ('pages' in actual) == (show == pages_when)
            assert {name: actual[name] for name in expected} == expected
            assert direct['data'] == {'chosen': expected}


def test_operation_kinds_abstract_types_and_introspection():
    r = f03_observe('''
const {buildSchema,execute}=require('graphql');
const sdl=`type Query { search:[Result!]! count:Int } union Result=Book|Film
 type Book { title:String pages:Int } type Film { title:String minutes:Int }
 type Mutation { update:Int } type Subscription { changed:Int }`;
const services=[service('media',sdl),service('other','type Query { other:Int } type Mutation { publish:Int }')];
const abstract=inspectPlan(makePlan(services,'{ search { __typename ... on Book { title pages } ... on Film { title minutes } } }'));
const response=await executeLocalPlan(abstract,buildSchema(sdl),{search:[{__typename:'Book',title:'B',pages:17},{__typename:'Film',title:'F',minutes:92}]},{});
const {buildSubgraphSchema}=require('./subgraph-js/dist');
const subscriptionServices=[
 service('events',vel(['key'])+'type Query { unused:Int } type Subscription { changed:Item } type Item @key(fields:"id") { id:ID! title:String }'),
 service('details',vel(['key'])+'type Item @key(fields:"id") { id:ID! cost:Int }')];
let eventId='9';
const subscriptionSchemas=Object.fromEntries(subscriptionServices.map((s,i)=>[s.name,
 buildSubgraphSchema({typeDefs:s.typeDefs,resolvers:i === 0 ? {
  Subscription:{changed:()=>({id:eventId,title:'Event '+eventId})}
 } : {Item:{__resolveReference:r=>({...r,cost:Number(r.id)*3})}}})]));
const subscriptionSource='subscription { changed { title cost } }';
const eventPlan=makePlan(subscriptionServices,subscriptionSource), events=[];
const mutationPlan=inspectPlan(makePlan(services,'mutation { first:update publish second:update }'));
const mutationOrder=[];
const mutationResponse=await executeLocalPlan(mutationPlan,
 buildSchema(sdl+' extend type Mutation { publish:Int }'),{
 update:()=>{mutationOrder.push('update');return mutationOrder.length;},
 publish:()=>{mutationOrder.push('publish');return mutationOrder.length;}
 },{});
for (eventId of ['9','2']) {
 const event=await executeDistributedPlan(eventPlan,subscriptionSchemas);
 events.push(await projectPlanData(subscriptionServices,subscriptionSource,event.final));
}
emitObservation(JSON.stringify({abstract,response,
 events, mutationOrder, mutationResponse,
 mutation:mutationPlan,
 subscription:inspectPlan(makePlan(services,'subscription { changed }')),
 introspection:inspectPlan(makePlan(services,'{ __schema { queryType { name } } __type(name:"Book") { name } __typename count }')),
 pure:makePlan(services,'{ __schema { queryType { name } } }')
}));
''')
    assert not r['response'].get('errors')
    assert r['events'] == [
        {'changed': {'title': 'Event 9', 'cost': 27}},
        {'changed': {'title': 'Event 2', 'cost': 6}},
    ]
    assert r['response']['data']['search'] == [{'__typename': 'Book', 'title': 'B', 'pages': 17}, {'__typename': 'Film', 'title': 'F', 'minutes': 92}]
    # FP-03.03: mutation order and aliases survive actual fetch execution.
    assert r['mutationOrder'] == ['update','publish','update']
    assert {name:r['mutationResponse']['data'][name] for name in ['first','publish','second']} == {
        'first':1,'publish':2,'second':3}
    m = r['mutation']['node']
    # Root mutation fields run serially in request order, so the two fields of
    # the same subgraph cannot be merged around the other subgraph's field.
    assert [f['serviceName'] for f in plan_nodes(m, 'Fetch')] == ['media', 'other', 'media']
    mutation_fetches = plan_nodes(m, 'Fetch')
    for first, second in zip(mutation_fetches, mutation_fetches[1:]):
        assert any(
            any(first in plan_nodes(earlier, 'Fetch') for earlier in sequence['nodes'][:index])
            and second in plan_nodes(later, 'Fetch')
            for sequence in plan_nodes(m, 'Sequence')
            for index, later in enumerate(sequence['nodes']))
    assert all(f['operationKind'] == 'mutation' for f in plan_nodes(m, 'Fetch'))
    for f, field in zip(plan_nodes(m, 'Fetch'), ['update', 'publish', 'update']):
        op = next(d for d in f['document']['definitions'] if d['kind'] == 'OperationDefinition')
        assert op['operation'] == 'mutation'
        assert f03_field_names(f) - {'__typename'} == {field}
    s = r['subscription']['node']
    assert s['kind'] == 'Subscription'
    assert s['primary']['operationKind'] == 'subscription'
    assert 'changed' in f03_field_names(s['primary'])
    assert next(d for d in s['primary']['document']['definitions'] if d['kind'] == 'OperationDefinition')['operation'] == 'subscription'
    assert r['pure']['kind'] == 'QueryPlan' and not plan_nodes(r['pure'], 'Fetch')
    fs = plan_nodes(r['introspection'], 'Fetch')
    assert fs and 'count' in set().union(*(f03_field_names(f) for f in fs))
    assert all(not {'__schema', '__type'} & f03_field_names(f) for f in fs)


def test_invalid_operations_are_refused():
    outcomes = f03_observe('''
const services=[service('books','type Query { book(id:ID!):String }')];
const sg=Supergraph.build(good(services).supergraphSdl);
const planner=new QueryPlanner(sg);
const results=[];
for (const q of ['{ book(', '{ missing }','{ book }','{ book(id:"a") { title } }']) {
 try { results.push({plan:planner.buildQueryPlan(operationFromDocument(sg.apiSchema(),parse(q)))}); }
 catch(e) { results.push({error:true}); }
}
emitObservation(JSON.stringify({valid:makePlan(services,'{ book(id:"a") }'),results}));
''')
    assert plan_nodes(outcomes['valid'], 'Fetch')
    assert outcomes['results'] == [{'error': True}] * 4


def test_parallel_dependencies_requirements_and_provisions():
    r = f03_observe('''
emitObservation(JSON.stringify({
 independent:inspectPlan(makePlan(handoffServices(),'{ item { title } temperature }')),
 dependent:inspectPlan(makePlan(handoffServices(),'{ item { cost } }')),
 provided:inspectPlan(makePlan(handoffServices(),'{ featured { label } }')),
 ordinary:inspectPlan(makePlan(handoffServices(),'{ item { label } }'))
}));
''')
    parallel = plan_nodes(r['independent'], 'Parallel')
    assert any({f['serviceName'] for f in plan_nodes(n, 'Fetch')} == {'catalog', 'weather'} for n in parallel)
    # FP-03.05: independent contributions occupy different parallel branches.
    assert any(
        any(f['serviceName'] == 'catalog' and {'item', 'title'} <= f03_field_names(f)
            for f in plan_nodes(first, 'Fetch'))
        and any(f['serviceName'] == 'weather' and 'temperature' in f03_field_names(f)
                for f in plan_nodes(second, 'Fetch'))
        for n in parallel for i, first in enumerate(n['nodes'])
        for j, second in enumerate(n['nodes']) if i != j)
    dependent = r['dependent']
    shipping = [f for f in f03_fetches(dependent, 'shipping') if 'cost' in f03_field_names(f)]
    assert shipping and all('weight' in {n['name'] for n in plan_nodes(f['requires'], 'Field')} for f in shipping)
    for fetch in shipping:
        assert any(fetch in plan_nodes(flatten, 'Fetch') for flatten in plan_nodes(dependent, 'Flatten'))
        assert any(
            fetch in plan_nodes(later, 'Fetch') and any(
                'weight' in f03_field_names(source)
                for earlier in sequence['nodes'][:index]
                for source in f03_fetches(earlier, 'catalog'))
            for sequence in plan_nodes(dependent, 'Sequence')
            for index, later in enumerate(sequence['nodes']))
    provided = plan_nodes(r['provided'], 'Fetch')
    assert {f['serviceName'] for f in provided} <= {'catalog', 'labels'}
    assert 'catalog' in {f['serviceName'] for f in provided}
    assert 'label' in set().union(*(f03_field_names(f) for f in provided))
    assert {f['serviceName'] for f in plan_nodes(r['ordinary'], 'Fetch')} == {'catalog', 'labels'}


def test_conditions_defer_dependencies_and_overrides():
    r = f03_observe('''
const services=handoffServices(), schemas=handoffSchemas(services);
const conditional=[];
for (const directive of ['include','skip']) {
 const source=`query($enabled:Boolean!){ item { title cost @${directive}(if:$enabled) } }`;
 const plan=makePlan(services,source);
 const results=[];
 for (const enabled of [false,true]) {
  const execution=await executeDistributedPlan(plan,schemas,{enabled});
  // Probe a fixed selection: reapplying the client's condition would mask a
  // planner that lost the condition and fetched cost unconditionally.
  results.push(await projectPlanData(services,'{ item { title cost } }',execution.final));
 }
 conditional.push(results);
}
const config={incrementalDelivery:{enableDefer:true}};
const deferredPlan=makePlan(services,'{ item { title ... @defer { cost } } }',config);
const deferred=await executeDistributedPlan(deferredPlan,schemas);
const portions=planResponsePortions(deferredPlan,deferred,'{ item { title ... @defer { cost } } }');
// Response portions must identify their location in the client operation,
// independently of whether their fields were fetched early or later.
const locations=[];
function readDeferredLocations(value) {
 if (!value || typeof value !== 'object') return;
 if (value.kind === 'Defer') locations.push(...value.deferred.map(block=>block.queryPath));
 for (const child of Object.values(value)) {
  if (Array.isArray(child)) child.forEach(readDeferredLocations);
  else readDeferredLocations(child);
 }
}
readDeferredLocations(deferredPlan);
const immediatePlan=makePlan(services,'{ item { title cost } }',config);
const immediate=await executeDistributedPlan(immediatePlan,schemas);
const override=[
 service('old',vel(['key'])+'type Query { item:Item } type Item @key(fields:"id") { id:ID! value:String }'),
 service('new',vel(['key','override'])+'type Item @key(fields:"id") { id:ID! value:String @override(from:"old") }')];
emitObservation(JSON.stringify({conditional,
 initial:portions.initial,
 patches:portions.patches.reduce(mergePlanData,{}),
 locations,
 final:await projectPlanData(services,'{ item { title cost } }',deferred.final),
 immediate:await projectPlanData(services,'{ item { title cost } }',immediate.final),
 deferredBlocks:deferred.patches.length, immediateBlocks:immediate.patches.length,
 override:inspectPlan(makePlan(override,'{ item { value } }'))
}));
''')
    for results, cost_when in zip(r['conditional'], [True, False]):
        for response, enabled in zip(results, [False, True]):
            expected = {'title': 'Field guide', 'cost': 21 if enabled == cost_when else None}
            assert response == {'item': expected}
    assert r['initial'] == {'item': {'title': 'Field guide'}}
    assert r['locations'] and all(path == ['item'] for path in r['locations'])
    assert r['deferredBlocks'] > 0
    assert r['patches'] == {'item': {'cost': 21}}
    assert r['final'] == r['immediate'] == {'item': {'title': 'Field guide', 'cost': 21}}
    assert r['immediateBlocks'] == 0
    assert 'value' in set().union(*(f03_field_names(f) for f in f03_fetches(r['override'], 'new')))
    assert all('value' not in f03_field_names(f) for f in f03_fetches(r['override'], 'old'))


def test_recursive_selection_limit_boundary():
    outcomes = f03_observe(r'''
const sg=Supergraph.build(good([service('local','type Query { value:Int }')]).supergraphSdl);
// The public single-subgraph bypass keeps these large expanded documents compact
// while retaining the recursive guard that also protects this planning path.
const planner=new QueryPlanner(sg,{debug:{bypassPlannerForSingleSubgraph:true}});
function expandedSelections(count) {
 const defs=['fragment A0 on Query { value }','fragment B0 on Query { value }'];
 // An inline fragment counts itself and its nested field.
 const selections=['... on Query { inline:value }'];
 count-=2;
 const weights=[2];
 // Each spread adds one selection; either fragment at level i contains two
 // distinct spreads to the preceding level. This is fixture size accounting,
 // not an implementation of the product's validation or planner.
 for(let i=1;i<23;i++) {
  defs.push(`fragment A${i} on Query { ...A${i-1} ...B${i-1} }`,
            `fragment B${i} on Query { ...A${i-1} ...B${i-1} }`);
  weights.push(2*weights[i-1]+1);
 }
 for(let i=weights.length-1;i>=0;i--) {
  while(count>=weights[i]) {
   selections.push(`...${selections.includes('...A'+i)?'B':'A'}${i}`);
   count-=weights[i];
  }
 }
 if(count) selections.push('tail:value');
  // Only include reachable definitions: unused fragments are not valid GraphQL.
  const operation = `{ ${selections.join(' ')} }`;
  const reachable = new Set();
  function mark(text) {
   for (const match of text.matchAll(/\.\.\.([AB][0-9]+)/g)) {
    const name = match[1];
    if (reachable.has(name)) continue;
    reachable.add(name);
    mark(defs.find(d => d.startsWith('fragment '+name+' on ')));
   }
  }
  mark(operation);
  return operation+' '+defs.filter(d => reachable.has(d.split(' ')[1])).join(' ');
}
const {buildSchema}=require('graphql');
const schema=buildSchema('type Query { value:Int }');
const out=[];
for(const count of [9999999,10000000,10000001]) {
 const source=expandedSelections(count);
 const op=operationFromDocument(sg.apiSchema(),parse(source));
 // At the limit, omitting the options still plans. Over it, also check the
 // omitted-option default and that disabling only the other safety check
 // leaves this one enabled.
 const settings={9999999:[false,true],10000000:[false,true,undefined],
   10000001:[false,true,undefined,'otherDisabled']}[count];
 for(const setting of settings) {
  const disabled = setting === true;
  let p;
  try {p = setting === undefined ? planner.buildQueryPlan(op)
    : setting === 'otherDisabled' ? planner.buildQueryPlan(op,{nonLocalSelectionsLimitDisabled:true})
    : planner.buildQueryPlan(op,{recursiveSelectionsLimitDisabled:setting});}
  catch(e) {out.push({count,disabled,rejected:true});continue;}
  const response=await executeLocalPlan(p,schema,{value:23},{});
  const services=[];
  function collect(node) {
    if (!node || typeof node !== 'object') return;
    if (node.kind === 'Fetch') services.push(node.serviceName);
    for (const v of Object.values(node)) {if(Array.isArray(v)) v.forEach(collect);else collect(v);}
  }
  collect(p);
  out.push({count,disabled,response,services,tail:source.includes('tail:value')});
 }
}
emitObservation(JSON.stringify(out));
''')
    assert len(outcomes) == 9
    for outcome in outcomes:
        rejected = outcome['count'] > 10_000_000 and not outcome['disabled']
        if rejected:
            assert outcome == {'count': outcome['count'], 'disabled': False, 'rejected': True}
        else:
            assert 'rejected' not in outcome
            # FP-03.01/03.03 and 03.06 apply together to accepted operations.
            expected = {'inline':23, 'value':23}
            if outcome['tail']:
                expected['tail'] = 23
            assert outcome['services'] and set(outcome['services']) == {'local'}
            assert {name:outcome['response']['data'][name] for name in expected} == expected



def test_non_local_selection_limit_boundary():
    outcomes = f03_observe(r'''
const sg=Supergraph.build(good([service('local','type Query { value:Int }')]).supergraphSdl);
const {buildSchema}=require('graphql');
const schema=buildSchema('type Query { value:Int }');
const planner=new QueryPlanner(sg);
const out=[];
// Distinct root response names retain every requested selection in the Fetch.
// Root field selections each contribute one to this safety count.
for(const [count,setting] of [[99999,false],[100000,undefined],[100001,false],[100001,true],[100001,undefined]]) {
 const disabled = setting === true;
 const source='{ '+Array.from({length:count},(_,i)=>`a${i}:value`).join(' ')+' }';
 const op=operationFromDocument(sg.apiSchema(),parse(source));
 let p;
 try {
  p=setting === undefined ? planner.buildQueryPlan(op) : planner.buildQueryPlan(op,
    {recursiveSelectionsLimitDisabled:true,nonLocalSelectionsLimitDisabled:setting});
 } catch(e) {out.push({count,disabled,rejected:true});continue;}
 // Reading the returned document is outside the rejection capture: a broken
 // plan or an observation failure must not masquerade as a safety rejection.
  const fetches=[];
 function walk(n) {
  if(!n || typeof n!=='object') return;
  if(n.kind==='Fetch') {
    fetches.push({service:n.serviceName});
  }
  for(const v of Object.values(n)) {
   if(Array.isArray(v)) v.forEach(walk); else walk(v);
  }
 }
 walk(p);
  const response=await executeLocalPlan(p,schema,{value:17},{});
  out.push({count,disabled,fetches,response});
}
emitObservation(JSON.stringify(out));
''', timeout=900)
    assert len(outcomes) == 5
    for outcome in outcomes:
        if outcome['count'] > 100_000 and not outcome['disabled']:
            assert outcome == {'count': 100_001, 'disabled': False, 'rejected': True}
        else:
            assert 'rejected' not in outcome
            fetches = outcome['fetches']
            assert fetches and {f['service'] for f in fetches} == {'local'}
            data = outcome['response']['data']
            expected = {f'a{i}' for i in range(outcome['count'])}
            assert expected <= data.keys()
            assert all(data[name] == 17 for name in expected)
