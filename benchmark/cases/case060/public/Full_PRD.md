# Full PRD — Incremental computation framework

This Rust framework supports on-demand, incremental computation over application-defined inputs and derived values.

### FP-01: Mutable inputs and database scope

- Callers can create independent databases, including databases extended with application state and application-defined database views. Operations through different views of one database observe the same input values; separately created databases retain independent values.

- Creating an input supplies its field values and creates a distinct identity, even when another input has equal fields. Reading an input returns its current fields; changing a field preserves that input identity and returns the previous field value.

- Fields declared to use their application type's default receive that default when omitted. An explicitly supplied initial value takes precedence over that default.

- For an input declared as a singleton, lookup distinguishes absence from the existing instance. Required lookup of an absent singleton fails as missing input, and creating another instance after one exists fails as duplicate input.

- Input fields accept low, medium, high, and never-changing durability, ordered from least to most durable. Initial durability defaults to low; callers can select durability for the whole input or individual fields. Selections apply in caller order, and the latest selection affecting a field determines its initial durability. Durability makes revalidation cheap: when every change since a result was last confirmed was a change of lower durability than all of that result's dependencies, requesting it again confirms the stored result without re-invoking any application computation, in time that does not grow with the number of its dependencies. Measured in one process as the fastest of repeated groups of 16 confirmations, each following a lower-durability change, the total confirmation time for the same computation over 250 times as many such dependencies (hundreds of thousands) is at most ten times that for the smaller computation. Writing a field of an input created without any durability selection is a low-durability change.

- A field update preserves its durability unless the caller selects another durability for that update; the field's durability after the update is the one that decides cheap revalidation for later changes. Once a field has never-changing durability, every later attempt to update its value or durability fails as mutation of immutable input.

- Creating an input without an initial value for a field that has no declared default is rejected as incomplete input construction.

### FP-02: Value access and lifetime safety

- Stored field values and tracked computation results are borrowed by default. Callers can instead select an owned copy, an owned clone, a borrow of the dereferenced value, a borrowed optional or success-or-error value, or a borrowed optional or success-or-error value with its success contents dereferenced.

- Access to optional and success-or-error values preserves absence, success, and failure, together with the corresponding contents. Borrowing through dereferencing applies to present optional contents or success contents; failure contents remain borrowed without dereferencing.

- Borrowed values remain tied to the database access that produced them. Rust rejects attempts to use those borrows across an input update; owned results whose application types contain no database-bound borrow remain usable independently of that access.

- Callers can declare named, positional, unit, enumerated, recursive, and generic composite application values as eligible for retention across database revisions. Automatic eligibility accepts fields whose types are valid independently of a database lifetime and otherwise requires each field to be eligible for retention; an ordinary nonstatic borrowed field is rejected as unsafe to retain.

- Callers can supply explicit unsafe retention assurances for otherwise unsupported field types. Conditional assurances apply only to type instantiations satisfying all declared conditions; Rust rejects an instantiation whose required conditions do not hold.

- Applications can supply borrowing conversions for their own value types. Selecting such a conversion returns the view produced by that conversion, tied to the database access that produced it.

### FP-03: On-demand incremental computations

- Callers can define deterministic tracked computations and request their results on demand. A computation without a key has one result per database; a single entity identity selects a result for that identity; multiple key values select results according to equality of the complete ordered combination.

- Creating or updating an input does not by itself invoke the caller's tracked computations. New evaluation occurs only in response to a direct result request or a call from another requested computation.

- For computations that depend only on input fields and primary tracked-query results, while a key remains valid, another request with unchanged dependencies returns its current result without another invocation of the caller's computation.

- Input dependencies consist of the individual input fields actually read by the caller's computation, and primary-query dependencies consist of the primary tracked results it requests.

- After a dependency changes, a request returns the result of the caller's computation for the current input state. Input field writes count as changes even when the assigned value equals the previous value.

- When a recomputed result equals its previous result under the caller's equality rule, computations depending only on that result retain their results without another invocation of their bodies. For a computation declared to treat every new result as changed, a request by a result reader invokes that reader again after the dependency recomputes.

- A computation whose input-dependent control flow changes uses the dependencies read by its new execution for subsequent requests.

- A caller's computation that fails does not produce a successful result for that request. An unwinding failure retains its original application payload when caught. After the caller catches the failure and supplies an input state on which the computation succeeds, the request can complete with the current result.

### FP-04: Concurrent access to one database

- Callers can clone a database handle and evaluate queries concurrently through the resulting handles. Those handles address the same input identities and current database state.

- For overlapping successful requests for the same acyclic query with unchanged dependencies, the caller's computation runs once and each requester receives that computation's result.

- An unfinished acyclic query does not prevent an independent query through another handle from completing when the independent query does not read the unfinished query.

- If a request is waiting for another request's computation and that computation fails, the waiting request terminates as dependency failure rather than returning a successful result from the failed computation.

### FP-05: Cancellation and retry

- A caller can request cancellation of computation through a particular database handle, including from another thread. The cancellation request is observable through that handle's cancellation token, and the next cancellation check or tracked-query call in its active computation terminates that computation as locally cancelled.

- Local cancellation does not cancel other database handles. A different handle requesting the same result can complete its own request after the cancelled computation terminates.

- An input write or explicit database-wide cancellation causes outstanding computations through other handles to terminate as cancelled for a pending database change when they next check cancellation or request a tracked query. The exclusive operation completes only after those other handles have been released.

- Callers can distinguish local cancellation, cancellation for a pending database change, and cancellation caused by a failed dependency. Catching framework cancellation does not convert an unrelated application failure into cancellation.

- After a cancelled request has unwound, later requests can compute successfully. An unfinished result from the cancelled request is not delivered as a completed result on retry.

### FP-06: Tracked derived entities

- A tracked computation can produce entities with readable fields. Each entity belongs to its producing computation and key; equal-looking entities from different producers or keys remain distinct, and repeated creation within one execution creates distinct occurrences.

- Fields not designated as changeable determine the entity's identity. With ordinary equality for identity fields and distinct hashes for distinct identity-field values, an entity retains its identity across executions of the same producer when its identity-field values and its position among occurrences with those same values remain the same. Different identity-field values produce different identities within an execution.

- Fields designated as changeable can receive new values without changing the entity's identity. Computations reading such a field run again when that field changes; changing another field alone does not cause those readers to run again.

- A changeable field can be declared to treat every replacement as changed without requiring field-value equality. Its readers then run again whenever the producer recreates the entity, even if the new field contents would otherwise compare equal.

- Creating a tracked entity outside a tracked computation fails as missing producing computation. Entity fields cannot be directly mutated by the caller; changes are supplied by the producing computation.

- When a producer stops creating an entity, that entity ceases to be a live output and query results belonging to it are retired. Producing an entity again after its retirement succeeds with the current fields and current derived results.

### FP-07: Interned immutable values

- Callers can intern immutable values with one or more fields. Within one database revision, equal complete field values have the same identity regardless of which computation supplied them; unequal field values remain distinct, including when their hashes collide.

- An interned value exposes the fields supplied for it and can itself appear in another interned value. An equal borrowed representation and its corresponding owned representation identify the same value when the caller supplies compatible equality and hashing.

- Interned fields have no direct mutation operation.

- For reclaimable interned values, callers can select a positive minimum retention window, defaulting to three active revisions. An active revision is a distinct database revision in which values of that kind are interned or obtained again through a tracked-query request; values obtained within the most recent window of active revisions keep their identities. A zero retention window is rejected as an invalid declaration.

- Callers can disable retirement for an interned kind, preserving its values for the database's lifetime. Interned values first created outside tracked computation, or interned by a computation whose dependencies are all above low durability, also remain available for the database's lifetime.

### FP-08: Queries over heterogeneous entities

- A caller can define one tracked computation accepting a declared group of input, tracked, and interned entity kinds. The computation receives the correct concrete kind and fields, and results for different wrapped entities remain independent.

- Declared groups can contain other declared groups. Nesting preserves the concrete entity's identity and query behavior.

- An empty declared group is rejected as missing entity alternatives. A concrete entity kind must be reachable through exactly one alternative in a declared group, including nested groups. Using a group with overlapping alternatives fails as an ambiguous entity-kind declaration.

### FP-09: Refreshing external-state computations

- A tracked computation can declare that it reads application state outside the database's tracked inputs. This refines ordinary result reuse: its next request in a later database revision invokes the computation again, even when its tracked inputs were not changed.

- A caller can explicitly advance the database revision while indicating low, medium, or high durability of a synthetic change, without replacing an input value. The synthetic change counts as a change of the indicated durability for the cheap-revalidation guarantee of input durability.

- A synthetic change with never-changing durability fails as an invalid change to immutable state.

### FP-10: Producer-specified query results

- A caller can enable producer-specified results for a query keyed by one tracked entity. The computation that creates that entity can supply the result before it is requested; a later request returns the supplied value without invoking the query's ordinary computation.

- Re-execution of the entity's producer supplies the current specification for its new execution.

- A specification does not replace an ordinary result already established for that entity and query in the current revision. If that ordinary computation is already in progress, it also takes precedence over the attempted specification.

- Specifying a result outside a tracked computation, or from a different computation invocation than the one creating the key entity, fails as invalid result ownership. Input and interned entities are not accepted as specification keys.

- Within an acyclic producer execution, after a specification has been accepted for a query and entity, another specification for that same query and entity fails as duplicate assignment.

### FP-11: Accumulated auxiliary outputs

- Tracked computations can emit caller-defined accumulator values independently of their primary return values. Requesting an accumulator kind for a root query returns that kind's current contributions from the root and its transitive query calls, bringing the requested query up to date when needed.

- Within a requested collection, each query's own emissions preserve emission order, and the root's emissions precede other contributions. Contributions from a callee and its calls precede contributions unique to a later first-called callee.

- A distinct query contributes only once to a root's collection even when reached repeatedly through different calls. Equal values emitted separately, including by different query keys, remain separate contributions.

- When a query runs again, its new auxiliary contributions replace its earlier contributions. Reusing a query result preserves its contributions without another body invocation; changes in contributions remain visible even when the primary result compares equal.

- A tracked computation can read another query's accumulated values and derive a result from them. A later request reflects changed auxiliary contributions used by that computation.

- Emitting an accumulator value outside a tracked computation fails as missing producing computation.

### FP-12: Cyclic computations and fixed-point results

- Without caller-selected cycle recovery, requesting a query that recursively requires its own unfinished result fails as a query cycle.

- For deterministic monotone cyclic computations over a finite-height partially ordered result domain whose provisional values are nondecreasing from the supplied starting values, callers can supply starting values and optionally a refinement rule. A completed request returns the stable result reached from those starting values under the application's query definitions and refinement rule. Stability means that further application of those rules leaves the result equal under the caller's equality comparison.

- A caller-supplied refinement rule selects each next provisional value from the preceding provisional value and the newly computed result. Its context identifies the query being refined and includes that query among the participating cycle-head identities. Without an explicit refinement rule, the newly computed result is used unchanged.

- Starting-value and refinement rules can call other tracked queries that do not re-enter their unresolved cycle. Tracked entities returned by those queries can be used as starting values; directly constructing an entity in the starting-value rule fails.

- The caller-visible cycle iteration number cannot exceed 200. An unresolved cycle that requires continuation beyond that limit fails as nonconverging computation.

- Fixed-point recovery requires a starting-value rule for whichever query closes the cycle. A refinement rule without a starting-value rule, or refinement combined with a result declaration that treats every recomputation as changed, is rejected as incompatible cycle configuration.

- The same fixed-point capability applies when a cycle spans shared database handles. After relevant input changes, requests return the current stable result; after cancellation or a failed recovery rule, retry does not return an unfinished provisional result as final.

### FP-13: Immediate caller-selected cycle results

- As an alternative to default cycle failure or fixed-point recovery, a caller can configure an immediate cycle-result rule for a query. When that query participates in a cycle, its completed result is the rule's value rather than the ordinary value computed by its body.

- Each participating query configured with an immediate cycle-result rule uses its own selected cycle result, including when a different participating query was requested first.

- The immediate cycle-result rule can obtain its result from other queries that do not re-enter the unresolved cycle. It cannot directly construct tracked entities when supplying a cycle's starting result.

- Immediate cycle-result recovery and fixed-point starting or refinement rules cannot be enabled together for the same query; the conflicting declaration is rejected as incompatible cycle configuration.

- Immediate cycle-result recovery also applies to cycles spanning shared database handles. Changes to tracked inputs read by the selected cycle-result rule are reflected in subsequent requests.

### FP-14: Bounded retention of query results

- For computations whose dependencies are tracked fields and primary tracked-query results, callers can declare a positive capacity for retained results and change that positive capacity while capacity-based retention remains enabled. Capacity counts retained result values across that computation's keys; by default, retained results have no capacity limit.

- This refines ordinary result reuse: while capacity-based retention remains continuously enabled, after the caller advances the database revision or explicitly enforces retention limits, the computation retains no more than its positive capacity of result values, keeping the most recently requested results when the limit is exceeded. Capacity-based result removal occurs only when the database revision advances, the caller explicitly enforces retention limits, or the caller changes the capacity.

- A request for a discarded result can invoke the application computation again and returns its current value. Discarding a callee's value alone does not cause an otherwise unchanged caller computation to run again.

- Setting retention capacity to zero disables capacity-based result removal. Result specification and capacity-based retention cannot be enabled together for the same query; that combination is rejected as incompatible result ownership.

### FP-15: Persistent incremental database state

- With persistence enabled, callers can opt input, tracked, and interned entity kinds and tracked computations into saving and restoring database state for query graphs without accumulated auxiliary emissions. Restoring into a database containing no application entities or query results, with matching application declarations, preserves persisted field values, singleton lookup, interned identity equality, and completed primary query results.

- Requesting a restored query whose persisted dependencies remain unchanged returns its saved result without invoking its application computation again. Updating a restored input causes dependent requests to return current results.

- A persisted query can depend on an intermediate computation that is not persisted when its underlying entity dependencies are persistable. Restoration preserves those dependencies, so a later input change still changes the query's result.

- If a persisted query depends on an input that is not persistable, saving fails as an unsupported persistence dependency. A persisted specified result whose producing computation is not persistable is refused on saving for the same reason.

- Callers can supply custom saving and restoration conversions for persisted entity fields. A round trip restores the application field values represented by those conversions, and failures reported by the supplied data reader or conversions remain failures of restoration and retain information identifying their original cause.

- Failures reported by the supplied data writer or saving conversions remain failures of saving and retain information identifying their original cause.

### FP-16: Computation and value inspection

- Callers can subscribe to runtime events that distinguish invocation of an application computation from reuse of its unchanged result when requested in a later database revision. Evaluation and result-reuse events identify the affected query, and every event identifies the thread responsible.

- For concurrent requests, events distinguish waiting on another computing thread from executing the requested computation, identifying the query being waited for and the thread executing it. Events for requesting database-wide cancellation are distinguishable from events for checking cancellation.

- For tracked outputs, events distinguish a producer ceasing to produce an output from retirement of that output or its derived query result, identifying the producer and affected output. For fixed-point cycles, events distinguish further cycle evaluation from completion and expose the affected query and the current iteration number. Each cycle event identifies a participating query already announced as executing on the same thread. Further-evaluation events have positive iteration numbers; for a cycle consisting of one query, completion after further evaluation reports the final announced iteration.

- Within an attached database context, enabled value inspection exposes the current fields of input, tracked, and interned entities, including nested values. Inspecting fields for debug presentation does not itself make them dependencies of the application computation.

- A caller can capture the active query call chain in order from the current query to its outermost caller. With no attached database, capture reports absence rather than a query chain.

- Callers can obtain live entity counts grouped by declared kind and counts of distinct valid keys with completed results, grouped by computation, when none of that computation's results have been discarded. Storage measurements separately report in-memory stored-value bytes and bookkeeping bytes, summed over the reported instances. Repeating identical fixed-size input declarations scales each total in proportion to their live instance count. For inputs containing one positive-size field, reported value bytes per instance are at least the application field's in-memory size and less than twice that size. Bookkeeping bytes are positive; between two such input kinds with the same field alignment, increasing only the field's size increases per-instance bookkeeping by less than the increase in the field's size. When the application supplies heap-allocation estimates for entity fields or query results, the report sums them separately over the corresponding instances; an unavailable estimate is distinguishable from an estimate of zero.
