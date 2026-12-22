# feature: F06
import json
import secrets
from collections import Counter

from _helpers import plan_nodes
from F03_helpers import f03_observe, f03_field_names
from F06_helpers import f06_observe, f06_marker_count, f06_fetch_displays, f06_defer_sections, f06_sections, f06_flatten_paths, f06_fetch_ids, f06_deferred_headers, f06_fetch_headers


def test_format_fetch_sequence_parallel_and_entity_handoff():
    alias = 'selected_' + secrets.token_hex(4)
    results = f03_observe('const alias = ' + json.dumps(alias) + ';\n' + r'''
const {prettyFormatQueryPlan} = require('./query-planner-js/dist');
const sources = ['{ item { title } }','{ item { title } temperature }',
                 `{ ${alias}:item { title cost } }`];
emitObservation(JSON.stringify(sources.map(source => {
  const plan = makePlan(handoffServices(),source);
  const text = prettyFormatQueryPlan(plan);
  return {plan:inspectPlan(plan),text};
})));
''')
    simple, independent, dependent = results
    for result in results:
        text, plan = result['text'], result['plan']
        for label in ['Fetch', 'Sequence', 'Parallel', 'Flatten']:
            assert f06_marker_count(text, label) == len(plan_nodes(plan, label))
        assert Counter(f06_flatten_paths(text)) == Counter(
            '.'.join(map(str, node['path'])) for node in plan_nodes(plan, 'Flatten'))
        for fetch in plan_nodes(plan, 'Fetch'):
            assert fetch['serviceName'] in text
        assert 'title' in text
    assert f06_marker_count(simple['text'], 'Fetch') > 0
    assert 'temperature' in independent['text']
    assert 'weather' not in simple['text']
    # Each handoff must show this fetch's own inputs before its contributed
    # fields, without requiring any particular planner decomposition.
    for result in results:
        fetches = plan_nodes(result['plan'], 'Fetch')
        displays = f06_fetch_displays(result['text'])
        assert len(displays) == len(fetches)
        for fetch in fetches:
            candidates = [display for service, identifier, display in f06_fetch_headers(result['text'])
                          if service == fetch['serviceName'] and identifier == fetch.get('id')]
            required = [selection['name'] for selection in plan_nodes(fetch.get('requires', []), 'Field')]
            required += [fragment['typeCondition']
                         for fragment in plan_nodes(fetch.get('requires', []), 'InlineFragment')
                         if fragment.get('typeCondition')]
            contributed = f03_field_names(fetch) & {'title', 'cost', 'temperature'}
            assert any(
                (('=>' in display and all(f06_marker_count(display.split('=>', 1)[0], name)
                                         for name in required)) if required else '=>' not in display)
                and all(f06_marker_count(display.split('=>')[-1], name) for name in contributed)
                for display in candidates)
        assert result['text'].count('=>') == sum(bool(fetch.get('requires')) for fetch in fetches)
        # Sequence order is defined relative to the supplied plan. With unique
        # services in these examples, each display has an unambiguous identity.
        all_services = [fetch['serviceName'] for fetch in fetches]
        if len(all_services) == len(set(all_services)):
            for sequence in plan_nodes(result['plan'], 'Sequence'):
                services = [fetch['serviceName'] for fetch in plan_nodes(sequence, 'Fetch')]
                positions = [next(i for i, display in enumerate(displays)
                                  if f06_fetch_headers(display)[0][0] == service) for service in services]
                assert positions == sorted(positions)
    assert 'shipping' not in simple['text'] and 'cost' not in simple['text']


def test_format_conditions_and_deferred_work():
    suffix = secrets.token_hex(4)
    results = f03_observe('const suffix = ' + json.dumps(suffix) + ';\n' + r'''
const {prettyFormatQueryPlan} = require('./query-planner-js/dist');
const sources = [
 '{ item { title cost } }',
 'query($enabled:Boolean!){ item { title cost @include(if:$enabled) } }',
 'query($enabled:Boolean!){ item { title cost @skip(if:$enabled) } }',
 '{ item { title ... @defer { cost } } }'
];
const results=sources.map(source => {
 const plan=makePlan(handoffServices(),source,{incrementalDelivery:{enableDefer:true}});
 const text=prettyFormatQueryPlan(plan);
 return {plan:inspectPlan(plan),text};
});
// A supplied plan isolates formatting from planner decomposition choices.
const supplied={kind:'QueryPlan',node:{kind:'Defer',
 primary:{node:{kind:'Parallel',nodes:[
  {kind:'Fetch',id:'first_'+suffix,serviceName:'origin',operationKind:'query',operation:'{ item { related { title } } }'},
  {kind:'Fetch',id:'second_'+suffix,serviceName:'baseline',operationKind:'query',operation:'{ title }'}]}},
 deferred:[{depends:[{id:'first_'+suffix}],queryPath:['item','related'],
   node:{kind:'Fetch',serviceName:'later',operationKind:'query',operation:'{ cost }'}},
  {depends:[],queryPath:[],node:{kind:'Fetch',serviceName:'independent',operationKind:'query',operation:'{ title }'}}]}};
results.push({plan:inspectPlan(supplied),text:prettyFormatQueryPlan(supplied),supplied:true});
const branches={kind:'QueryPlan',node:{kind:'Condition',condition:'choice',
 ifClause:{kind:'Fetch',serviceName:'yesBranch',operationKind:'query',operation:'{ title }'},
 elseClause:{kind:'Fetch',serviceName:'noBranch',operationKind:'query',operation:'{ cost }'}}};
results.push({plan:inspectPlan(branches),text:prettyFormatQueryPlan(branches),branches:true});
emitObservation(JSON.stringify(results));
''')
    for result in results:
        text, plan = result['text'], result['plan']
        for fetch in plan_nodes(plan, 'Fetch'):
            assert fetch['serviceName'] in text
            for field in {'title', 'cost'} & f03_field_names(fetch):
                assert f06_marker_count(text, field)
            # Fetch operations may themselves carry the condition.
            for directive in ('@include', '@skip'):
                if directive in fetch['operation']:
                    assert directive in text and '$enabled' in text
        conditions = plan_nodes(plan, 'Condition')
        for condition in conditions:
            assert '$' + condition['condition'] in text
            if condition.get('ifClause') and condition.get('elseClause'):
                assert all(f06_marker_count(text, label) for label in ('Condition', 'Then', 'Else'))
            elif condition.get('ifClause'):
                assert f06_marker_count(text, 'Include')
            elif condition.get('elseClause'):
                assert f06_marker_count(text, 'Skip')
        if result.get('branches'):
            sections = f06_sections(text, ['Then', 'Else'])
            assert sorted(label for label, _ in sections) == ['Else', 'Then']
            for label, display in sections:
                service, field = {'Then': ('yesBranch', 'title'), 'Else': ('noBranch', 'cost')}[label]
                assert f06_marker_count(display, service) and f06_marker_count(display, field)
        defers = plan_nodes(plan, 'Defer')
        assert f06_marker_count(text, 'Defer') == len(defers)
        assert f06_marker_count(text, 'Primary') == len(defers)
        assert f06_marker_count(text, 'Deferred') == sum(len(d['deferred']) for d in defers)
        assert Counter((frozenset(ids),path) for ids,path in f06_deferred_headers(text)) == Counter(
            (frozenset(str(d['id']) for d in block['depends']), '/'.join(block['queryPath']))
            for defer in defers for block in defer['deferred'])
        # A formatter that merely emits all labels and all fields can swap the
        # meaning of the immediate and deferred sections. Read each carrier.
        if result.get('supplied'):
            defer = defers[0]
            expected_sections = [('Primary', defer['primary'].get('node'))] + [
                ('Deferred', block.get('node')) for block in defer['deferred']]
            sections = f06_defer_sections(text)
            assert Counter(f06_fetch_ids(sections[0][1])) == Counter(
                str(fetch['id']) for fetch in plan_nodes(defer['primary'], 'Fetch') if fetch.get('id') is not None)
            assert len(sections) == len(expected_sections)
            assert sections[0][0] == 'Primary'
            associated = [(sections[0][1],defer['primary'].get('node'))]
            for label,display in sections[1:]:
                assert label == 'Deferred'
                headers = f06_deferred_headers('Deferred'+display)
                assert len(headers) == 1
                ids,path = headers[0]
                matches = [block for block in defer['deferred']
                           if {str(d['id']) for d in block['depends']} == ids
                           and '/'.join(block['queryPath']) == path]
                assert len(matches) == 1
                associated.append((display,matches[0].get('node')))
            for display,node in associated:
                for fetch in plan_nodes(node, 'Fetch'):
                    assert (fetch['serviceName'],fetch.get('id')) in [
                        (service,identifier) for service,identifier,_ in f06_fetch_headers(display)]
                    for field in {'title', 'cost'} & f03_field_names(fetch):
                        assert f06_marker_count(display, field)


def test_planning_failure_has_no_representation_or_plan_callback():
    result = f06_observe(r'''
const live=await f06Live(true);
try {
 const valid=await live.gateway.executor(f06Request('query Before { value }'));
 const baseline=live.events.plans.slice(); live.events.plans.length=0;
 const failures=[];
 for (const source of ['query Missing { unknownField }','query Invalid { value { child } }']) {
  try {
   const response=await live.gateway.executor(f06Request(source));
   failures.push({carrier:'returned',response});
  } catch(error) {
   if (!(error instanceof Error)) throw error;
   failures.push({carrier:'thrown'});
  }
 }
 const failedPlans=live.events.plans.slice();
 const recovered=await live.gateway.executor(f06Request('query After { value }'));
 emitObservation(JSON.stringify({valid,baseline,failures,failedPlans,recovered}));
} finally {await live.close();}
''')
    for key in ['valid', 'recovered']:
        assert result[key]['data'] == {'value': 37}
        assert not result[key].get('errors')
        text = result[key]['extensions']['__queryPlanExperimental']
        assert f06_marker_count(text, 'Fetch') > 0 and 'values' in text and 'value' in text
    assert result['baseline']
    assert len(result['failures']) == 2
    for refusal in result['failures']:
        if refusal['carrier'] == 'returned':
            response = refusal['response']
            assert response.get('data') is None
            assert response.get('errors')
            assert all(isinstance(error['message'], str) and error['message']
                       for error in response['errors'])
            representation = response.get('extensions', {}).get('__queryPlanExperimental')
            # A boolean support indicator is not a formatted or typed plan.
            assert representation is None or representation is True
        else:
            assert refusal['carrier'] == 'thrown'
    assert result['failedPlans'] == []


def test_reachable_observers_identify_schema_load_update_and_operation():
    result = f06_observe(r'''
const live=await f06Live(true);
try {
 const loaded=live.events.schemas.slice();
 live.events.schemas.length=0; live.events.changes.length=0;
 const firstRequest=f06Request('query Original { value }','internal',{principal:'first'});
 const before=await live.gateway.executor(firstRequest);
 const firstPlans=live.events.plans.splice(0);
 const repeatedRequest=f06Request('query Original { value }','internal',{principal:'second'});
 repeatedRequest.document=firstRequest.document;
 const repeated=await live.gateway.executor(repeatedRequest);
 const repeatedPlans=live.events.plans.splice(0);
 await live.update();
 const after=await live.gateway.executor(f06Request('query Changed { value extra }','internal'));
 emitObservation(JSON.stringify({loaded,updates:live.events.schemas,changes:live.events.changes,
   plans:[...firstPlans,...live.events.plans],before,after,repeated,repeatedPlans}));
} finally {await live.close();}
''')
    initial, updated = {'value': 'Int!'}, {'value': 'Int!', 'extra': 'String!'}
    assert result['loaded'] and result['updates'] and result['changes']
    for event in result['loaded']:
        assert event == {'fields': initial, 'description': initial}
    for event in result['updates']:
        assert event == {'fields': updated, 'description': updated}
    assert all(event == updated for event in result['changes'])
    assert not result['before'].get('errors') and not result['after'].get('errors')
    assert result['before']['data'] == {'value': 37}
    assert result['after']['data'] == {'value': 37, 'extra': 'updated'}
    assert result['repeated']['data'] == {'value': 37}
    assert not result['repeated'].get('errors')
    assert result['repeatedPlans']
    for event in result['repeatedPlans']:
        assert event['operation'] == 'Original'
        assert event['source'] == 'query Original { value }'
        assert event['context'] == {'principal': 'second'}
        assert set(event['services']) == {'values'}
        assert event['schema'] == initial
        assert event['plan'] == result['repeated']['extensions']['__queryPlanExperimental']
    for operation, source, schema, response in [
        ('Original', 'query Original { value }', initial, result['before']),
        ('Changed', 'query Changed { value extra }', updated, result['after']),
    ]:
        events = [e for e in result['plans'] if e['operation'] == operation]
        assert events
        for event in events:
            assert event['source'] == source and event['schema'] == schema
            assert event['context'] == ({'principal':'first'} if operation == 'Original' else {})
            assert set(event['services']) == {'values'}
            assert event['plan'] == response['extensions']['__queryPlanExperimental']
            assert {f['serviceName'] for f in plan_nodes(event['plan'], 'Fetch')} == {'values'}


def test_normal_observers_preserve_schema_plan_and_execution():
    result = f06_observe(r'''
const observations=[];
for (const observed of [false,true]) {
 const live=await f06Live(observed);
 try {
  const initial=apiFields(live.gateway.schema);
  const before=await live.gateway.executor(f06Request('query Original { value }','internal'));
  const beforeRequests=live.requests.splice(0);
  await live.update();
  const updated=apiFields(live.gateway.schema);
  const after=await live.gateway.executor(f06Request('query Changed { value extra }','internal'));
  observations.push({initial,updated,before:f06ResponseView(before),
    after:f06ResponseView(after),beforeRequests,afterRequests:live.requests.splice(0),events:live.events});
 } finally {await live.close();}
}
emitObservation(JSON.stringify(observations));
''')
    baseline, observed = result
    for key in ['initial', 'updated']:
        assert observed[key] == baseline[key]
    assert observed['initial'] == {'value': 'Int!'}
    assert observed['updated'] == {'value': 'Int!', 'extra': 'String!'}
    for key, data in [('before', {'value': 37}), ('after', {'value': 37, 'extra': 'updated'})]:
        for run in [baseline, observed]:
            assert run[key]['data'] == data and not run[key].get('errors')
            plan = run[key]['plan']
            assert plan['kind'] == 'QueryPlan' and plan['fetches']
            assert {fetch['service'] for fetch in plan['fetches']} == {'values'}
            assert all(fetch['operationKind'] == 'query' for fetch in plan['fetches'])
            fields = {selection['name']['value']
                       for fetch in plan['fetches']
                       for selection in plan_nodes(fetch['document'], 'Field')}
            assert set(data) <= fields
        # FP-06.04: callback presence preserves client work and dependencies.
        views = [_work_view(run[key]['plan']['tree'],run[key]['plan']['fetches'],set(data))
                 for run in [baseline,observed]]
        assert views[0] == views[1]
        actual = [Counter(path for request in run[key+'Requests']
                          for path in _client_work(request['document'],set(data)))
                  for run in [baseline,observed]]
        assert actual[0] == actual[1]
        assert set(actual[0]) == {(name,) for name in data}
        assert set(views[0][0]) == {('values',name) for name in data}
    assert observed['events']['schemas'] and observed['events']['changes'] and observed['events']['plans']


def _client_work(document, requested):
    definitions = document['definitions']
    fragments = {d['name']['value']:d for d in definitions if d['kind'] == 'FragmentDefinition'}
    def walk(selection_set, path=()):
        result = set()
        for node in selection_set['selections']:
            if node['kind'] == 'FragmentSpread':
                result |= walk(fragments[node['name']['value']]['selectionSet'], path)
            elif node['kind'] == 'InlineFragment':
                result |= walk(node['selectionSet'], path)
            else:
                location = (*path,node['name']['value'])
                if node.get('selectionSet'):
                    result |= walk(node['selectionSet'],location)
                elif location[0] in requested:
                    result.add(location)
        return result
    return set().union(*(walk(d['selectionSet']) for d in definitions if d['kind']=='OperationDefinition'))


def _work_view(tree, fetches, requested):
    """Observe contributions, multiplicity and ordering without generated names."""
    documents = iter(fetches)
    edges = set()
    counts = Counter()
    def read(node):
        if not node:
            return set()
        if node['kind'] == 'Fetch':
            fetch = next(documents)
            work = {(fetch['service'],*path) for path in _client_work(fetch['document'],requested)}
            counts.update(work)
            return work
        if node['kind'] in ('Sequence','Parallel'):
            groups = [read(child) for child in node['nodes']]
            if node['kind'] == 'Sequence':
                for i, first in enumerate(groups):
                    for second in groups[i+1:]:
                        edges.update((a,b) for a in first for b in second)
            return set().union(*groups)
        if node['kind'] == 'Flatten':
            return read(node['node'])
        raise AssertionError('Unexpected plan for unconditional scalar query: '+node['kind'])
    read(tree.get('node'))
    return counts,edges
