# Velnora Full Product Requirements

Velnora is an embedded transactional key-value store for Rust applications, with persistent database files, ordered typed tables, and a limited Python interface.

### FP-01: Database files and lifecycle

- Creating a database at a missing file or an empty file initializes an empty database. Creating at an existing valid database opens its existing contents without replacing them.

- Opening an existing database requires an existing, nonempty database file. A missing file is refused as missing storage; an empty file or a non-database file is refused as invalid database input. Creation also refuses a nonempty non-database file rather than replacing it with an empty database.

- An intact database that has been closed cleanly can be opened for reading alone. Such access permits inspection of existing tables and records without creating tables or changing stored data.

- File access failures, including insufficient access permissions, remain observable as storage failures rather than successful database opens.

- Releasing a writable database handle with no surviving write transaction closes its storage and releases its exclusive claim on the file. The file can subsequently be opened again by a compatible participant.

### FP-02: Alternative storage and filesystem-free use

- A caller can supply storage instead of naming a filesystem file, or supply an already opened file. Supplied storage is byte-addressed: resizing grows it with zero-filled bytes, and database reads and writes stay within its allocated length; a storage write need not grow that length. Empty supplied storage is initialized as a database; supplied storage containing a valid database preserves its contents; other nonempty contents are refused as invalid database input.

- Explicitly selected memory-only storage supports transactional table reads and writes without a database file. Its contents belong to that live storage instance; a newly created independent instance starts empty and does not inherit another instance's records.

- Supplied storage failures are exposed to the caller. A failed writable opening releases the supplied storage, and completion of a database's lifetime releases that storage exactly once; database operations do not access it after release.

- The filesystem-free build supports transactional table reads and writes on supplied storage without the Rust standard library, provided allocation and atomic compare-and-swap are available and panics terminate the process. This build does not expose filesystem opening, read-only file opening, or the optional calendar, time, and UUID integrations. Combining this build with panic unwinding is refused as an unsupported build configuration.

### FP-03: Data values and ordered keys

- Built-in stored values preserve signed and unsigned integers of 8, 16, 32, 64, and 128 bits; the corresponding nonzero integer types; 32- and 64-bit floating-point values; booleans; characters; text; byte strings; and the empty value. Text can be supplied in borrowed or owned form. Empty text and empty byte strings remain distinct from an absent record.

- Supported values compose into optional values, fixed-length arrays, variable-length sequences, and tuples containing one through twelve elements. Compositions can be nested, and retrieval preserves element values, element order, lengths, and the distinction between an absent optional value and a present value.

- Built-in keys support the integer, nonzero integer, boolean, character, text, byte-string, and empty-value families. Optional values, fixed-length arrays, and tuples are keys when their constituent types are keys. Integers use numerical order, false precedes true, characters use character-code order, text and byte strings use lexicographic order, and arrays and tuples compare lexicographically using their constituents' orders. An absent optional key precedes every present optional key. Floating-point values and variable-length sequences have no built-in key support.

- Application-defined values can be stored and recovered using caller-provided reversible conversions and declared type identities. Application-defined keys additionally use the caller's total ordering for key equality, lookup, and ordered access.

- Inserting or replacing a record accepts key and value sizes up to 3 GiB each and a combined size up to 3.75 GiB, measured as the byte lengths of their stored representations, with one GiB equal to 1,073,741,824 bytes. Exceeding either individual limit or the combined limit is refused as oversized data without replacing the existing record. These limits also apply to a reserved value's requested byte length and to each association inserted into a multimap. Requesting conditional access to a record also refuses keys whose stored representations exceed the individual key limit.

- With the corresponding optional integrations enabled, values and keys also support calendar dates, times of day, date-times without an offset, date-times with a fixed offset, fixed time offsets, and UUIDs. Retrieval preserves calendar and time components, fractional seconds, fixed offsets, and identifier values. Date and time keys use chronological order, date-times with offsets compare by their represented instants, fixed offsets compare by their signed offset in seconds, and UUIDs compare by their unsigned identifier values.

### FP-04: Atomic write transactions

- A write transaction reads its own table and record changes. Committing publishes its changes across all affected tables together; subsequent transactions observe the complete committed changes. Aborting, or releasing an unfinished transaction without committing it, discards its changes.

- Only one write transaction on an open database handle can be active at a time. A request for another waits until the active transaction commits, aborts, or is released, and then may proceed.

- A live write transaction remains usable after its originating database handle is released. The database remains open until that transaction finishes, preserving its applicable file-sharing restrictions; finishing it completes the deferred database close.

- If a retention or extraction predicate panics, or a table rename or deletion encounters a storage failure, that transaction cannot commit any of its changes. A failed savepoint restoration cannot result in a successful commit containing only part of the restoration. In these cases, a refused commit discards the transaction's changes; another write transaction can begin unless a storage failure or database corruption independently prevents it.

### FP-05: Named typed tables

- A database holds independently named ordinary tables and multimap tables in one shared namespace. Opening a missing table for writing creates an empty table of the requested kind and key and value types; opening a missing table for reading fails as table not found. Empty table names are refused as invalid definitions.

- Existing tables preserve their declared kind and key and value type identities. Opening an ordinary table as a multimap or a multimap as an ordinary table is refused as the wrong table kind, even when the requested types also differ. For the correct table kind, incompatible key or value identities are refused as a type mismatch. With matching identities, changing either type's fixed byte width, or changing between fixed and variable width, is refused as a changed type definition.

- A transaction lists the names of its ordinary tables separately from the names of its multimap tables. A read transaction can inspect a listed table's entry count and storage usage without providing its key and value types.

- A write transaction can rename an existing table while preserving its contents and type. Renaming or deleting through the wrong table kind is refused as the wrong table kind. A rename with a missing source is refused as table not found, regardless of its destination. For an existing source of the requested kind, an occupied destination of the same kind is refused as table already exists; a destination of the other kind is refused as the wrong table kind. Renaming an existing table to its own name succeeds without changing it, subject to the live-handle restriction.

- Deleting a table removes its name and contents and indicates whether the table existed. Deleting a missing table reports that nothing existed; subsequently creating that name starts an empty table.

- A write transaction refuses a second simultaneous writable opening of the same table as already open, taking precedence over kind or type mismatches. Renaming or deleting a table that still has a separate live writable handle is also refused as already open, including a rename to the same name. Relinquishing that handle permits the operation when its other conditions are met.

### FP-06: Commit durability and crash recovery

- The default commit policy is immediate durability. On storage that honors successful persistence requests, a successfully completed commit remains available after closing and reopening the database and after abrupt process termination.

- In exclusive-writer operation, a caller may instead select non-durable commits. Such commits become visible to subsequent transactions on that database, but survival of an abrupt termination is not promised until a later immediately durable commit persists them. A clean database close also preserves successfully committed non-durable changes.

- With default recovery handling, writable reopening after abrupt process termination during ordinary database updates recovers a consistent committed state. An interrupted transaction is recovered as a whole committed transaction or as no transaction, never as a mixture of its changes across records or tables.

- A storage failure during commit is reported as a failure even when the transaction has already become persistent. Recovery may retain the complete transaction or the preceding complete state; the failed commit does not imply rollback. Further write transactions on that failed database session are refused until the database is closed and reopened.

### FP-07: Snapshot reads and shared thread access

- A read transaction observes the database state committed when that transaction begins. Uncommitted writes and commits made after it began do not change its table contents or table listings.

- Multiple read transactions may coexist with each other and with a write transaction. An idle live reader does not prevent a writer from completing a commit, and an idle live writer does not prevent a reader from obtaining the previously committed state.

- Applications can use a database across threads. Reads on separate threads preserve their snapshots, and separate tables opened in one write transaction can be changed on separate threads and committed together.

- Read-only table handles remain usable after the originating read-transaction variable is released. Callers can obtain independently retained values and traversals that preserve their snapshot after the table and originating transaction variables are released, including retained values yielded by a traversal after that traversal is released, while the database remains open.

- An explicit request to close a read transaction is refused as still in use while a table or independently retained result keeps that transaction alive. Closing succeeds after those results have been released.

- With read caching disabled, closing a writable database invalidates outstanding read transactions: subsequent database reads through them fail as database closed. When a write transaction has deferred the close, those reads remain usable until that write transaction finishes by commit, abort, or release.

### FP-08: Multi-process database sharing

- Linux file-backed access offers three sharing regimes: exclusive writer, single writer, and multi-writer. Exclusive writer is the default: one writable participant excludes all other database opens, while multiple read-only participants may coexist and exclude writable opens.

- Single-writer sharing permits one writable process and concurrent read-only processes. A second writable participant is refused as already open. Multi-writer sharing permits multiple writable processes and read-only processes, but only one write transaction may be active across them; another write request waits until the current write transaction finishes. Writable participants using single-writer and multi-writer sharing cannot coexist.

- Shared-file regimes extend snapshot reads to separate processes: new read transactions observe commits completed by another participant before they begin, while existing read transactions retain their earlier contents as writers continue updating and deleting data. Each new write transaction in multi-writer sharing starts from the latest completed committed state, preserving preceding participants' changes.

- Single-writer and multi-writer sharing refuse selection of non-durable commits as unsupported. Their successful commits are persistent before those commits become visible to other participants.

- Process termination releases that process's participation restrictions. A surviving or subsequently opened writable participant can continue after recovery without exposing partially committed records, and a surviving read transaction retains its prior snapshot.

- Shared-file regimes are refused as unsupported when supplied storage does not provide the required sharing operations. Selecting them does not silently substitute exclusive-writer access.

### FP-09: Single-value records and conditional updates

- An ordinary table associates at most one value with each key according to the key's equality relation. Lookup returns that value or distinguishes a missing record. Insertion adds a missing key or replaces an existing value and returns the preceding value when one existed. Removal returns and deletes the preceding value, or distinguishes that the key was absent.

- A table reports its exact number of records and whether it is empty.

- A caller can obtain a writable view of an existing value, read its current value, and replace it with a value of the same declared type, including a differently sized value. Requesting that view for a missing key reports absence.

- Key-based conditional editing distinguishes occupied from vacant entries, exposes the requested key in either case, and can insert a supplied initial value only when the entry is vacant. A caller-provided initializer, optionally given the key, is evaluated only for a vacant entry; an occupied entry retains its value when only initialization is requested.

- Conditional modification applies the caller's update only to an occupied entry and preserves vacancy otherwise. An occupied entry can be read, replaced while returning its previous value, or removed while returning its value or its key and value together. Failures returned by a caller-provided update remain observable.

- For byte-string values and application-defined values supporting writable storage views, a caller can reserve a requested value length and fill the returned writable region. Its length equals the requested length, and the completed contents become the record's value; reserving for an existing key replaces that value.

### FP-10: Ordered scans and predicate removal

- Ordinary-table traversal returns key-value records in key order. A range can have inclusive, exclusive, or absent lower and upper bounds, and contains exactly the keys satisfying both bounds.

- A traversal can consume records from its ascending or descending end, including alternating ends, without yielding the same record twice. Exhaustion yields no further records. Independently retained read-only traversals can be cloned so that consuming one clone does not advance the other.

- A caller can inspect the least or greatest key-value record without removing it, or remove and return that extremal record in a write transaction. An empty table reports absence and remains empty.

- Retention over the whole table or a bounded range deletes exactly the records for which the caller's predicate returns false. Records outside the selected range remain unchanged.

- Predicate-based extraction over the whole table or a bounded range returns and removes the records for which the caller's predicate returns true, in either traversal direction. Only records actually returned are removed; stopping or explicitly closing extraction leaves unread records in the table and does not evaluate their predicates. Explicit closing exposes failures in completing the removals.

- A table traversal that encounters a storage failure while reading continues to report failure on subsequent traversal requests from either end, even after the storage recovers, instead of resuming with records beyond the data it could not read.

### FP-11: Positioned table cursors

- A cursor identifies a gap between ordinary-table records. An inclusive lower bound positions it before the least key greater than or equal to the bound; an exclusive lower bound positions it before the least strictly greater key; an absent lower bound positions it before all records. If no key qualifies, the gap is after all records.

- An inclusive upper bound positions a cursor after the greatest key less than or equal to the bound; an exclusive upper bound positions it after the greatest strictly smaller key; an absent upper bound positions it after all records. If no key qualifies, the gap is before all records.

- A cursor can inspect either adjacent record without moving. Moving forward returns the following record and moves past it; moving backward returns the preceding record and moves before it. At the corresponding table edge, inspection or movement reports absence and does not move the gap.

- A writable cursor inserts only keys strictly between its current neighbors, with an absent neighbor imposing no limit on that side. A key equal to a neighbor or outside the gap's order is refused as unordered without changing the table. Oversized data is refused as oversized even when its key also violates the gap's ordering. The caller can choose whether the gap ends up immediately before or immediately after the new record.

- A writable cursor removes and returns either adjacent record while leaving its gap between the removed record's former neighbors. At an edge with no record on the requested side, removal reports absence. Cursor inspection, movement, and removal observe records previously inserted through that cursor.

- Successfully closing a writable cursor leaves every accepted insertion in the transaction's table. If completing its changes fails, that failure is exposed through closing or the transaction's subsequent refusal to commit, so accepted insertions cannot be silently lost in a successful commit.

### FP-12: Multimap associations

- A multimap associates each key with a set of distinct values, using the declared key order for keys and the declared value order for value equality and ordering. Inserting an association reports whether that exact association already existed; repeating it does not add another copy. A lookup for a key with no associations yields an empty collection.

- A key's associated values are returned in ascending value order and can also be consumed from the descending end without duplication. The collection reports how many values remain after consumption from either end.

- Multimap traversal visits keys in ascending or descending key order and returns each visited key's collection of values. Inclusive, exclusive, and absent range bounds restrict which keys are visited, and alternating traversal ends does not repeat a key.

- Removing one association reports whether it existed and leaves other associations unchanged. Removing every association for a key returns the removed values in value order and removes that key's associations even if the returned collection is not fully consumed. Removed values already obtained by a caller remain readable after their collection is released.

- A multimap's entry count is the number of distinct key-value associations, rather than the number of keys, and its empty state means that no associations remain.

### FP-13: Savepoints and rollback

- A write transaction can capture the database state it began with before successfully opening any data table, attempting to rename or delete any data table, or successfully restoring a savepoint in that transaction. After any of those actions, capture is refused as an invalid savepoint request; a failed rename or deletion attempt also prevents capture. Creating or deleting another savepoint alone does not prevent capture.

- In exclusive-writer and single-writer sharing, an ephemeral savepoint remains usable while its retained handle lives and can restore its captured table definitions and records in a later write transaction. Multi-writer sharing refuses ephemeral savepoints as unsupported, even after actions that would otherwise make capture invalid.

- Persistent savepoints survive a committed creation and database reopening. A caller can list them, retrieve one by its identity, and delete one while distinguishing an existing savepoint from a missing one. Retrieving a missing persistent savepoint fails as invalid.

- Restoring a valid savepoint replaces the write transaction's table definitions and contents with its captured state, including undoing changes already made in that transaction. Committing publishes the restored state; aborting leaves the preceding committed database state in place. A still-valid savepoint can be restored more than once.

- Restoring a savepoint makes savepoints created after it invalid within the restoring transaction. Committing preserves that invalidation; aborting makes those previously valid savepoints usable again. A savepoint from another database handle, a deleted savepoint, or a persistent savepoint whose creation was aborted is refused as invalid. Reuse of a persistent identity after an aborted creation does not make an old handle valid again. Invalidity takes precedence over a conflicting durability restriction on restoration.

- Persistent savepoint creation and deletion follow the surrounding transaction's commit or abort. Aborting creation removes the new persistent savepoint; aborting deletion keeps the previously committed savepoint available.

- Creating or deleting persistent savepoints requires immediate durability, including deletion of a missing savepoint. For creation, this durability requirement takes precedence over actions that would otherwise make capture invalid. Restoring an older valid savepoint also requires immediate durability when newer persistent savepoints would be removed. After a transaction creates or deletes persistent savepoints, reducing its durability is refused as a persistent-savepoint conflict, taking precedence over the shared-file restriction on non-durable commits.

### FP-14: Integrity checking and controlled repair

- Explicit integrity checking of an intact database reports it as already intact and preserves its table definitions and records. The check validates the current table definitions and records in backing storage.

- Integrity checking is refused as a transaction-in-progress conflict while the calling database handle has a live read transaction, write transaction, or ephemeral savepoint. Independently retained read results also keep this conflict active until released.

- Integrity checking preserves and makes persistent the latest non-durable committed state when the database storage and file length remain intact. A check that fails because of an actual backend I/O failure leaves the database unable to start write transactions until it is closed and reopened. Refusal because of a live transaction or ephemeral savepoint does not disable later writes.

- In shared-file operation, integrity checking waits for another participant's active write transaction to finish and prevents another write transaction from proceeding until checking completes. Existing read transactions in other participants retain their snapshots and do not themselves prevent checking an intact database.

- Recovery needed for writable opening offers the caller progress notifications and an opportunity to cancel. Cancellation overrides automatic recovery and makes opening fail as repair aborted. Progress estimates during an unfinished repair are at least zero and less than one, where one denotes completion. With exclusive-writer access and default commit settings, writable opening of a database whose writable participant ended without closing it after committing requires recovery. A newly initialized database or a database closed cleanly without damage does not request a repair.

### FP-15: Storage usage inspection

- An ordinary table reports user-data storage as the sum of the stored byte lengths of its current keys and values, excluding indexing and other metadata. Whole-database user-data reporting includes all its user tables rather than only the last table accessed. Both the multimap's and the whole database's reported user-data storage increase as distinct values are added to a fixed key.

- Table-level storage usage reflects that table's current transaction view. After writable table handles are released, database-wide reporting reflects their completed changes within the write transaction.

### FP-16: Database compaction

- Compaction preserves current table definitions and records and never increases database-file length.

- For otherwise identical workloads with identical database settings, one ordinary table, the same surviving records, and no retained transactions or savepoints, a tenfold increase in the number of equal-sized records inserted and then deleted increases the compacted database-file length by less than a factor of two. File length is measured after clean closing. This bound applies when the deleted key and value bytes in the smaller workload exceed the cleanly closed file length of a database created with only that table and the surviving records.

- The compacted database remains readable after closing and reopening and accepts subsequent transactions.

- A persistent savepoint prevents compaction with a persistent-savepoint conflict. Without persistent savepoints, a live ephemeral savepoint prevents it with an ephemeral-savepoint conflict. Without either kind of savepoint, a live read or write transaction on the calling handle prevents it with a transaction-in-progress conflict. A snapshot retained by another shared-file participant also prevents compaction with a transaction-in-progress conflict.

### FP-17: Application-defined record support

- A caller can request automatic stored-value support for an application-defined struct whose fields already support stored values. Named-field, tuple-field, and fieldless structs are supported, including structs with borrowed fields. Storing and retrieving them preserves every field, and such structs can be nested as fields of other supported structs.

- A supported struct with a caller-supplied total order can also receive automatic key support. Database key comparison follows that struct's supplied order rather than the order of its stored bytes.

- Automatic stored-value support refuses enums, unions, and structs with type or constant generic arguments as unsupported definitions. Automatic key support refuses enums and unions. Unsupported field types prevent automatic support rather than being silently omitted.

- Automatically supported structs retain distinct persisted identities when their field identities differ, including when a field is application-defined but shares a textual type name with a built-in type. Newly written tables of those distinct structs cannot be opened interchangeably and fail with a type mismatch.

### FP-18: Persisted data compatibility

- Existing databases in the version 3 file format written by release 2.6.0 remain readable for the built-in integer, floating-point value, text, byte-string, empty-value, optional, array, single-field or fixed-width tuple, and sequence capabilities that release supports. Existing persistent savepoints in those files remain available for restoration and deletion. File format versions 1 and 2 are refused as requiring an upgrade rather than being silently rewritten; any file format version other than 1, 2, or 3 is unrecognized and refused as corrupt database input, also without rewriting the file.

- Borrowed and owned fixed-length byte arrays of the same length can open the same array table. Equivalent declarations preserve the same keys and values across reopening.

- Newly written composite types distinguish application-defined constituents from built-in constituents with the same textual type name. This distinction applies to optional values, sequences, arrays, and tuples and prevents opening one as the other. Composites written by release 2.6.0 in the version 3 file format remain readable under their original declarations except for tuples of multiple fields with a variable-width representation; this stronger distinction is required for newly written tables and does not disambiguate identities already conflated by that older release.

- Selecting the experimental alternative for optional values changes the persisted type identity of optional borrowed text, owned text, booleans, and characters. Tables written without that mode are refused under the changed declaration as type mismatches. A legacy-compatible declaration reads their original values, including through nested compositions, so callers can copy those values into newly declared tables without losing absence or presence distinctions.

### FP-19: Python database and transaction contexts

- Python callers can create or reopen a database at a filesystem path. Missing and empty files become databases, existing databases are preserved, and nonempty non-database files fail as invalid database input through a catchable storage failure.

- Python callers can begin write transactions and use them as contexts. Normal context completion succeeds; an exception leaving the context continues propagating the original exception when transaction finalization succeeds. A storage failure during normal context completion is exposed as a catchable failure. Sequential contexts on the same database remain usable after successful finalization.

- A Python transaction keeps its database open even if the caller retains no separate database reference. Releasing an unfinished transaction releases its participation; completing a transaction releases its claim on the database even when the finalized transaction object remains alive.

- Re-entering a finalized Python transaction, or entering another context with that same transaction while its first context is active, is refused as an unusable transaction through a catchable transaction failure.
