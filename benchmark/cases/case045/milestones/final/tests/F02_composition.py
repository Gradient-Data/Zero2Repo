# feature: F02
import json
import re
import secrets

from _helpers import plan_nodes
from F02_helpers import f02_observe


def diagnostic_mentions(message, *names):
    return all(re.search(r'(?<![A-Za-z0-9_])' + re.escape(name) + r'(?![A-Za-z0-9_])', message)
               for name in names)


def test_compatible_subgraphs_merge():
    suffix = secrets.token_hex(4)
    r = f02_observe('const suffix = ' + json.dumps(suffix) + ';\n' + '''
const r = good([
 service('inventory', 'type Query { stock: Int }'),
 service('library', 'type Query { book(scale:Int = 3): Book } type Book { title: String pages: [Int!]! }'),
 service('weather', 'type Query { temperature: Float }')
]);
const sg = Supergraph.build(r.supergraphSdl);
// Also compose a distinct graph in the same process. A previous schema, a
// fixed service set or a fixed small merge width is not an answer for this one.
const {graphql} = require('graphql');
const executions=[], types=[];
for (const api of [r.schema.toAPISchema(),sg.apiSchema()]) {
 const schema=api.toGraphQLJSSchema();
 const book=schema.getQueryType().getFields().book;
 types.push({result:String(book.type),arguments:Object.fromEntries(book.args.map(arg=>[arg.name,String(arg.type)])),
   fields:Object.fromEntries(Object.entries(schema.getType('Book').getFields()).map(([name,field])=>[name,String(field.type)]))});
}
// Independent behavior oracle: merged defaults, argument types and result
// wrappers must retain their meaning through both composition outputs.
for (const schema of [r.schema.toAPISchema(),sg.apiSchema()]) {
 for (const [source,variableValues] of [
  ['{ book { title pages } }',{}],
  ['query($n:Int!){ book(scale:$n) { title pages } }',{n:8}]
 ]) executions.push(await graphql({schema:schema.toGraphQLJSSchema(),source,variableValues,
  rootValue:{book:({scale})=>({title:'Scale '+scale,pages:[scale,scale+1]})}}));
}
const count=6;
const other=good(Array.from({length:count},(_,i) => service('part'+i+'_'+suffix,
 `type Query { field${i}_${suffix}: Int }`)));
emitObservation(JSON.stringify({
 types, executions, other:Supergraph.build(other.supergraphSdl).apiSchema().schemaDefinition.root('query').type.fields().map(f=>f.name),
 fields:r.schema.schemaDefinition.root('query').type.fields().map(f => f.name),
 parsed:sg.apiSchema().schemaDefinition.root('query').type.fields().map(f => f.name),
 book:sg.apiSchema().type('Book').fields().map(f => f.name),
 graphs:parse(r.supergraphSdl).definitions.filter(d =>
   ['EnumTypeDefinition','EnumTypeExtension'].includes(d.kind) && d.name.value === 'join__Graph')
   .flatMap(d => d.values || []).map(v => valueFromASTUntyped(v.directives.find(d => d.name.value === 'join__graph').arguments.find(a => a.name.value === 'name').value))
}));
''')
    assert r['types'] == [{'result': 'Book', 'arguments': {'scale': 'Int'},
                           'fields': {'title': 'String', 'pages': '[Int!]!'}}] * 2
    assert r['executions'] == [
        {'data': {'book': {'title': 'Scale 3', 'pages': [3, 4]}}},
        {'data': {'book': {'title': 'Scale 8', 'pages': [8, 9]}}},
    ] * 2
    assert set(r['fields']) == {'stock', 'book', 'temperature'}
    assert set(r['parsed']) == set(r['fields'])
    assert set(r['book']) == {'title', 'pages'}
    assert set(r['graphs']) == {'inventory', 'library', 'weather'}
    assert set(r['other']) == {f'field{i}_{suffix}' for i in range(6)}


def test_composed_fields_are_plannable():
    r = f02_observe('''
const r = good([service('books', 'type Query { book: Book } type Book @key(fields:"isbn") { isbn: ID! title: String }'),
 service('ratings', 'type Book @key(fields:"isbn") { isbn: ID! rating: Int }')]);
emitObservation(JSON.stringify(plan(r, '{ book { title rating } }')));
''')
    fetches = plan_nodes(r, 'Fetch')
    assert {f['serviceName'] for f in fetches} == {'books', 'ratings'}
    # Parse fetch operations as GraphQL rather than matching printed formatting.
    fields = f02_observe('''
const operations = ''' + json.dumps([f['operation'] for f in fetches]) + ''';
emitObservation(JSON.stringify(operations.map(op => { const fields=[]; visit(parse(op), {Field(n) {fields.push(n.name.value)}}); return fields; })));
''')
    by_service = {}
    for fetch, selected_fields in zip(fetches, fields):
        by_service.setdefault(fetch['serviceName'], set()).update(selected_fields)
    assert {'book', 'title', 'isbn'} <= set(by_service['books'])
    assert {'_entities', 'rating'} <= set(by_service['ratings'])
    assert any(f.get('requires') for f in fetches if f['serviceName'] == 'ratings')


def test_fatal_composition_failures_identify_cause():
    r = f02_observe('''
emitObservation(JSON.stringify([
 failure([service('a','type Query { count: Int }'), service('b','type Query { count: String }')]),
 failure([service('a',vel(['key']) + 'type Query { item: Item } type Item @key(fields:"missing") { id: ID! }')]),
 failure([service('a',vel(['shareable']) + 'type Query { item: Item } type Item @shareable { x: Int }'),
          service('b',vel(['shareable']) + 'type Item @shareable { x: Int y: Int }')])
]));
''')
    # FP-02.03: identify the unique offending field or declaration; prose is not fixed.
    for outcome, code, alternatives in zip(r, ['FIELD_TYPE_MISMATCH', 'KEY_INVALID_FIELDS', 'SATISFIABILITY_ERROR'],
                                           [[('count',)], [('missing',), ('Item', 'key')], [('y',)]]):
        assert not outcome['schema'] and not outcome['sdl']
        errors = [e for e in outcome['errors'] if e['code'] == code]
        assert errors
        assert any(diagnostic_mentions(e['message'], *names) for e in errors for names in alternatives)


def test_hints_do_not_prevent_success():
    r = f02_observe('''
const r = good([service('a',vel(['shareable']) + 'type Query { number: Int } type Detail @shareable { x: Int y: Int } type Summary @shareable { total: Int }'),
 service('b',vel(['shareable']) + 'type Query { other: Int } type Detail @shareable { x: Int } type Summary @shareable { total: Int }')]);
emitObservation(JSON.stringify({schema:!!r.schema, sdl:!!r.supergraphSdl, errors:r.errors,
 hints:r.hints.map(h => ({code:h.definition.code, coordinate:h.coordinate})), fields:r.schema.type('Detail').fields().map(f => f.name)}));
''')
    assert r['schema'] and r['sdl'] and not r.get('errors')
    assert {'code': 'INCONSISTENT_OBJECT_VALUE_TYPE_FIELD', 'coordinate': 'Detail'} in r['hints']
    # The hint identifies the inconsistent object, not every shared object.
    assert {'code': 'INCONSISTENT_OBJECT_VALUE_TYPE_FIELD', 'coordinate': 'Summary'} not in r['hints']
    assert set(r['fields']) == {'x', 'y'}


def test_entity_requirements_provisions_and_sharing_execute():
    r = f02_observe('''
const { buildSubgraphSchema } = require('./subgraph-js/dist');
const { OrivaneGateway, LocalGraphQLDataSource } = require('./gateway-js/dist');
const defs = [
 service('catalog',vel(['key','shareable','external','provides']) + `
 type Query { item: Item featured: Item @provides(fields:"label") }
 type Item @key(fields:"sku") { sku: ID! weight: Int label: String @external common: String @shareable }`),
 service('shipping',vel(['key','external','requires','shareable']) + `
 type Item @key(fields:"sku") { sku: ID! weight: Int @external cost: Int @requires(fields:"weight") common: String @shareable }`),
 service('labels',vel(['key','shareable']) + 'type Item @key(fields:"sku") { sku: ID! label: String @shareable }')];
const r = good(defs);
const refs=[], requests=[];
const resolvers = {
 catalog:{Query:{item:()=>({sku:'A9',weight:6,common:'shared'}),featured:()=>({sku:'B2',weight:3,label:'provided',common:'shared'})}},
 shipping:{Item:{__resolveReference:r=>{refs.push(r); return r},cost:r=>r.weight*4,common:()=> 'shared'}},
 labels:{Item:{__resolveReference:r=>({...r,label:r.sku === 'B2' ? 'provided' : 'owned'})}}
};
const sources=Object.fromEntries(defs.map(d=>[d.name,new LocalGraphQLDataSource(buildSubgraphSchema({typeDefs:d.typeDefs,resolvers:resolvers[d.name]}))]));
const gateway = new OrivaneGateway({supergraphSdl:r.supergraphSdl,serviceHealthCheck:false,buildService:({name})=>({process:async options=>{
 requests.push({name,query:options.request.query,variables:options.request.variables}); return sources[name].process(options);
}}), logger:{debug(){},info(){},warn(){},error(){}}});
try {
 const {executor}=await gateway.load();
 const source='{ item { cost common label } featured { label } }';
 const response=await executor({document:parse(source),source,request:{variables:{}},queryHash:'composition',context:{},cache:{},
   logger:{debug(){},info(){},warn(){},error(){}}});
 emitObservation(JSON.stringify({response,refs,requests}));
} finally {await gateway.stop()}
''')
    assert not r['response'].get('errors')
    assert r['response']['data'] == {'item': {'cost': 24, 'common': 'shared', 'label': 'owned'}, 'featured': {'label': 'provided'}}
    assert any(ref.get('__typename') == 'Item' and ref.get('sku') == 'A9' and ref.get('weight') == 6 for ref in r['refs'])
    label_reps = [rep for req in r['requests'] if req['name'] == 'labels' for rep in req['variables']['representations']]
    assert any(rep.get('__typename') == 'Item' and rep.get('sku') == 'A9' for rep in label_reps)


def test_extended_directive_metadata_survives_composition():
    r = f02_observe('''
const r = good([
 service('old',vel(['key']) + 'type Query { legacy: Item } type Item @key(fields:"id") { id: ID! value: String }'),
 service('new',vel(['key','override','inaccessible','composeDirective','authenticated','requiresScopes','policy','context','fromContext','cacheTag']) + `
 extend schema @link(url:"https://specs.orivane.dev/audit/v1.0", import:["@audit"]) @composeDirective(name:"@audit")
 directive @audit(label:String!) on FIELD_DEFINITION
 type Query { item: Item @cacheTag(format:"items") hidden: Hidden @inaccessible }
 type Item @key(fields:"id") @context(name:"viewer") {
   id: ID!
   secret: String @inaccessible
   locale: String
   value: String @override(from:"old") @audit(label:"reviewed")
   protected: String @authenticated @requiresScopes(scopes:[["read","export"],["admin"]]) @policy(policies:[["staff"],["trusted","active"]])
   child: Child
 }
 type Hidden @inaccessible { value: String }
 type Child @key(fields:"id") { id: ID! greeting(locale:String @fromContext(field:"$viewer { locale }")):String }
 `)
]);
const c = good([service('http',vel(['key']) + `
 extend schema @link(url:"https://specs.orivane.dev/connect/v0.1",import:["@connect","@source"])
 @source(name:"store",http:{baseURL:"http://store"})
 type Query { records:[Record!]! @connect(source:"store",http:{GET:"/records"},selection:"id title") }
 type Record @key(fields:"id") { id:ID! title:String }
`)]);
const replacement = good([
 service('old',vel(['key']) + 'type Query { legacy:Item } type Item @key(fields:"id") { id:ID! value:String }'),
 service('new',vel(['key','override']) + 'type Item @key(fields:"id") { id:ID! value:String @override(from:"old") }')
]);
const api=r.schema.toAPISchema();
emitObservation(JSON.stringify({
 apiFields:api.type('Item').fields().map(f=>f.name), hiddenType:!!api.type('Hidden'), hiddenField:!!api.schemaDefinition.root('query').type.field('hidden'),
 value:directives(r.supergraphSdl,'Item','value'),
 auth:directives(r.supergraphSdl,'Item','protected'),
 context:directives(r.supergraphSdl,'Item'),
 argument:directives(r.supergraphSdl,'Child','greeting').filter(d=>d.name==='join__field').flatMap(d=>(d.args.contextArguments || []).map(a=>{
 const fields=[]; visit(parse(a.selection),{Field(n){fields.push(n.name.value)}}); return {...a,fields};
 })),
 cache:directives(r.supergraphSdl,'Query','item'),
 connector:directives(c.supergraphSdl,'Query','records'),
 source:parse(c.supergraphSdl).definitions.filter(d=>['SchemaDefinition','SchemaExtension'].includes(d.kind))
   .flatMap(d=>d.directives || []).map(d=>({name:d.name.value,args:Object.fromEntries(d.arguments.map(a=>[a.name.value,valueFromASTUntyped(a.value)]))})),
 replacement:plan(replacement,'{ legacy { value } }')
}));
''')
    assert 'secret' not in r['apiFields']
    assert not r['hiddenType'] and not r['hiddenField']
    assert {'id', 'value', 'protected', 'locale', 'child'} <= set(r['apiFields'])
    assert {'name': 'audit', 'args': {'label': 'reviewed'}} in r['value']
    assert any(d['name'] == 'join__field' and d['args'].get('override') == 'old' for d in r['value'])
    assert any(f['serviceName'] == 'new' for f in plan_nodes(r['replacement'], 'Fetch'))
    assert {'name': 'authenticated', 'args': {}} in r['auth']
    # Alternatives and their required members carry meaning; their display
    # order does not. Preserve grouping without pinning an incidental order.
    assert any({frozenset(group) for group in d['args']['scopes']} == {
        frozenset({'read', 'export'}), frozenset({'admin'})}
        for d in r['auth'] if d['name'] == 'requiresScopes')
    assert any({frozenset(group) for group in d['args']['policies']} == {
        frozenset({'staff'}), frozenset({'trusted', 'active'})}
        for d in r['auth'] if d['name'] == 'policy')
    assert any(d['name'] == 'context' and d['args']['name'] == 'new__viewer' for d in r['context'])
    assert any(a['name'] == 'locale' and a['fields'] == ['locale'] and a['type'] == 'String' and a['context'] == 'new__viewer' for a in r['argument'])
    assert any(d['name'] == 'join__directive' and d['args']['name'] == 'velunex__cacheTag' and d['args']['args'] == {'format': 'items'} for d in r['cache'])
    assert any(d['name'] == 'join__directive' and d['args']['name'] == 'connect' and d['args']['args'] == {'source': 'store', 'http': {'GET': '/records'}, 'selection': 'id title'} for d in r['connector'])
    assert any(d['name'] == 'join__directive' and d['args']['name'] == 'source' and d['args']['args'] == {'name': 'store', 'http': {'baseURL': 'http://store'}} for d in r['source'])


def test_invalid_directive_uses_are_rejected():
    r = f02_observe('''
emitObservation(JSON.stringify([
 failure([service('bad',vel(['key']) + 'type Query { x:Int @key(fields:"x") }')]),
 failure([service('bad',vel(['key']) + 'type Query { item:Item } type Item @key(fields:42) { id:ID! }')]),
 failure([service('a',vel(['key']) + 'type Query { item:Item } type Item @key(fields:"id") { id:ID! value:String }'),
          service('b',vel(['key']) + 'type Item @key(fields:"id") { id:ID! value:String }')])
]));
''')
    for outcome in r:
        assert not outcome['schema'] and not outcome['sdl']
        assert outcome['errors']
    assert any(e['code'] == 'INVALID_GRAPHQL' and diagnostic_mentions(e['message'], 'key') for e in r[0]['errors'])
    assert any(e['code'] == 'KEY_INVALID_FIELDS_TYPE' and diagnostic_mentions(e['message'], 'Item') for e in r[1]['errors'])
    assert any(e['code'] == 'INVALID_FIELD_SHARING' and diagnostic_mentions(e['message'], 'Item', 'value') for e in r[2]['errors'])
