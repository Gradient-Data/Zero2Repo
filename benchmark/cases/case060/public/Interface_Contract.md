# Interface Contract

# Rust interface

The product root contains `Cargo.toml` for a library crate named `velnora`; its public Rust path is `velnora`. Consumers use Rust edition 2024. Persistence is exposed with the Cargo feature `persistence`; memory inspection is exposed with the compiler configuration `--cfg velnora_unstable`.

## Database declarations

`#[velnora::db]` annotates an application database struct containing a field named `storage: velnora::Storage<Self>`, application database-view traits extending `velnora::Database`, and their implementation blocks. Application traits are usable as `&dyn View`; a database implementing the view can be passed to entity operations and tracked functions through that view. Application state fields and trait methods retain their declared Rust types. The database struct can derive `Default` and `Clone` when its fields support those traits.

The `velnora::Database` trait provides:

- `cancellation_token(&self) -> velnora::CancellationToken`
- `unwind_if_revision_cancelled(&self)`
- `trigger_cancellation(&mut self)`
- `synthetic_write(&mut self, durability: velnora::Durability)`
- `report_untracked_read(&self)`
- `trigger_lru_eviction(&mut self)`
- `attach<R>(&self, op: impl FnOnce(&Self) -> R) -> R` on sized database types.

## Entity declarations and generated operations

`#[velnora::input]` annotates a named-field input struct. `#[velnora::tracked]` and `#[velnora::interned]` annotate named-field entity structs with a database lifetime parameter, conventionally `'db`. The generated handles support `Copy`, `Clone`, `PartialEq`, `Eq`, and `Hash`. `velnora::plumbing::AsId::as_id(&handle) -> velnora::Id` exposes an opaque identity token. `velnora::Id` supports `Copy`, `Clone`, `Debug`, `Eq`, and `Hash`.

Entity fields retain their declared names and visibility. A field named `field` of type `T` generates `field(self, db: &'db DB)` with the selected return type. `DB` can be a database or application view. Entity constructors are associated functions `new(db, field_values...) -> Self`, with field values in declaration order.

For inputs, `#[default]` marks a defaulted field. The input constructor takes the nondefaulted fields. The associated `builder(required_values...)` accepts the same required arguments and returns a builder with `new(db) -> Input`, a method named after each defaulted field taking its application value, `durability(level) -> Self`, and `<field>_durability(level) -> Self`. An input field generates `set_<field>(self, db: &mut DB) -> impl velnora::Setter<FieldTy = T>`.

`#[velnora::input(singleton)]` additionally generates `try_get(db) -> Option<Self>` and `get(db) -> Self`.

For tracked entities, `#[tracked]` marks a changeable field and `#[no_eq]` selects its always-changed mode. Tracked and interned entities expose no `set_<field>` operation.

Interned constructors also accept compatible borrowed representations of their field types, including `&str` for `String`. `#[velnora::interned(revisions = EXPR)]` is the retention-window declaration; `revisions = usize::MAX` is the spelling for disabled retirement.

## Return-mode forms and retained application values

Fields use `#[returns(MODE)]`; tracked functions use `returns(MODE)` inside the function attribute. For a declared field or result type `T`, the mode forms are:

| Mode | Public return type |
| --- | --- |
| `ref` | `&'db T` |
| `copy` | `T`, with `T: Copy` |
| `clone` | `T`, with `T: Clone` |
| `deref` | `&'db <T as std::ops::Deref>::Target` |
| `as_ref` | `<T as velnora::VelnoraAsRef>::AsRef<'db>` |
| `as_deref` | `<T as velnora::VelnoraAsDeref>::AsDeref<'db>` |

`velnora::VelnoraAsRef` declares `type AsRef<'a> where Self: 'a` and `fn as_ref(&self) -> Self::AsRef<'_>`. `velnora::VelnoraAsDeref` declares `type AsDeref<'a> where Self: 'a` and `fn as_deref(&self) -> Self::AsDeref<'_>`. Their provided container forms are respectively `Option<&T>` and `Result<&T, &E>`, or `Option<&T::Target>` and `Result<&T::Target, &E>`.

`#[derive(velnora::VelnoraValue)]` declares retained-value eligibility on application structs and enums, including lifetime, type, and const generic parameters. The public bound is `T: velnora::VelnoraValue`. Field annotations are `#[velnora_value(unsafe(prove_safe_to_retain_manually))]` and `#[velnora_value(unsafe(prove(Predicate, ...)))]`.

## Tracked functions and auxiliary operations

`#[velnora::tracked]` annotates an application function whose first argument is an immutable database or database-view reference followed by application key arguments. The written return type is the application result type; the callable return type uses the selected return mode. A database lifetime may appear in arguments and the application result. Function options are comma-separated inside the attribute.

- `returns(MODE)` selects a return-mode spelling.
- `no_eq` selects always-changed results.
- `specify` generates `FUNCTION::specify(db, key, value) -> ()`, where `value` has the written result type.
- `lru = EXPR` declares a retention capacity and generates `FUNCTION::set_lru_capacity(&mut db, capacity: usize)`.
- `cycle_initial = EXPR` supplies a callable of the form `fn(db, id: velnora::Id, previous: Option<&R>, args...) -> R`, where `R` is the written result type. The optional value carries a preceding provisional result for that query when one is supplied.
- `cycle_fn = EXPR` supplies a callable of the form `fn(db, cycle: &velnora::Cycle<'_>, previous: &R, computed: R, args...) -> R`.
- `cycle_result = EXPR` supplies a callable of the form `fn(db, id: velnora::Id, args...) -> R`.

`velnora::Cycle` exposes `id() -> velnora::Id`, `head_ids() -> impl Iterator<Item = velnora::Id>`, and `iteration() -> u32`. In each callback, `id` is the query's opaque key identity. The callback argument lists append the query's non-database arguments in declaration order.

`#[derive(velnora::Supertype)]` annotates an enum whose alternatives are tuple variants with one entity or nested-group field. The enum may also derive `Debug`, `Clone`, `Copy`, `PartialEq`, `Eq`, and `Hash`, and can be the key of a tracked function.

`#[velnora::accumulator]` annotates an application accumulator struct. With `velnora::Accumulator` in scope, `value.accumulate(db)` emits a value. A tracked function exposes `FUNCTION::accumulated::<A>(db, args...) -> Vec<&'db A>` for accumulator type `A`.

## Persistence forms

The `persist` option is accepted on input, interned, and tracked entity declarations and tracked function declarations. Options compose with the other supported options using commas. For ordinary entity persistence the application field tuple implements `serde::Serialize` and `serde::Deserialize`; persisted application query arguments and results use those Serde traits.

`<dyn velnora::Database>::as_serialize(&mut db)` returns a value implementing `serde::Serialize`. `<dyn velnora::Database>::deserialize(&mut db, deserializer)` returns `Result<(), D::Error>` for the supplied Serde deserializer `D`. A snapshot is the serializer's representation of the returned value and can be passed to the matching deserializer in another process.

`persist(serialize = PATH, deserialize = PATH)` on an entity selects custom field-tuple conversions. The saving callable is `fn(&(<field types>,), S) -> Result<S::Ok, S::Error>` for `S: serde::Serializer`. The restoring callable is `fn(D) -> Result<(<field types>,), D::Error>` for `D: serde::Deserializer<'de>`. Field tuples use declaration order, including the trailing comma for one field.

## Inspection forms

A storage callback receives `velnora::Event { thread_id: std::thread::ThreadId, kind: velnora::EventKind }`. The required variants are:

| Variant | Observation | Fields |
| --- | --- | --- |
| `WillExecute` | Application computation invocation | `database_key: velnora::DatabaseKeyIndex` |
| `DidValidateMemoizedValue` | Unchanged-result reuse | `database_key: velnora::DatabaseKeyIndex` |
| `WillBlockOn` | Waiting on another computation | `database_key: velnora::DatabaseKeyIndex`, `other_thread_id: std::thread::ThreadId` |
| `DidSetCancellationFlag` | Database-wide cancellation request | none |
| `WillCheckCancellation` | Cancellation check | none |
| `WillDiscardStaleOutput` | Producer ceasing to produce an output | `execute_key: velnora::DatabaseKeyIndex` for the producer, `output_key: velnora::DatabaseKeyIndex` for the output |
| `DidDiscard` | Entity or query-result retirement | `key: velnora::DatabaseKeyIndex` |
| `WillIterateCycle` | Further cycle evaluation | `database_key: velnora::DatabaseKeyIndex`, `iteration: u8` |
| `DidFinalizeCycle` | Cycle completion | `database_key: velnora::DatabaseKeyIndex`, `iteration: u8` |

`DatabaseKeyIndex` supports `Copy`, `Clone`, `Debug`, `Eq`, and `Hash`; `key_index() -> velnora::Id` extracts its entity or query key identity.

The `debug` option on each entity declaration supplies Rust `Debug` presentation. Inside an attached database context, presentation has the form `TypeName { field: value, ... }`; names are the declared type and field names, and values use Rust debug presentation recursively, including nested entity fields. The braces, colons and comma-separated fields form the structural delimiters.

`velnora::Backtrace::capture() -> Option<velnora::Backtrace>` captures query frames. Its `Display` presentation contains one frame per line, shaped as `<integer>: <query name>(<arguments>)`. The query name is the declared function name.

`<dyn velnora::Database>::memory_usage(&mut db)` returns a report exposing `structs`, a sequence of entries, and `queries`, a map keyed by tracked function name. Each entry exposes `debug_name() -> &'static str`, `count() -> usize`, `size_of_fields() -> usize`, `size_of_metadata() -> usize`, and `heap_size_of_fields() -> Option<usize>`. Entity entry debug names are declared kind names; absent heap estimates use `None`.

The `heap_size = PATH` option on an entity accepts a callable `fn(&(<field types>,)) -> usize`; on a tracked function it accepts `fn(&R) -> usize` for written result type `R`.

## Failure carriers

A runtime refusal unwinds and is catchable by Rust panic handling. Missing or duplicate singleton input, immutable-input mutation, missing producing computation, invalid specification ownership, duplicate specification, query cycle, nonconvergence, and invalid synthetic change use this carrier. Unsupported persistence dependencies also unwind during serialization.

Incomplete input construction, invalid interned retention declaration, ambiguous entity-kind declaration, invalid specification key, and incompatible result-ownership configuration are refusals represented by either compilation failure or runtime unwinding. An empty entity group, unsafe automatic retention, unsatisfied retention conditions, direct mutation of a tracked or interned field, and incompatible cycle configuration use compilation failure. Compilation failures produce nonzero Cargo status and a Cargo JSON `compiler-message` with error severity and a primary source span identifying the consumer, directly or through macro expansion. Borrow use across mutation is rejected by Rust with diagnostic code `E0502`. An uncaught runtime refusal produces a nonzero process status and diagnostic output on stderr.

Framework cancellation uses the `velnora::Cancelled` carrier. Data reader/writer and custom persistence-conversion failures use the supplied format's error type: serialization returns `S::Error` through the serializer and restoration returns `D::Error`. I/O errors retain their I/O error kind; custom conversion errors retain their data-error classification and original cause text in the format error's display.

## `DatabaseImpl`

`velnora::DatabaseImpl::new()` and `velnora::DatabaseImpl::default()` construct a database value.

## `Setter`

The `velnora::Setter` trait has associated type `FieldTy` and provides `to(self, value: Self::FieldTy) -> Self::FieldTy` and `with_durability(self, durability: velnora::Durability) -> Self`.

## `Durability`

`velnora::Durability` exposes `LOW`, `MEDIUM`, `HIGH`, and `NEVER_CHANGE`; values support ordering comparisons.

## `Cancelled`

`velnora::Cancelled::catch(f)` accepts an unwind-safe closure and returns `Result<T, velnora::Cancelled>`. The variants `Local`, `PendingWrite`, and `PropagatedPanic` carry local cancellation, cancellation for a pending database change, and cancellation caused by a failed dependency, respectively.

## `CancellationToken`

`velnora::CancellationToken` provides `cancel(&self)` and `is_cancelled(&self) -> bool`.

## `Storage`

`velnora::Storage<Self>` supports `Default` and `Clone`. `velnora::Storage::new` accepts an `Option<Box<dyn Fn(velnora::Event) + Send + Sync + 'static>>` callback and returns storage.
