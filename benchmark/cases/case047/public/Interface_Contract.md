# Interface Contract

The Rust library is available as the `velnora` crate. The Python module is imported as `velnora`.

The Rust crate exposes Cargo features `experimental-api-5`, `experimental-niches`, `chrono_v0_4`, and `uuid`; callers can disable default features.

The filesystem-free build is selected by disabling default features and enabling `experimental-api-5`; the `std` feature is enabled by default.

## `Database`

`Database::create(path)` and `Database::open(path)` accept a filesystem path and return `Result<Database, DatabaseError>`. `Database::builder()` returns `Builder`. `begin_write(&self)` returns `Result<WriteTransaction, TransactionError>`; `begin_read(&self)`, through `ReadableDatabase`, returns `Result<ReadTransaction, TransactionError>`.

`check_integrity(&mut self)` returns `Result<bool, DatabaseError>`: `true` means already intact and `false` means repaired. `compact(&mut self)` returns `Result<bool, CompactionError>`.

## `ReadOnlyDatabase`

`ReadOnlyDatabase::open(path)` accepts a filesystem path and returns `Result<ReadOnlyDatabase, DatabaseError>`. The object supports `ReadableDatabase::begin_read(&self) -> Result<ReadTransaction, TransactionError>`.

## `ReadTransaction`

`open_table(definition)` returns `Result<ReadOnlyTable<K, V>, TableError>` for a `TableDefinition<K, V>`. `open_multimap_table(definition)` returns `Result<ReadOnlyMultimapTable<K, V>, TableError>` for a `MultimapTableDefinition<K, V>`. `open_untyped_table(handle)` and `open_untyped_multimap_table(handle)` return results containing the corresponding untyped read-only table or `TableError`.

`list_tables()` and `list_multimap_tables()` return results containing iterators of `UntypedTableHandle` and `UntypedMultimapTableHandle` respectively, or `StorageError`. Each handle exposes `name() -> &str`. `close(self)` returns `Result<(), TransactionError>`; an error form is `TransactionError::ReadTransactionStillInUse(transaction)`.

## `WriteTransaction`

`open_table(definition)` returns `Result<Table<K, V>, TableError>` for a `TableDefinition<K, V>`. `open_multimap_table(definition)` returns `Result<MultimapTable<K, V>, TableError>` for a `MultimapTableDefinition<K, V>`.

`list_tables()` and `list_multimap_tables()` return results containing iterators of the corresponding untyped handles, or `StorageError`. Handles expose `name() -> &str`. `rename_table(definition, new_name)` accepts two `impl TableHandle` arguments; `rename_multimap_table(definition, new_name)` accepts two `impl MultimapTableHandle` arguments. Both return `Result<(), TableError>`. `delete_table(definition)` accepts `impl TableHandle` and `delete_multimap_table(definition)` accepts `impl MultimapTableHandle`; both return `Result<bool, TableError>`, whose boolean indicates whether the named table existed.

`commit(self)` returns `Result<(), CommitError>`. `abort(self)` returns `Result<(), StorageError>`. `set_durability(durability)` accepts `Durability` and returns `Result<(), SetDurabilityError>`.

`ephemeral_savepoint()` returns `Result<Savepoint, SavepointError>`. `persistent_savepoint()` returns `Result<u64, SavepointError>`; `get_persistent_savepoint(id)` returns `Result<Savepoint, SavepointError>`; `delete_persistent_savepoint(id)` returns `Result<bool, SavepointError>`; `list_persistent_savepoints()` returns a result containing an iterator of `u64` identities or `StorageError`. `restore_savepoint(&mut self, &savepoint)` returns `Result<(), SavepointError>`.

`stats()` returns `Result<DatabaseStats, StorageError>`; `DatabaseStats::stored_bytes()` returns `u64` representing the stored user-data bytes.

## `TableDefinition`

`TableDefinition::<K, V>::new(name)` accepts a `&str` table name and returns a typed table definition. An invalid definition is reported by a panic.

Definitions implement `Copy` and `Clone`, and their constructors can be used in constant declarations. A definition accepts a name borrowed for its own lifetime; borrowing the name does not constrain the lifetime of a table opened from that definition.

## `ReadableTable`

`get(key)` returns `Result<Option<AccessGuard<V>>, StorageError>`. `iter()` and `range(bounds)` return a result containing a double-ended iterator of `Result<(AccessGuard<K>, AccessGuard<V>), StorageError>` or `StorageError`. Guards expose `value()` as the declared key or value type. `first()` and `last()` return results containing an optional key-value guard pair or `StorageError`. `lower_bound(bound)` and `upper_bound(bound)` return results containing a read cursor or `StorageError`.

The `ReadableTableMetadata` methods `len()` and `is_empty()` return `Result<u64, StorageError>` and `Result<bool, StorageError>` respectively. `stats()` returns `Result<TableStats, StorageError>`; `TableStats::stored_bytes()` returns `u64` representing the stored user-data bytes.

## `MultimapTableDefinition`

`MultimapTableDefinition::<K, V>::new(name)` accepts a `&str` table name and returns a typed multimap table definition. An invalid definition is reported by a panic.

Definitions implement `Copy` and `Clone`, and their constructors can be used in constant declarations. A definition accepts a name borrowed for its own lifetime; borrowing the name does not constrain the lifetime of a table opened from that definition.

## `Table`

`insert(key, value)` and `remove(key)` return `Result<Option<AccessGuard<V>>, StorageError>` containing the previous value when present. `get_mut(key)` returns `Result<Option<AccessGuardMut<V>>, StorageError>`. `insert_reserve(key, length)` returns a result containing a writable guard exposing `as_mut()` or `StorageError`.

`entry(key)` returns `Result<Entry<K, V>, StorageError>`. `pop_first()` and `pop_last()` return results containing an optional pair of key and value guards or `StorageError`. `retain(predicate)` and `retain_in(bounds, predicate)` return `Result<(), StorageError>`. `extract_if(predicate)` and `extract_from_if(bounds, predicate)` return results containing a double-ended `ExtractIf` iterator of `Result<(AccessGuard<K>, AccessGuard<V>), StorageError>` or `StorageError`; `close(self)` returns `Result<(), StorageError>`.

`lower_bound_mut(bound)` and `upper_bound_mut(bound)` return results containing `CursorMut` or `StorageError`.

## `MultimapTable`

`insert(key, value)` and `remove(key, value)` return `Result<bool, StorageError>`; the boolean indicates whether the association was already present. `remove_all(key)` returns a result containing a double-ended iterator of `Result<AccessGuard<V>, StorageError>` exposing `len() -> u64`, or `StorageError`.

## `ReadableMultimapTable`

`get(key)` returns a result containing a double-ended value iterator or `StorageError`. Its `next()` and `next_back()` return `Option<Result<AccessGuard<V>, StorageError>>`; `len() -> u64` returns the number of values. `iter()` and `range(bounds)` return results containing `MultimapRange<'_, K, V>`, a double-ended iterator of `Result<(AccessGuard<K>, value iterator), StorageError>`, or `StorageError`. Each guard exposes `value()` as its declared type.

## `Cursor`

`peek_next()`, `peek_prev()`, `next()` and `prev()` return `Result<Option<(AccessGuard<K>, AccessGuard<V>)>, StorageError>`.

## `CursorMut`

`peek_next()`, `peek_prev()`, `next()`, `prev()`, `remove_next()` and `remove_prev()` return `Result<Option<(AccessGuard<K>, AccessGuard<V>)>, StorageError>`. `insert_before(key, value)` and `insert_after(key, value)` return `Result<(), CursorError>`; `CursorError::UnorderedKey` means an unordered key and `CursorError::Storage(StorageError::ValueTooLarge(length))` means oversized data. `close(self)` returns `Result<(), StorageError>`.

## `Entry`

`Entry` has tuple variants `Occupied(OccupiedEntry)` and `Vacant(VacantEntry)`. `key()` returns `&K::SelfType<'a>`; the initializer passed to `or_insert_with_key` receives `&K::SelfType<'a>`. `or_insert(value)`, `or_insert_with(initializer)` and `or_insert_with_key(initializer)` return results containing `AccessGuardMut<V>` or `StorageError`. `and_modify(callback)` accepts `FnOnce(&mut AccessGuardMut<V>) -> Result<(), StorageError>` and returns `Result<Entry, StorageError>`.

An occupied entry exposes `get()`, `insert(value)` and `remove()`, returning results containing a value guard or `StorageError`; `remove_entry()` returns `Result<(K::SelfType<'a>, AccessGuard<V>), StorageError>`. A writable guard exposes `value()` and `insert(value)`.

## `Builder`

`set_cache_size(bytes: usize)` and `set_concurrency_mode(mode: ConcurrencyMode)` return `&mut Builder`. `set_repair_callback(callback)` accepts `Fn(&mut RepairSession) + 'static` and returns `&mut Builder`.

`create(path)` and `open(path)` return `Result<Database, DatabaseError>`; `open_read_only(path)` returns `Result<ReadOnlyDatabase, DatabaseError>`. `create_file(file)` accepts `std::fs::File`; `create_with_backend(backend)` accepts an implementation of `StorageBackend`; each returns `Result<Database, DatabaseError>`.

## `StorageBackend`

The caller can implement `StorageBackend` with `len(&self) -> Result<u64, io::Error>`, `read(&self, offset: u64, out: &mut [u8]) -> Result<(), io::Error>`, `write(&self, offset: u64, data: &[u8]) -> Result<(), io::Error>`, `set_len(&self, len: u64) -> Result<(), io::Error>`, `sync_data(&self) -> Result<(), io::Error>`, and `close(&self) -> Result<(), io::Error>`.

`try_lock_range`, `try_lock_shared_range`, and `query_lock_range` accept start and end `Bound<u64>` and return `Result<bool, BackendError>`. `lock_range`, `lock_shared_range`, and `unlock_range` accept the same arguments and return `Result<(), BackendError>`.

Implementations may omit byte-range locking methods; these have default implementations.

## `Value`

The caller can implement `Value` with associated types `SelfType<'a>` and `AsBytes<'a>: AsRef<[u8]>`, and methods `fixed_width() -> Option<usize>`, `from_bytes(&[u8]) -> SelfType`, `as_bytes(&SelfType) -> AsBytes`, and `type_name() -> TypeName`. `TypeName::new(name)` accepts `&str`.

For `String`, `SelfType<'a>` is `String`.

## `Key`

The caller can implement `Key` for a `Value`; `compare(data1: &[u8], data2: &[u8])` returns `std::cmp::Ordering`.

## `MutInPlaceValue`

The caller can implement `MutInPlaceValue` for a `Value`, providing `BaseRefType`, `initialize(data: &mut [u8])` and `from_bytes_mut(data: &mut [u8]) -> &mut BaseRefType`.

## `TableError`

The error forms are `TableError::TableTypeMismatch { .. }` for a type mismatch, `TableError::TypeDefinitionChanged { .. }` for a changed type definition, `TableError::TableIsMultimap(name)` when an ordinary table was requested for a multimap, `TableError::TableIsNotMultimap(name)` when a multimap was requested for an ordinary table, `TableError::TableDoesNotExist(name)` for a missing table, `TableError::TableExists(name)` for an occupied name, `TableError::TableAlreadyOpen(name, location)` for an already-open table, and `TableError::Storage(error)` for a storage failure.

## `SavepointError`

The error forms are `SavepointError::InvalidSavepoint` for an invalid savepoint request, `SavepointError::ImmediateDurabilityRequired` for an immediate-durability restriction, `SavepointError::EphemeralSavepointUnsupported` for unsupported ephemeral savepoints, and `SavepointError::Storage(error)` for a storage failure.

## `CompactionError`

The conflict forms are `CompactionError::PersistentSavepointExists` for a persistent savepoint, `CompactionError::EphemeralSavepointExists` for an ephemeral savepoint, and `CompactionError::TransactionInProgress` for a transaction or retained snapshot.

## `SetDurabilityError`

The error forms are `SetDurabilityError::PersistentSavepointModified` for a persistent-savepoint conflict and `SetDurabilityError::NonDurableCommitUnsupported` for unsupported non-durable commits.

## `Durability`

`Durability::None` and `Durability::Immediate` are values accepted by `set_durability`.

## `ConcurrencyMode`

`ConcurrencyMode::SingleWriter` and `ConcurrencyMode::MultiWriter` are values accepted by `set_concurrency_mode`.

## `ReadOnlyTable`

`get(key)` returns `Result<Option<AccessGuard<V>>, StorageError>`. `get_owned(key)` returns a result containing an optional owned value guard or `StorageError`. `range_owned(bounds)` returns a result containing a double-ended iterator of results with owned key and value guards, or `StorageError`. Each guard exposes `value()` as the declared type.

## `ReadOnlyMultimapTable`

`get(key)` and `get_owned(key)` return a result containing a value iterator or `StorageError`. `range_owned(bounds)` returns a result containing a double-ended iterator of results with an owned key guard and value iterator, or `StorageError`. Value iterators yield `Result`-wrapped guards and guards expose `value()` as the declared type.

## `Legacy`

`Legacy<T>` is a type usable in a table definition with the `experimental-niches` feature. Its `Value::SelfType<'a>` is `T::SelfType<'a>`.

## `velnora_derive`

The `velnora-derive` package at `crates/velnora-derive` exposes the Rust derive macros `velnora_derive::Value` and `velnora_derive::Key`, usable in `#[derive(...)]` on caller declarations.

## `RepairSession`

`progress()` returns `f64`. `abort()` returns `()`.

## `ExtractIf`

`ExtractIf` is a double-ended iterator whose items are `Result<(AccessGuard<K>, AccessGuard<V>), StorageError>`. The guards expose `value()`. `close(self)` returns `Result<(), StorageError>`.

## `InMemoryBackend`

`velnora::backends::InMemoryBackend::new()` returns an `InMemoryBackend` usable with `Builder::create_with_backend`.

## `FileBackend`

`velnora::backends::FileBackend::new(file)` accepts `std::fs::File` and returns `Result<FileBackend, DatabaseError>`.

## `AccessGuard`

`value()` returns the declared key or value represented by the guard.

## `AccessGuardMut`

`value()` returns the declared value. `insert(value)` returns `Result<(), StorageError>`.

## `TypeName`

`TypeName::new(name)` accepts a `&str` and returns a `TypeName`.

## `DatabaseError`

The error forms include `DatabaseError::DatabaseAlreadyOpen` for an incompatible open, `DatabaseError::Storage(StorageError::Io(error))` for an I/O failure, `DatabaseError::Storage(StorageError::Corrupted(details))` for corruption, `DatabaseError::UpgradeRequired(version)` for a database requiring an upgrade, `DatabaseError::RepairAborted` for cancelled repair, and `DatabaseError::TransactionInProgress` for a transaction conflict. The contained I/O error exposes `kind()`; missing storage, invalid input, and permission denial use `std::io::ErrorKind::NotFound`, `InvalidData`, and `PermissionDenied`, respectively.

## `TransactionError`

The error forms include `TransactionError::Storage(error)` for a storage failure and `TransactionError::ReadTransactionStillInUse(transaction)` for a read transaction still in use.

## `StorageError`

The error forms include `StorageError::Io(error)` for an I/O failure, `StorageError::Corrupted(details)` for corruption, `StorageError::ValueTooLarge(length)` for oversized data, `StorageError::DatabaseClosed` for a closed database, `StorageError::Unsupported` for an unsupported storage operation, and `StorageError::PreviousIo` for a previous I/O failure. An I/O error exposes `kind()`.

## `CommitError`

The error forms include `CommitError::TransactionPoisoned` for a transaction that cannot commit and `CommitError::Storage(error)` for a storage failure.

## `Error`

The matched error forms include `velnora::Error::Io(error)`, `velnora::Error::PreviousIo`, and `velnora::Error::Corrupted(details)`. The type implements `From<TransactionError>`, `From<TableError>`, `From<StorageError>` and `From<CommitError>`.

## `BackendError`

`BackendError::Io(error)` wraps an I/O error and `BackendError::Unsupported` is a lock-operation error form.

## `io`

`velnora::io::Error` is the error type for `StorageBackend` I/O methods. `velnora::io::Error::other(message)` constructs an error. With standard-library support it is `std::io::Error`.

## `PythonDatabase`

`velnora.Database.create(path)` accepts a filesystem path and returns a database object. Failures are catchable as `velnora.StorageError` or `velnora.DatabaseAlreadyOpen` as applicable.

`db.begin_write()` returns a write transaction usable as a Python context manager.

The Python binding has a Cargo manifest at `crates/velnora-python/Cargo.toml` with a `cdylib` library target named `velnora`.

## `PythonWriteTransaction`

The write transaction supports the `with` statement. A refused context entry raises an exception catchable as `velnora.TransactionError`.

A storage failure during context exit raises an exception catchable as `velnora.StorageError`.

## `HistoricalInput`

# Historical database input

`Database::open(path)` and `Database::create(path)` consume an existing file through the following historical binary shell. This describes input bytes, including the release-2.6.0 format-3 representation; it does not prescribe the representation of newly created or subsequently committed files. Offsets are zero based, ranges exclude their end, and lengths count bytes. Fields are packed without implicit native alignment. All multibyte integers, including checksums, are little endian. Text fields are UTF-8 without terminators. Padding and unused fields are not content.

## File framing and version carrier

The first nine bytes are hexadecimal `72 65 64 62 1a 0a a9 0d 0a`. The fixed header occupies bytes 0..64; commit slots occupy 64..192 and 192..320. The super-header occupies 512 bytes rounded up to a multiple of the stored page size. The remainder consists of regions.

| Header offset | Width | Field |
| --- | --- | --- |
| 0 | 9 | Magic bytes |
| 9 | 1 | Flags: bit 0 primary-slot index; bit 1 recovery required; bit 2 two-phase commit |
| 10 | 2 | Padding |
| 12 | 4 | Base page size P |
| 16 | 4 | Region header size H, in base pages |
| 20 | 4 | Maximum data pages M per region |
| 24 | 4 | Full-region count |
| 28 | 4 | Data-page count in the trailing partial region (zero if absent) |
| 32 | 32 | Unused |

Each slot has the following layout relative to its own beginning. A root descriptor is 32 bytes: page number u64, checksum u128, logical entry count u64. A zero null marker means there is no root, regardless of its descriptor bytes; nonzero means present.

| Slot offset | Width | Field |
| --- | --- | --- |
| 0 | 1 | File format version |
| 1 | 1 | User-catalog root present |
| 2 | 1 | System-catalog root present |
| 3 | 1 | Former freed-root marker, unused in format 3 |
| 4 | 4 | Padding |
| 8 | 32 | User-catalog root descriptor |
| 40 | 32 | System-catalog root descriptor |
| 72 | 32 | Former freed-root descriptor, unused in format 3 |
| 104 | 8 | Committed transaction identifier |
| 112 | 16 | Slot checksum |

Slot checksum is the standard XXH3 128-bit hash, seed zero, of exactly the first 112 slot bytes, serialized as a little-endian u128 (low 64 bits first). This identifies a standard wire checksum, not a required implementation dependency. Root and child checksums use that same hash on the used portion of their page, excluding allocation-tail padding: through the final value end for a leaf or final key end for a branch.

The primary slot is identified by flag bit 0. With two-phase flag bit 2 set, the primary slot is authoritative and its invalid checksum is corruption. Otherwise a checksum-valid slot with the greatest transaction identifier is selected; equal identifiers retain the indicated primary. A bad primary can fall back to a valid secondary. A slot whose referenced tree fails checksum verification is not a complete committed snapshot; the other complete slot is the recovery candidate. The recovery flag records that a writer did not close cleanly; stored mutable region counts may then be stale. The immutable region geometry and file length delimit the regions. H is the region-header page count stored at header offset 16, including for format 3; it may be nonzero. Each region reserves H times P bytes before its data pages. Those bytes remain part of the file layout even when their contents are unused. Neither region-header bytes nor unused fields contain user records.

Versions are carried at offset zero in both slots, including in older files; this carrier is independent of slot payload checksums. An upgrade refusal is represented at the API by `DatabaseError::UpgradeRequired(version)`; an unrecognized-version refusal is represented by `DatabaseError::Storage(StorageError::Corrupted(_))`. Version 3 carries the records described below. Error text is not fixed.

## Page references and records

A serialized page number is a u64: bits 59..63 hold order O, bits 20..39 hold region R, and the lowest (20-O) bits hold index I; the other bits are reserved and ignored. Its allocation length is P times 2^O. Using P, H and M from the file header, its file offset is the super-header length plus R times (H+M) times P, plus H times P, plus I times P times 2^O. All regions except a partial trailing one have their full data extent. A root's logical count is metadata, not a byte length.

The catalog trees have variable-width keys and values. Their keys are table names in UTF-8; their values are table descriptors. Each table descriptor supplies the widths for its data pages. Fixed width zero is distinct from variable width.

A leaf begins with type byte 1, one reserved byte, and entry count N as u16. This is followed by N u32 key-end offsets only if keys are variable width, then N u32 value-end offsets only if values are variable width. All offsets are absolute within this page. Key bytes for all entries follow, then value bytes for all entries, with no intervening alignment padding in this historical representation. The first key begins immediately after the offset arrays; subsequent keys begin at the previous key's end. The first value begins at the last key's end; subsequent values begin at the previous value's end. For a fixed-width side, the successive ends are implied by its width instead of an offset array. Bytes after the last value are outside the record area.

A branch begins with type byte 2, one reserved byte, key count N as u16, and four padding bytes. Next are N+1 u128 child checksums, then N+1 u64 child page numbers, then N u32 absolute key-end offsets if keys are variable width, then N key byte strings. Fixed-width keys instead have their ends implied by width. There is no additional alignment padding. Child pointers and checksums have matching indices. Each key separates the child before it from the child after it; the children in index order describe the record order. Routing keys are not additional records.

A normal table descriptor is the following concatenation, without padding:

| Relative offset | Width | Field |
| --- | --- | --- |
| 0 | 1 | Table kind: 3 for normal table (4 denotes multimap) |
| 1 | 8 | Table logical length |
| 9 | 1 | Table root present |
| 10 | 32 | Table root descriptor |
| 42 | 1 | Key width present |
| 43 | 4 | Fixed key width, meaningful only if present |
| 47 | 1 | Value width present |
| 48 | 4 | Fixed value width, meaningful only if present |
| 52 | 4 | Key alignment (historical value 1) |
| 56 | 4 | Value alignment (historical value 1) |
| 60 | 4 | Length L of serialized key type identity |
| 64 | L | Key type identity |
| 64+L | remainder | Value type identity |

The user-catalog root describes application tables; the system-catalog root describes metadata tables using the same framing. Table-root descriptors have the same 32-byte representation as catalog roots. A missing table root represents no records.

## Historical type identities and values

A persisted type identity is a one-byte classification followed by its UTF-8 spelling, with its extent supplied by the enclosing descriptor. Release 2.6.0 uses classification 1 for built-ins and composites, and 2 for application-defined types. Composite spellings contain the constituent spelling, without its classification byte. Thus historical composites do not encode the stronger constituent distinction of new declarations. A borrowed fixed byte array and an owned byte array share the spelling `[u8;N]`, with N in decimal and no spaces. Application-defined leaf identities use the name supplied by the caller; their value bytes are those of that caller's `Value` declaration.

| Type spelling | Width | Value bytes |
| --- | --- | --- |
| `u8`, `u16`, `u32`, `u64`, `u128` | Bit width / 8 | Unsigned integer |
| `i8`, `i16`, `i32`, `i64`, `i128` | Bit width / 8 | Two's-complement integer |
| `f32`, `f64` | 4, 8 | IEEE-754 binary32, binary64 bit pattern |
| `bool` | 1 | 0 for false, 1 for true |
| `char` | 4 | Unicode scalar as u32 |
| `()` | 0 | Empty byte string |
| `&str`, `String` | Variable | UTF-8 bytes, no length prefix |
| `&[u8]` | Variable | Raw bytes, no length prefix |
| `[T;N]` | N times T's width if fixed, otherwise variable | Array representation below |
| `Option<T>` | T's width plus 1 if fixed, otherwise variable | Optional representation below |
| `Vec<T>` | Variable | Sequence representation below |
| `(T,U,...)` | Sum of widths if all fixed, otherwise variable | Tuple representation below |

Here T, U and N are placeholders in the spelling, replaced recursively by constituent names and the decimal array length. Tuple spellings have commas without spaces. The historical tuple implementation supports arities 1 through 12; the single-element spelling is `(T,)` and its bytes and width are exactly those of T.

An array of fixed-width elements is their bytes concatenated in element order. An array of variable-width elements begins with N u32 end offsets absolute within the array value, followed by concatenated element bytes. The first element begins after the offset array.

An optional value begins with a tag byte: 1 followed by T's bytes for presence; 0 for absence. An absent fixed-width optional additionally contains T's width of zero bytes; an absent variable-width optional contains only the tag. These historical option encodings have no niche representation.

A sequence begins with a variable-length unsigned element count, then the elements in order. Each variable-width element has its own byte-length prefix; a fixed-width element has no prefix. For these prefixes, values 0..253 use one byte; values 254..65535 use byte 254 followed by u16; larger lengths use byte 255 followed by u32. The integers after the marker remain little endian.

A tuple of fixed-width elements is their concatenated bytes. The historical variable-width tuple representation begins with a u32 byte length for every element except the last, including fixed-width elements, followed by concatenated element bytes; the last extends to the enclosing value's end. This historical encoding is distinct from the later variable-width tuple identity (classification 3) and its variable-length prefixes. The classification byte is part of type identity, not part of each value.

## Persistent savepoint input records

The system catalog uses the same UTF-8 table-name keys and descriptor framing. `persistent_savepoints` is a normal table with eight-byte unsigned identifier keys, numerically ordered, and variable-width snapshot values. `next_savepoint_id` has a zero-width unit key and an eight-byte next-identifier value. These system tables are identified by their catalog names; their descriptor type identities are opaque metadata.

A format-3 snapshot value is exactly 50 bytes:

| Offset | Width | Field |
| --- | --- | --- |
| 0 | 1 | Snapshot format version 3 |
| 1 | 8 | Savepoint identifier, also carried by the table key |
| 9 | 8 | Captured transaction identifier |
| 17 | 1 | Captured user-catalog root present (0 or 1) |
| 18 | 32 | Captured user-catalog root descriptor |

The captured root uses the same descriptor, catalog, table and value framing as the current user root. The captured transaction identifier is snapshot metadata. There is no captured system-catalog root or appended allocator payload in this format. Other system tables carry storage bookkeeping and are not additional savepoints. No system payload dictates the representation used after importing this input.
