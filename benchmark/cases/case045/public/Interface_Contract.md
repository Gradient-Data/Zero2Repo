# Interface Contract

Use Node.js CommonJS `require` from the project root. The relative module paths and exports are:

| Import path | Exports |
| --- | --- |
| `./subgraph-js/dist` | `buildSubgraphSchema` |
| `./composition-js/dist` | `composeServices` |
| `./internals-js/dist` | `Supergraph`, `operationFromDocument` |
| `./query-planner-js/dist` | `QueryPlanner`, `prettyFormatQueryPlan` |
| `./gateway-js/dist` | `OrivaneGateway`, `LocalGraphQLDataSource`, `RemoteGraphQLDataSource`, `IntrospectAndCompose` |

The `graphql` package supplies the GraphQL document, execution, validation and schema interfaces used at these boundaries. Request headers use `Headers` from `node-fetch`.

## `buildSubgraphSchema`

`buildSubgraphSchema(document)` accepts a GraphQL `DocumentNode`. `buildSubgraphSchema({typeDefs, resolvers})` accepts a module whose `typeDefs` is a `DocumentNode` and whose optional `resolvers` is a map from type names to field-resolver maps. `buildSubgraphSchema(modules)` also accepts an array of those modules. The return value is an executable GraphQL schema compatible with `graphql`.

Field resolvers are callable as `(source, args, context)` and return the field value or a promise of that value. An entity resolver is supplied as `resolvers[<type-name>].__resolveReference`; its first argument is a representation object containing `__typename: string` and application-defined identity and prerequisite fields. Its result is an entity object or `null`, directly or through a promise.

The schema's service-description selection is `_service { sdl }`; the result is available at `data._service.sdl` as GraphQL SDL text. Entity selection uses `_entities(representations: <representation-list>)`, with the variable type `[_Any!]!`. Its result is available at `data._entities` as an array of selected entity objects or `null` entries. `__typename` is a selectable type-name field.

A construction refusal throws. A refusal during GraphQL execution is carried by the execution result's `errors` array.

## `composeServices`

`composeServices(services)` accepts an array of `{name: string, typeDefs: DocumentNode, url?: string}` objects.

A successful return has `schema: Schema`, `supergraphSdl: string` containing GraphQL SDL, and `hints: Array<{definition: {code: string}, coordinate?: string}>`. `coordinate` identifies the affected schema element. `errors` is absent or `undefined`. A failure return has `errors: GraphQLError[]`; `schema` and `supergraphSdl` are absent or `undefined`.

Each failure exposes `extensions.code: string` and `message: string`. The message carries the identity of the offending definition, declaration or unsatisfied operation. Structured code spellings and their diagnostic categories are:

| Code | Category |
| --- | --- |
| `FIELD_TYPE_MISMATCH` | Conflicting field types |
| `KEY_INVALID_FIELDS` | Invalid key field selection |
| `SATISFIABILITY_ERROR` | Unsatisfied operation |
| `INVALID_GRAPHQL` | Invalid GraphQL declaration |
| `KEY_INVALID_FIELDS_TYPE` | Invalid key field-selection argument type |
| `INVALID_FIELD_SHARING` | Invalid field sharing |

The hint code `INCONSISTENT_OBJECT_VALUE_TYPE_FIELD` identifies an object-field-presence inconsistency.
For this hint, `coordinate` is present and is the affected object type's name.

### Schema document notation

The `typeDefs` documents use GraphQL SDL. Feature imports use `@link(url: <feature-URL-string>, import: [<import-name-string>])`; directive import names include their leading `@`. The velunex URL has the form `https://specs.orivane.dev/velunex/v<version>`.

The declaration spellings used at this boundary are `@key(fields: <selection-string>)`, `@external`, `@requires(fields: <selection-string>)`, `@provides(fields: <selection-string>)`, `@shareable`, `@inaccessible`, `@override(from: <subgraph-name-string>)`, and `@composeDirective(name: <directive-name-string>)`. Authorization notation is `@authenticated`, `@requiresScopes(scopes: <string[][]>)`, and `@policy(policies: <string[][]>)`. Context notation is `@context(name: <context-name-string>)` and `@fromContext(field: <context-selection-string>)`. Cache tags use `@cacheTag(format: <string>)`. Connector notation is `@source(name: <string>, http: {baseURL: <URL-string>})` and `@connect(source: <string>, http: {GET: <path-string>}, selection: <selection-string>)`. Custom directive names and argument names are supplied by the caller's directive declarations.

Connector declarations are imported from `https://specs.orivane.dev/connect/v0.1`; `@source` annotates a schema or schema extension, and `@connect` annotates a field definition.

### Returned schema document

`supergraphSdl` is parseable GraphQL SDL. Its subgraph identities are enum values in `join__Graph`, annotated with `@join__graph(name: <subgraph-name-string>)`.

Field metadata uses `@join__field`, including `override: <subgraph-name-string>`, and `contextArguments: [{context: <context-identity-string>, name: <argument-name-string>, type: <GraphQL-type-string>, selection: <GraphQL-selection-document-string>}]`. Context identities have the name form `<subgraph-name>__<context-name>` and appear in `@context(name: <context-identity-string>)`.

Authorization directives retain the spellings `authenticated`, `requiresScopes` with `scopes: string[][]`, and `policy` with `policies: string[][]`. Custom directive uses have caller-declared names and argument objects. Directive metadata attached to fields or the schema uses `@join__directive(name: <directive-name-string>, args: <argument-object>)`. The metadata names read at this boundary are `velunex__cacheTag`, `connect`, and `source`; their argument-object shapes are the corresponding cache-tag and connector declaration shapes above.

## `Supergraph`

`Supergraph.build(supergraphSdl)` accepts a supergraph SDL string and returns a `Supergraph` object. `supergraph.apiSchema()` returns a `Schema` object.

## `Schema`

The schema objects returned by composition and `Supergraph.apiSchema()` expose:

- `schema.schemaDefinition.root('query').type`: the query-root type.
- `schema.type(name: string)`: a named type object, or `undefined` when absent.
- `type.fields()`: an array of field definitions with `name: string`.
- `type.field(name: string)`: a field definition, or `undefined` when absent.
- `schema.toAPISchema()`: a `Schema` representing the API.
- `schema.toGraphQLJSSchema()`: a schema compatible with the `graphql` package.

## `operationFromDocument`

`operationFromDocument(schema, document)` accepts a `Schema` and a GraphQL `DocumentNode`. It returns an operation object accepted by `QueryPlanner.buildQueryPlan`. An operation refusal throws.

## `QueryPlanner`

Construct with `new QueryPlanner(supergraph)` or `new QueryPlanner(supergraph, config)`, where `supergraph` is a `Supergraph`.

The configuration fields used at this boundary are `incrementalDelivery: {enableDefer: boolean}` and `debug: {bypassPlannerForSingleSubgraph: boolean}`.

`planner.buildQueryPlan(operation)` or `planner.buildQueryPlan(operation, options)` returns a `QueryPlan` object. `operation` is the object returned by `operationFromDocument`. The per-call options are `recursiveSelectionsLimitDisabled?: boolean` and `nonLocalSelectionsLimitDisabled?: boolean`. A planning refusal throws.

## `QueryPlan`

A plan is a JavaScript object with `kind: 'QueryPlan'` and an optional `node` carrying the root plan node. Nested plan objects are contained in objects and arrays and have a string `kind` discriminator. The members read from each node kind are:

| `kind` | Fields |
| --- | --- |
| `Fetch` | `serviceName: string`, `operation: string`, `operationKind: string`, optional `variableUsages: string[]`, optional `requires: selection[]`, optional `id: string` |
| `Sequence` | `nodes: node[]` |
| `Parallel` | `nodes: node[]` |
| `Flatten` | `path: Array<string | number>`, `node: node` |
| `Subscription` | `primary: Fetch`, optional `rest: node` |
| `Condition` | `condition: string`, optional `ifClause: node`, optional `elseClause: node` |
| `Defer` | `primary: {node?: node, subselection?: string}`, `deferred: Array<{node?: node, subselection?: string, depends: Array<{id: string}>, queryPath: string[]}>` |

`serviceName` identifies a subgraph. `operation` is a GraphQL operation document string, and `operationKind` is its operation type: `query`, `mutation`, or `subscription`. `variableUsages` lists variable names. `requires` contains the input selections for the fetch. `id` is a fetch identifier, and each `depends[].id` is a fetch identifier referenced by the deferred block. `condition` names the controlling variable; `ifClause` and `elseClause` carry its branches. `primary` and `deferred` carry the immediate and deferred portions.

The `requires` array contains nested selection objects. Their read members have these forms:

- `{kind: 'Field', name: string, alias?: string, selections?: selection[]}`.
- `{kind: 'InlineFragment', typeCondition?: string, selections: selection[]}`.

`Flatten.path` is a response-location path relative to its enclosing location. String components are response names, numeric components are list indices, and `@` denotes list elements. The child node's results belong at those locations. In representation selections, `alias` is the response name and `selections` contains nested selections.

`subselection`, when present, is a GraphQL selection-set string identifying the response portion, relative to the operation root for the primary portion or to the block's `queryPath` for a deferred portion.

For a supplied deferred block, `queryPath` identifies its location in the client operation; its components are response names or inline-fragment spellings such as `... on <type-name>`.

`Subscription.primary` carries the subscription sub-operation and `rest` carries downstream work on its event data.

Here `name` is a field name and `typeCondition` is a type name. These selections use string names, whereas the parsed `operation` document uses GraphQL AST name objects with a `value` member.

## `prettyFormatQueryPlan`

`prettyFormatQueryPlan(queryPlan)` accepts a `QueryPlan` and returns a human-readable string.

The structural labels read from this string are `Fetch`, `Sequence`, `Parallel`, and `Flatten`, each appearing as a complete word for its corresponding plan-node occurrence. A fetch display contains its subgraph name and GraphQL selections. An entity handoff displays the required type and field selections, followed by the marker `=>`, followed by the contributed selections. Sequential fetch displays occur in sequence order.

Conditional sections use the label `Include` for an inclusion branch or `Skip` for an exclusion branch, followed by the controlling variable in `$<variable-name>` form and then the branch's fetches and selections. A two-branch conditional uses `Condition` with the controlling variable and `Then` and `Else` sections. Deferred work uses `Defer` with a `Primary` section followed by `Deferred` sections; each section precedes its own subgraph names and selections.

A response-location header is `Flatten(path: "<dot-separated-path>")`; path components are response names, numeric list indices, or `@` for list elements. A fetch header uses `Fetch(service: "<subgraph-name>")`, with `, id: <fetch-id>` inside the parentheses when carrying a fetch identifier. A deferred-section header begins `Deferred(depends: [<fetch-id>, ...], path: "<slash-separated-query-path>"`; the dependency list can be empty. Identifier tokens refer to fetch headers. Spacing around these header tokens can vary.

## `OrivaneGateway`

### Construction

`new OrivaneGateway(config)` accepts these configuration fields:

| Field | Input form |
| --- | --- |
| `supergraphSdl` | A supergraph SDL string, or an asynchronous source function |
| `localServiceList` | Array of `{name: string, typeDefs: DocumentNode, url?: string}` |
| `serviceList` | Array of `{name: string, url: string}` |
| `pollIntervalInMs` | Number of milliseconds |
| `serviceHealthCheck` | Boolean |
| `buildService` | Function receiving `{name: string, url?: string}` and returning an object with `process(options)` |
| `logger` | Object with callable `debug`, `info`, `warn`, and `error` methods |
| `__exposeQueryPlanExperimental` | Boolean |
| `experimental_didResolveQueryPlan` | Observer function |

The asynchronous `supergraphSdl` source receives an options object containing `update` and `getDataSource`. It resolves to `{supergraphSdl: string}`. `update(supergraphSdl: string)` publishes schema text; rejection is signaled by a thrown `Error` or a rejected promise carrying an `Error`. `getDataSource({name: string, url: string})` returns the gateway's data-source object for that subgraph, the one `buildService` returns when it is configured. The options object can be passed directly to `IntrospectAndCompose.initialize`.

### Lifecycle and schema observers

`await gateway.load()` resolves to `{schema, executor}`, where `schema` is a GraphQL schema and `executor` is callable. `gateway.schema` exposes the active GraphQL schema and is `undefined` before activation. Loading refusal rejects with an `Error`. `gateway.stop()` is awaitable.

`gateway.onSchemaLoadOrUpdate(callback)` accepts a callback receiving `{apiSchema: GraphQLSchema, coreSupergraphSdl: string}`. `gateway.onSchemaChange(callback)` accepts a callback receiving a `GraphQLSchema` directly. Schema objects support the inspection forms of the `graphql` package. Update diagnostics from a managed source are delivered through `logger.error` with nonempty diagnostic text.

### Data-source boundary

`buildService` returns an object whose `process(options)` returns a promise of a GraphQL execution result. The options contain `kind: string`, `request: {query: string, variables?: object}`, and `context: object`. The schema-loading and health-check `kind` labels are `loading schema` and `health check`. An incoming-operation call also contains `incomingRequestContext`, the gateway request context. Representation variables use `representations: Array<{__typename: string, <application-field>: <value>}>`.

### Execution

Both the loaded `executor` and `gateway.executor(requestContext)` accept a request-context object with these members:

- `document`: a GraphQL operation `DocumentNode`.
- `request`: `{query?: string, variables?: object, http?: {headers: Headers}}`.
- `queryHash`: a string identifying the operation document.
- `context`: the caller's context object.
- `logger`: an object with the logging methods above.
- Optional `source: string`, `metrics: object`, and `cache: object`.
- Optional `overallCachePolicy`: a caller-owned cache-policy object with `maxAge: number` in seconds, `scope: 'PUBLIC' | 'PRIVATE'`, and `restrict(hint: {maxAge?: number, scope?: 'PUBLIC' | 'PRIVATE'}): void`.

Execution returns a promise of a GraphQL result with `data` as an object or `null` and optional `errors`. Response object keys are the GraphQL response names. Each error exposes a nonempty diagnostic `message: string` and an optional `path: Array<string | number>` identifying response fields and list indices. Invalid-request refusal can instead reject with an `Error`, or resolve with a nonempty `errors: Error[]` and `data` absent or `null`.

### Plan exposure and plan observer

Request header `Orivane-Query-Plan-Experimental: true` and `Orivane-Query-Plan-Experimental-Format` select the exposed plan representation. The format spelling `prettified` produces a string; `internal` produces a `QueryPlan` object. The carrier is `response.extensions.__queryPlanExperimental`. For a refused request this member can be absent, `null`, or the boolean `true`, which is a support indicator.

`experimental_didResolveQueryPlan(event)` receives `{queryPlan, operationContext, requestContext, serviceMap}`. `queryPlan` carries the resolved `QueryPlan` associated with `requestContext`. `operationContext.schema` is a GraphQL schema, and `operationContext.operation` is an operation-definition AST whose `name.value` identifies the operation. `requestContext.request.query` carries the operation source, and `requestContext.context` carries the caller's context object. `serviceMap` is an object keyed by subgraph names.

## `LocalGraphQLDataSource`

`new LocalGraphQLDataSource(schema)` accepts an executable GraphQL schema.

`source.process(options)` accepts the gateway data-source options, including `request: {query: string, variables?: object}` and `context: object`. It returns a promise of a GraphQL execution result with `data` and optional `errors`.

## `RemoteGraphQLDataSource`

`new RemoteGraphQLDataSource({url})` accepts a subgraph endpoint URL string. `source.process(options)` accepts the gateway data-source options and returns a promise of a GraphQL execution result.

The assignable hook `source.willSendRequest(options)` returns `void` or `Promise<void>` and receives `request: {query: string, variables?: object, http: {headers: Headers}}`, `context: object`, and, for an incoming operation, `incomingRequestContext`. Incoming headers are accessible at `incomingRequestContext.request.http.headers`. The outgoing header collection supports `set(name, value)`; the incoming collection supports `get(name)`.

The endpoint receives GraphQL-over-HTTP requests: Requests carry a JSON body or use `GET` with URL query parameters. The fields are `query: string`, `variables: object` and optional `operationName: string`; URL-encoded `variables` is a JSON string. A GraphQL response is a JSON object containing `data` and optional `errors`, served as `application/json`. The endpoint can return an HTTP failure status.

`source.honorSubgraphCacheControlHeader` is an assignable boolean. Downstream cache metadata is carried by the HTTP response header `cache-control`, using `public`, `private`, and `max-age=<seconds>`. The overall policy is supplied through `incomingRequestContext.overallCachePolicy`.

## `IntrospectAndCompose`

`new IntrospectAndCompose({subgraphs, pollIntervalInMs, logger})` accepts `subgraphs: Array<{name: string, url: string}>`, a polling interval in milliseconds, and a logger with `debug`, `info`, `warn`, and `error` methods.

`await manager.initialize(options)` accepts the gateway source options containing `update` and `getDataSource`. It resolves to `{supergraphSdl: string}`, which can be returned by the gateway's asynchronous schema source.

## `graphql`

The CommonJS module `graphql` exposes these boundary utilities:

- `parse(source: string, options?: {noLocation: boolean})` returns a GraphQL `DocumentNode`; parsing refusal throws.
- `graphql({schema, source, variableValues?, rootValue?, operationName?})` returns a promise of a GraphQL execution result.
- `execute({schema, document, variableValues?, rootValue?, fieldResolver?})` returns an execution result or a promise of one. A supplied field resolver receives `(source, args, context, info)`; `info.path.key` is the current response name or list index.
- `buildSchema(source: string)` returns a GraphQL schema.
- `validate(schema, document)` returns an array of validation errors.
- `visit(document, {Field(node) { ... }})` visits field AST nodes.
- `valueFromASTUntyped(value, variables?)` returns the JavaScript value represented by an AST value node, using the supplied variable map.
- `new GraphQLError(message: string)` constructs an error compatible with JavaScript `Error` and GraphQL execution.

`source` is GraphQL text, `document` is its AST, `variableValues` and `variables` are objects keyed by variable name, and `rootValue` supplies root-field values or functions. Execution results have optional `data`, containing response objects, arrays, scalar values or `null`, and optional `errors`. Error objects expose `message: string`; execution error `path` entries are response-name strings or list-index numbers.

### Document and schema inspection

A document has a `definitions` array. Definition `kind` labels read at this boundary include `OperationDefinition`, `SchemaDefinition`, `SchemaExtension`, `ObjectTypeDefinition`, `ObjectTypeExtension`, `EnumTypeDefinition`, and `EnumTypeExtension`. An operation definition has `operation: 'query' | 'mutation' | 'subscription'`, optional `name: {value: string}`, `selectionSet: {selections: node[]}`, and `variableDefinitions`, whose entries contain `variable: {name: {value: string}}`.

A field node has `kind: 'Field'`, `name: {value: string}`, optional `alias: {value: string}`, and `arguments: Array<{name: {value: string}, value: node}>`. Object type definitions and extensions have `name`, optional `fields`, and `directives`; enum definitions and extensions have optional `values`. A directive has `name: {value: string}` and `arguments: Array<{name: {value: string}, value: node}>`. String value nodes expose `value: string`.

GraphQL schema objects support `getQueryType()` and `getType(name: string)`. Object types support `getFields()`, returning an object keyed by field name; each field has `type`, whose string conversion is GraphQL type notation, including list brackets and `!` nullability markers, and `args: Array<{name: string, type}>`, whose argument types use the same notation.

Introspection selections use `__typename`, `__schema { queryType { name } }`, and `__type(name: <type-name-string>) { name fields { name } }`. The selected results appear under those response names in `data`.

## `Headers`

The `node-fetch` module exposes `Headers`. `new Headers(values)` accepts an object mapping HTTP header names to string values. `headers.get(name: string)` returns a string value. `headers.set(name: string, value: string)` assigns a header value. These header objects are accepted at the gateway request boundary and exposed to remote data-source hooks.
