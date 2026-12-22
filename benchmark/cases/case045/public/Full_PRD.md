# Distributed GraphQL graph

This product combines independently owned GraphQL subgraphs into one graph, plans operations across them, and executes those operations through a gateway.

### FP-01: Build a distributed subgraph schema

- Given one or more GraphQL schema documents and optional resolver behavior, the subgraph builder returns an executable schema that retains the application types and fields and adds the distributed-graph capabilities required for a subgraph. Application field execution follows the GraphQL specification, October 2021, applied to the supplied schema definitions, request document, variables, and resolver results.

- A document containing invalid GraphQL definitions or an entity-identity or field-requirement declaration missing its required field selection is refused as malformed, and no usable subgraph schema is returned.

- The executable schema provides a service-description query whose result contains the complete subgraph schema, including its distributed-graph declarations, so another graph tool can compose it.

- For each entity type with a resolvable key, a request containing entity representations returns one result per representation in input order; a resolver may return a null result when that representation has no entity. When no entity lookup behavior is supplied, the representation supplies the entity field values.

- A representation whose type identity is absent from the schema is refused as invalid input.

### FP-02: Compose and validate a supergraph

- Given a finite set of named subgraph schemas, composition returns a supergraph schema and its schema document when the definitions form one coherent graph.

- The composed graph contains the fields available from its contributing subgraphs and can be used for gateway planning. When contributing definitions agree, the composed API preserves their field result types, list and nullability structure, argument types, and argument defaults.

- Composition refuses a supergraph when definitions conflict, an entity key names a field absent from its entity type, or an operation exposed by the composed API cannot be satisfied by the available subgraphs; conflicting scalar result types for the same field are conflicting definitions; each reported failure identifies the offending definition or unsatisfied operation well enough for a caller to distinguish it from unrelated failures.

- Composition reports non-fatal hints separately from fatal failures, and a graph that has only hints still composes successfully. When otherwise compatible non-entity object definitions have a field present in only some contributing subgraphs, composition reports an inconsistency hint identifying the object.

- Composition accepts distributed-graph declarations linked as version 2.12 and unversioned entity declarations. Entity-identity declarations determine which representations can move between subgraphs; field-requirement and field-provision declarations make the named fields available to the subgraph that needs them; shared-field declarations allow the same field to be defined in more than one subgraph when their definitions are compatible.

- Inaccessible-element declarations remove the marked types or fields from the composed API; field-override declarations select the replacing subgraph; custom composed directives, authorization metadata, context propagation, connectors, and cache tags remain available in the composed schema with their declared values.

- A directive use with an invalid location, argument type, or cross-subgraph consistency is rejected as a composition failure. With versioned declarations, a field resolved by multiple subgraphs must be declared shared in each of them unless it is an entity-key field.

### FP-03: Plan operations over a supergraph

- Given a valid supergraph schema and a valid GraphQL operation with its variables, planning returns an executable plan that fetches every requested field from a subgraph able to resolve it and carries entity representations across ownership boundaries when needed. Each fetch operation is executable with the variables as the client supplied them, before the operation's default values are applied.

- The plan contains no fetch that cannot contribute to the requested operation.

- Planning preserves the selection semantics of the GraphQL specification, October 2021, applied to the supplied operation, its variables, and the composed API schema, for aliases, named and inline fragments, conditional directives, abstract types, mutations, subscriptions, and introspection fields.

- A syntactically invalid operation or an operation that violates the supergraph schema is refused as an invalid operation and produces no executable plan.

- When selections are independent, the plan permits their work to proceed in parallel; when a selection needs data from an earlier fetch, the plan represents that dependency so the later work waits for the required data. Required and provided fields, conditional selections, and overridden fields retain their declared effects in the plan. When deferred delivery is enabled, deferred selections are assigned to later response portions, separately from the initial selections; those later portions retain the dependencies needed to obtain their data.

- Planning has two safety checks, both enabled by default, that can each be disabled independently. The recursive-selection check accepts up to and including 10,000,000 selections and refuses larger operations as too large. Its count includes every field, inline fragment, and named-fragment spread in the operation, including their nested selections; each occurrence of a named-fragment spread also contributes the selections in its fragment, even when that fragment is referenced elsewhere. For a flat operation selecting ordinary scalar root fields with distinct response names, the non-local-selection check accepts up to and including 100,000 such fields and refuses larger operations as too large, including in a single-subgraph graph.

### FP-04: Load and update the gateway supergraph

- A gateway can load a supergraph from supplied schema text, from local subgraphs composed during loading, from subgraph introspection endpoints hosted on the local network, or from a caller-managed update source.

- Invalid supergraph text or invalid local composition is refused during loading, and the gateway does not expose it as its active schema.

- After a successful load, the gateway exposes the composed API schema for planning and execution. A second load attempt, or an update after the gateway has stopped, is refused as an invalid lifecycle operation.

- A valid schema supplied after loading replaces the active schema for later operations, while an invalid update leaves the previous active schema in place and reports the update failure. Changes to a subgraph endpoint in a valid update apply to later execution even when the subgraph name and API fields stay the same.

- For loading and updates from subgraph introspection endpoints configured directly on the gateway, when subgraph health checking is enabled, every referenced subgraph is checked before a newly supplied schema becomes active; if any required check fails, activation is refused and the previous active schema remains in use. When health checking is disabled, loading subgraph descriptions does not send health checks.

- Stopping the gateway ends its managed update activity. Stopping succeeds without an active schema.

### FP-05: Execute distributed GraphQL operations

- Given a loaded gateway, a valid GraphQL operation, variables, and request context, execution sends the planned sub-operations to their configured data sources, combines their fields into one response, removes fields fetched only to support cross-subgraph resolution, and preserves the client's requested field order.

- For a valid operation and variables, the final data and error propagation follow the execution and null-propagation rules of the GraphQL specification, October 2021, applied to the loaded schema and returned subgraph data.

- Introspection selections, including explicit type-name selections, are resolved against the gateway schema.

- A downstream data-source failure becomes an execution error; unrelated fields that remain resolvable stay available according to GraphQL nullability rules. Downstream GraphQL errors carrying field paths are associated with the affected client response paths, including aliases and list indices. Transport failures do not require response-path association.

- A missing operation document, invalid variables, or an operation that cannot execute against the loaded schema is refused as an invalid request before any sub-operation is sent to a data source.

- A remote data source receives the planned GraphQL sub-operation and variables at its configured endpoint, while a local data source executes against its configured local schema with the supplied request context available to field resolvers. Request context and incoming request headers available to the gateway are available to data-source processing. Headers assigned to an outgoing request by the caller, including assignments completed by an asynchronous request callback, are transmitted to the configured endpoint. When honoring downstream cache-control information is enabled for a remote source, the overall cache lifetime is the minimum of its initial lifetime and the downstream lifetimes; a response without a declared lifetime contributes zero seconds and makes the response uncacheable. A private downstream scope restricts a public overall scope to private; public downstream responses do not broaden an initially private scope. Disabling header honoring leaves the initial policy unchanged. Local sources do not infer HTTP cache constraints.

### FP-06: Expose planning and execution observability

- A caller can request a human-readable representation of a query plan. The representation distinguishes sequential work, parallel work, subgraph fetches, entity handoffs, conditions, and deferred work whenever those structures occur in the plan. Entity handoffs identify their response locations, and deferred work identifies the fetch dependencies it waits for.

- No plan representation or plan-resolution notification is produced when planning fails.

- Gateway observers can distinguish successful schema loads, successful schema updates, and query-plan resolution, and can identify the affected schema or operation and the current request context. Each successful request produces a plan-resolution observation, including requests that reuse a previously planned operation.

- Observer callbacks that complete normally do not change the schema, plan, or execution result.
