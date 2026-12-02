# feature: F03
from _helpers import build_query_plan, plan_nodes
from F02_helpers import F02_PREAMBLE


F03_PREAMBLE = F02_PREAMBLE + r'''
function makePlan(services, source, config = {}, options = {}) {
  const sg = Supergraph.build(good(services).supergraphSdl);
  return new QueryPlanner(sg, config).buildQueryPlan(
    operationFromDocument(sg.apiSchema(), parse(source)), options);
}
function inspectPlan(p) {
  // Parsed-document annotations belong to the observation, not the product.
  p = JSON.parse(JSON.stringify(p));
  function walk(n) {
    if (!n || typeof n !== 'object') return;
    if (n.kind === 'Fetch') n.document = parse(n.operation);
    for (const [key, v] of Object.entries(n)) {
      if (key === 'document') continue;
      if (Array.isArray(v)) v.forEach(walk); else walk(v);
    }
  }
  walk(p);
  return p;
}
async function executeLocalPlan(plan, schema, rootValue, variables) {
  const {execute,validate} = require('graphql');
  function merge(a, b) {
    if (Array.isArray(b)) return b.map((v, i) => merge((a || [])[i], v));
    if (b && typeof b === 'object') {
      const result = {...(a || {})};
      for (const [key, value] of Object.entries(b)) result[key] = merge(result[key], value);
      return result;
    }
    return b;
  }
  async function run(node) {
    if (!node) return {};
    if (node.kind === 'Fetch') {
      const document = parse(node.operation);
      // FP-03.01: each sub-operation must be usable by a validating endpoint.
      const diagnostics = validate(schema, document);
      if (diagnostics.length) throw new Error(diagnostics.map(String).join('\n'));
      const operation = document.definitions.find(d => d.kind === 'OperationDefinition');
      const usages = node.variableUsages ?? (operation.variableDefinitions || []).map(d => d.variable.name.value);
      const variableValues = Object.fromEntries(usages
        .filter(name => Object.hasOwn(variables, name)).map(name => [name, variables[name]]));
      const result = await execute({schema, document, rootValue, variableValues});
      if (result.errors) throw new Error(result.errors.map(String).join('\n'));
      return result.data;
    }
    if (node.kind === 'Sequence' || node.kind === 'Parallel') {
      let data = {};
      for (const child of node.nodes) data = merge(data, await run(child));
      return data;
    }
    if (node.kind === 'Condition') return run(variables[node.condition] ? node.ifClause : node.elseClause);
    throw new Error('Unsupported local plan node: ' + node.kind);
  }
  return {data:await run(plan.node)};
}
// Execute the public plan shell against real local GraphQL subgraphs. Use the
// plan's response paths: scanning every typed object would conceal wrong paths.
function mergePlanData(a, b) {
  if (Array.isArray(b)) {
    const result = Array.isArray(a) ? a.slice() : [];
    b.forEach((v, i) => {result[i] = mergePlanData(result[i], v);});
    return result;
  }
  if (b && typeof b === 'object') {
    const result = {...(a || {})};
    for (const [key, value] of Object.entries(b)) result[key] = mergePlanData(result[key], value);
    return result;
  }
  return b;
}
async function executeDistributedPlan(plan, schemas, variables = {}) {
  const {execute, validate} = require('graphql');
  const completed = new Map(), pending = [], patches = [];
  function selected(value, selections) {
    const result = {};
    for (const selection of selections) {
      if (selection.kind === 'InlineFragment') {
        if (!selection.typeCondition || selection.typeCondition === value.__typename)
          Object.assign(result, selected(value, selection.selections));
      } else if (selection.kind === 'Field') {
        const name = selection.alias || selection.name;
        if (!Object.hasOwn(value, name)) throw new Error('Missing representation input: ' + name);
        result[name] = selection.selections ? selected(value[name], selection.selections) : value[name];
      } else throw new Error('Unsupported representation selection: ' + selection.kind);
    }
    return result;
  }
  function entitiesAtPath(value, remaining, path = []) {
    if (value == null) return [];
    if (!remaining.length) return [{value, path}];
    const [key, ...rest] = remaining;
    if (key === '@') {
      if (!Array.isArray(value)) throw new Error('List path applied to non-list');
      return value.flatMap((child, i) => entitiesAtPath(child, rest, [...path, i]));
    }
    return entitiesAtPath(value[key], rest, [...path, key]);
  }
  function atPath(path, value) {
    if (!path.length) return value;
    if (typeof path[0] === 'number') {
      const result = [];
      result[path[0]] = atPath(path.slice(1), value);
      return result;
    }
    return {[path[0]]:atPath(path.slice(1), value)};
  }
  async function run(node, input, responsePath = []) {
    if (!node) return input;
    switch (node.kind) {
      // Resolve one supplied subscription event, then apply the event's
      // downstream entity work. Stream scheduling belongs to the caller.
      case 'Subscription': return run(node.rest, await run(node.primary, input), responsePath);
      case 'Sequence': {
        let data = input;
        for (const child of node.nodes) data = await run(child, data, responsePath);
        return data;
      }
      case 'Parallel': {
        // Each sibling sees only the data available before the parallel group.
        const branches = await Promise.all(node.nodes.map(child => run(child, input, responsePath)));
        return branches.reduce(mergePlanData, input);
      }
      case 'Flatten': return run(node.node, input, [...responsePath, ...node.path]);
      case 'Condition':
        return run(variables[node.condition] ? node.ifClause : node.elseClause, input, responsePath);
      case 'Defer':
        for (const block of node.deferred) pending.push({block, input, responsePath});
        return run(node.primary.node, input, responsePath);
      case 'Fetch': {
        const schema = schemas[node.serviceName];
        if (!schema) throw new Error('Unknown subgraph: ' + node.serviceName);
        const document = parse(node.operation);
        const errors = validate(schema, document);
        if (errors.length) throw new Error(errors.map(String).join('\n'));
        const operation = document.definitions.find(d => d.kind === 'OperationDefinition');
        const usages = node.variableUsages ?? (operation.variableDefinitions || []).map(d => d.variable.name.value);
        const variableValues = Object.fromEntries(usages
          .filter(name => Object.hasOwn(variables, name)).map(name => [name, variables[name]]));
        function rootFields(selectionSet, enabled = true) {
          return selectionSet.selections.flatMap(selection => {
            const active = enabled && !(selection.directives || []).some(d =>
              (d.name.value === 'skip' && valueFromASTUntyped(d.arguments[0].value, variables)) ||
              (d.name.value === 'include' && !valueFromASTUntyped(d.arguments[0].value, variables)));
            if (selection.kind === 'Field') return [{field:selection, active}];
            const nested = selection.kind === 'FragmentSpread'
              ? document.definitions.find(d => d.kind === 'FragmentDefinition' && d.name.value === selection.name.value)
              : selection;
            return rootFields(nested.selectionSet, active);
          });
        }
        const entity = rootFields(operation.selectionSet).find(({field}) => field.name.value === '_entities');
        const entityField = entity && entity.field;
        let targets = [];
        if (entityField) {
          const typeNames = (node.requires || []).filter(s => s.kind === 'InlineFragment' && s.typeCondition)
            .map(s => s.typeCondition);
          targets = entity.active ? entitiesAtPath(input, responsePath).filter(({value}) => !typeNames.length || typeNames.includes(value.__typename)) : [];
          const argument = entityField.arguments.find(a => a.name.value === 'representations');
          if (!argument || argument.value.kind !== 'Variable') throw new Error('Missing representations variable');
          variableValues[argument.value.name.value] = targets.map(({value}) => selected(value, node.requires || []));

        }
        const response = await execute({schema, document, variableValues});
        if (response.errors) throw new Error(response.errors.map(String).join('\n'));
        let output = {...response.data};
        if (entityField) {
          const key = entityField.alias ? entityField.alias.value : entityField.name.value;
          const values = output[key];
          delete output[key];
          if (values) {
            if (values.length !== targets.length) throw new Error('Entity response cardinality mismatch');
            values.forEach((value, i) => {output = mergePlanData(output, atPath(targets[i].path, value));});
          }
        }
        const data = mergePlanData(input, output);
        if (node.id !== undefined) {
          if (completed.has(node.id)) throw new Error('Duplicate fetch id: ' + node.id);
          completed.set(node.id, data);
        }
        return data;
      }
      default: throw new Error('Unsupported distributed plan node: ' + node.kind);
    }
  }
  const initial = await run(plan.node, {});
  let final = initial;
  while (pending.length) {
    const index = pending.findIndex(({block}) => block.depends.every(d => completed.has(d.id)));
    if (index < 0) throw new Error('Unresolved deferred dependencies');
    const {block, input, responsePath} = pending.splice(index, 1)[0];
    // Only declared dependencies and their causal ancestors are available.
    // Reading the whole primary result here would hide missing dependencies.
    const available = block.depends.reduce((data, d) => mergePlanData(data, completed.get(d.id)), input);
    // A block without work can publish data fetched eagerly by the primary.
    // It introduces no entity fetch whose prerequisites need scheduling.
    const patch = block.node ? await run(block.node, available, responsePath) : mergePlanData(final, available);
    patches.push(patch);
    final = mergePlanData(final, patch);
  }
  return {initial, patches, final};
}

function planResponsePortions(plan, execution, source) {
  function leaves(document, path = [], entity = false) {
    const definitions = document.definitions;
    const operation = definitions.find(d => d.kind === 'OperationDefinition');
    function walk(set, prefix) {
      return set.selections.flatMap(s => {
        if (s.kind === 'FragmentSpread') return walk(definitions.find(d => d.name?.value === s.name.value).selectionSet, prefix);
        if (s.kind === 'InlineFragment') return walk(s.selectionSet, prefix);
        const next = entity && s.name.value === '_entities' ? prefix : [...prefix, s.alias?.value || s.name.value];
        return s.selectionSet ? walk(s.selectionSet, next) : [next];
      });
    }
    return walk(operation.selectionSet, path);
  }
  const requested = new Set(leaves(parse(source)).map(p => JSON.stringify(p)));
  function work(node, path) {
    if (!node) return [];
    if (node.kind === 'Fetch') return leaves(parse(node.operation), path, true);
    if (node.kind === 'Flatten') return work(node.node, [...path, ...node.path]);
    if (node.kind === 'Sequence' || node.kind === 'Parallel') return node.nodes.flatMap(n => work(n, path));
    if (node.kind === 'Defer') return work(node.primary.node, path);
    throw new Error('Ambiguous response work: ' + node.kind);
  }
  function portionLeaves(portion, path) {
    const location = path.filter(p => !p.startsWith('...'));
    const selected = portion.subselection === undefined
      ? work(portion.node, []) : leaves(parse(portion.subselection), location);
    return selected.filter(p => requested.has(JSON.stringify(p)));
  }
  function project(portion, path, data, explicitPaths) {
    const paths = explicitPaths || portionLeaves(portion, path);
    if (!paths.length) throw new Error('Plan does not identify response portion');
    let result = {};
    for (const path of paths) {
      let value = data;
      for (const key of path) {
        if (value == null || !Object.hasOwn(value, key)) throw new Error('Missing portion data: ' + path.join('.'));
        value = value[key];
      }
      for (const key of path.slice().reverse()) value = {[key]:value};
      result = mergePlanData(result, value);
    }
    return result;
  }
  const partitions=[];
  function find(node) {
    if (!node || typeof node !== 'object') return;
    if (node.kind === 'Defer') partitions.push(node);
    for (const value of Object.values(node)) {if(Array.isArray(value)) value.forEach(find);else find(value);}
  }
  find(plan.node);
  if (partitions.length !== 1) throw new Error('Ambiguous response partition');
  const defer=partitions[0];
  const deferredPaths=defer.deferred.map(block=>portionLeaves(block,block.queryPath));
  if (deferredPaths.some(paths=>!paths.length)) throw new Error('Plan does not identify deferred portion');
  // When only the later portions are explicit, the request's remaining leaves
  // are initial. This uses the plan's partition, never an expected answer.
  const later=new Set(deferredPaths.flat().map(path=>JSON.stringify(path)));
  const initialPaths=defer.primary.subselection === undefined
    ? [...requested].filter(path=>!later.has(path)).map(path=>JSON.parse(path))
    : portionLeaves(defer.primary,[]);
  return {initial:project(defer.primary, [], execution.initial,initialPaths),
    patches:defer.deferred.map((block,i) => project(block,block.queryPath,execution.patches[i],deferredPaths[i]))};
}

function handoffSchemas(services) {
  const {buildSubgraphSchema} = require('./subgraph-js/dist');
  const item = {__typename:'Item',sku:'parcel-8',title:'Field guide',weight:7};
  const records = new Map([[item.sku,item]]);
  const resolvers = {
    catalog:{Query:{item:() => item},Item:{__resolveReference:representation => {
      const record = records.get(representation.sku);
      if (!record) throw new Error('Unknown catalog entity: ' + representation.sku);
      return record;
    }}},
    shipping:{Item:{__resolveReference:representation => {
      if (representation.__typename !== 'Item' || representation.sku !== 'parcel-8' || !Number.isInteger(representation.weight))
        throw new Error('Incomplete shipping representation: ' + JSON.stringify(representation));
      return representation;
    },cost:item => item.weight * 3}},
    labels:{Item:{__resolveReference:representation => representation,label:() => 'Fragile'}},
    weather:{Query:{temperature:() => 18}}
  };
  return Object.fromEntries(services.map(s => [s.name,buildSubgraphSchema({typeDefs:s.typeDefs,resolvers:resolvers[s.name]})]));
}
async function projectPlanData(services, source, data, variables = {}) {
  const {execute} = require('graphql');
  const schema = Supergraph.build(good(services).supergraphSdl).apiSchema().toGraphQLJSSchema();
  // These are already response objects, keyed by response name (including
  // aliases), rather than application objects keyed by schema field name.
  const response = await execute({schema,document:parse(source),rootValue:data,variableValues:variables,
    fieldResolver:(value, _args, _context, info) => value?.[info.path.key]});
  if (response.errors) throw new Error(response.errors.map(String).join('\n'));
  return response.data;
}
const handoffServices = () => [
 service('catalog',vel(['key','external','provides']) + `
 type Query { item: Item featured: Item @provides(fields:"label") }
 type Item @key(fields:"sku") { sku:ID! title:String weight:Int label:String @external }`),
 service('shipping',vel(['key','external','requires']) + `
 type Item @key(fields:"sku") { sku:ID! weight:Int @external cost:Int @requires(fields:"weight") }`),
 service('labels',vel(['key','shareable']) + 'type Item @key(fields:"sku") { sku:ID! label:String @shareable }'),
 service('weather','type Query { temperature: Int }')
];
'''


def f03_observe(body, *, timeout=30):
    return build_query_plan(
        ['node'], F03_PREAMBLE + '\n(async () => {\n' + body
        + '\n})().catch(e => {console.error(e); process.exit(1)});', timeout=timeout)


def f03_fields(fetch):
    return plan_nodes(fetch['document'], 'Field')


def f03_field_names(fetch):
    return {f['name']['value'] for f in f03_fields(fetch)}


def f03_fetches(plan, service):
    return [f for f in plan_nodes(plan, 'Fetch') if f['serviceName'] == service]
