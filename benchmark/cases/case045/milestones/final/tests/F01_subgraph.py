# feature: F01
import json
import secrets

from _helpers import build_subgraph


def observe(body):
    return build_subgraph(["node"], """
const { buildSubgraphSchema } = require('./subgraph-js/dist');
const { parse, graphql } = require('graphql');
(async () => {
""" + body + """
})().catch(e => { console.error(e); process.exit(1); });
""")


def test_multiple_modules_execute():
    result = observe("""
const schema = buildSubgraphSchema([
  { typeDefs: parse('type Query { book: Book } type Book @key(fields: "id") { id: ID! title: String }'),
    resolvers: { Query: { book: () => ({ id: 'b1', title: 'Atlas' }) } } },
  { typeDefs: parse('extend type Query { count(base:Int = 7): Int }'), resolvers: { Query: { count: (_, {base}) => base } } }
]);
const response = await graphql({schema, source: '{ book { id title } count _service { sdl } }'});
// Read the description as SDL: type extensions are merged with their base type.
const varied = await graphql({schema, source:'query($n:Int!){ renamed:count(base:$n) book { ...T } } fragment T on Book { title }', variableValues:{n:19}});
const doc = response.data ? parse(response.data._service.sdl) : {definitions: []};
const fields = name => doc.definitions.filter(d => d.name && d.name.value === name)
  .flatMap(d => (d.fields || []).map(f => f.name.value));
const keys = doc.definitions.filter(d => d.name && d.name.value === 'Book')
  .flatMap(d => d.directives || []).filter(d => d.name.value === 'key');
emitObservation(JSON.stringify({response, varied, query: fields('Query'), book: fields('Book'),
  keys: keys.map(key => parse('{ ' + key.arguments.find(a => a.name.value === 'fields').value.value + ' }')
    .definitions[0].selectionSet.selections.map(f => f.name.value))}));
""")
    response = result["response"]
    assert not response.get("errors")
    assert response["data"]["book"] == {"id": "b1", "title": "Atlas"}
    assert response["data"]["count"] == 7
    assert result["varied"] == {"data": {"renamed": 19, "book": {"title": "Atlas"}}}
    # The service description covers every module, not only the first one.
    assert {"book", "count"} <= set(result["query"])
    assert {"id", "title"} <= set(result["book"])
    assert ["id"] in result["keys"]


def test_invalid_definitions_are_refused():
    result = observe("""
// Every input parses, so a refusal can only come from subgraph construction.
const inputs = [
  'type Query { p: Product } type Product @key(fields: "id") { id: ID! }',
  'type Query { broken: Missing }',
  'type Query { p: Product } type Product @key { id: ID! }',
  'type Query { p: Product } type Product @key(fields: "id") { id: ID! w: Int @external c: Int @requires }'
].map(s => parse(s));
const failures = inputs.map(d => { try { buildSubgraphSchema(d); return false; } catch (e) { return true; } });
emitObservation(JSON.stringify(failures));
""")
    assert result == [False, True, True, True]


def test_service_description_preserves_schema():
    result = observe("""
const schema = buildSubgraphSchema(parse(`
 type Query { product(id:ID!, filter:Filter = {status:ACTIVE}): Product }
 input Filter { status:State! }
 enum State { ACTIVE RETIRED }
 type Product @key(fields: "id") { id: ID! name: String }
`));
const response = await graphql({schema, source: '{ _service { sdl } }'});
if (response.errors) throw response.errors[0];
const doc = parse(response.data._service.sdl);
const products = doc.definitions.filter(d => d.name && d.name.value === 'Product');
const query = doc.definitions.find(d => d.name && d.name.value === 'Query' && d.fields.some(f => f.name.value === 'product'));
const keys = products.flatMap(d => d.directives || []).filter(d => d.name.value === 'key');
const { composeServices } = require('./composition-js/dist');
const composed = composeServices([{name: 'catalog', typeDefs: doc}]);
const restored = buildSubgraphSchema({typeDefs:doc,resolvers:{Query:{
 product:(_, {id,filter}) => ({id,name:filter.status})
}}});
const reexecuted=[];
for (const [source,variables] of [
 ['{ product(id:"roundtrip"){ id name } }',{}],
 ['query($filter:Filter!){ product(id:"chosen",filter:$filter){id name} }',{filter:{status:'RETIRED'}}]
]) reexecuted.push(await graphql({schema:restored,source,variableValues:variables}));
emitObservation(JSON.stringify({fields: products.flatMap(d => (d.fields || []).map(f => f.name.value)), query: !!query,
  keys: keys.map(key => parse('{ ' + key.arguments.find(a => a.name.value === 'fields').value.value + ' }')
    .definitions[0].selectionSet.selections.map(f => f.name.value)),
  signature: {result:String(restored.getQueryType().getFields().product.type),
    args:Object.fromEntries(restored.getQueryType().getFields().product.args.map(a=>[a.name,String(a.type)])),
    id:String(restored.getType('Product').getFields().id.type)},
  composed: !!composed.supergraphSdl, errors: composed.errors,reexecuted}));
""")
    assert set(result["fields"]) >= {"id", "name"}
    assert result["query"]
    assert ["id"] in result["keys"]
    assert result["composed"] and not result.get("errors")
    # FP-01.03: the complete description preserves public type signatures.
    assert result['signature'] == {'result':'Product', 'args':{'id':'ID!', 'filter':'Filter'}, 'id':'ID!'}
    assert result['reexecuted'] == [
        {'data': {'product': {'id': 'roundtrip', 'name': 'ACTIVE'}}},
        {'data': {'product': {'id': 'chosen', 'name': 'RETIRED'}}},
    ]


def test_entities_preserve_order_and_nulls():
    token = secrets.token_hex(6)
    result = observe("const token = " + json.dumps(token) + ";\n" + """
const schema = buildSubgraphSchema({typeDefs: parse(`
 type Query { available: Boolean }
 type Book @key(fields: "id") { id: ID! title: String }
 type Author @key(fields: "code") { code: ID! name: String }
`), resolvers: {
 Book: { __resolveReference: async r => {
   // Complete in a different order from the representations.
   await new Promise(resolve => setTimeout(resolve, r.id.endsWith('1') ? 15 : 1));
   return r.id === 'missing' ? null : ({ id: r.id, title: 'Book ' + r.id });
 } },
 Author: { __resolveReference: async r => ({ code: r.code, name: 'Author ' + r.code }) }
}});
const source = `query($reps: [_Any!]!) { _entities(representations: $reps) { __typename ... on Book { id title } ... on Author { code name } } }`;
const reps = [{__typename:'Author',code:token}, {__typename:'Book',id:token+'1'}, {__typename:'Book',id:'missing'}, {__typename:'Book',id:token+'2'}];
const run = reps => graphql({schema, source, variableValues:{reps}});
emitObservation(JSON.stringify([await run(reps), await run([]), await run(reps.slice().reverse())]));
""")
    expected = [
        {"__typename": "Author", "code": token, "name": "Author " + token},
        {"__typename": "Book", "id": token + '1', "title": 'Book ' + token + '1'},
        None,
        {"__typename": "Book", "id": token + '2', "title": 'Book ' + token + '2'},
    ]
    assert len(result) == 3
    for response, entities in zip(result, [expected, [], expected[::-1]]):
        assert not response.get('errors')
        assert response['data']['_entities'] == entities


def test_unknown_entity_type_is_rejected():
    result = observe("""
const schema = buildSubgraphSchema(parse('type Query { x: Int } type Book @key(fields: "id") { id: ID! title:String }'));
const source = `query($reps: [_Any!]!) { _entities(representations: $reps) { __typename ... on Book { id title } } }`;
const run = reps => graphql({schema, source, variableValues:{reps}});
emitObservation(JSON.stringify({valid: await run([{__typename:'Book',id:'1',title:'From representation'}]), invalid: await run([{__typename:'Unknown',id:'1'}])}));
""")
    assert result["valid"]["data"]["_entities"] == [{"__typename": "Book", "id": "1", "title": "From representation"}]
    assert not result["valid"].get("errors")
    assert result["invalid"].get("errors")
