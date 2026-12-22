# Interface Contract

JavaScript callers use ES-module imports from `./javascript/dist/mjs/entrypoints/fullfat_node.js`, resolved from the product root.

Rust callers use the crate `quorvella`. The `rust/target/debug/deps` directory contains one `libquorvella-*.rlib` and its link dependencies, usable by Rust 2021 callers. The same directory also contains a `libserde_json-*.rlib` compatible with the crate's serde serialization. The C static library is `rust/target/debug/libquorvella_core.a`. The Cargo workspace manifest is `rust/Cargo.toml`; the C package is `quorvella-c`, with the `quorvella/utf8-indexing` feature available for its UTF-8 configuration.

The command-line executable is `rust/target/debug/quorvella`, invoked from the product root. Its result channel is stdout or the requested output file; diagnostics use stderr. Command success exits 0; the documented data and file-operation refusals exit 1 and carry a nonempty diagnostic on stderr. Text interchange uses UTF-8; document, change, bundle, and synchronization payloads are bytes.

For Rust identity values, `{:?}` Debug rendering is stable for equal values across saving and loading.

Complete saved document bytes have an initial chunk with this prefix (zero-based byte offsets): `[0..4: <format identifier: four bytes>][4..8: <checksum: four bytes>][8..: <remaining framing and document payload>]`. The checksum field is separate from the remaining framing and payload.

## `VLMbyteSpan`

The exchanged C struct is `typedef struct { const unsigned char *src; size_t count; } VLMbyteSpan;`. src addresses the bytes and count is the byte count. Text bytes are UTF-8 and are read using the count.

## `VLMcreate`

`VLMresult *VLMcreate(const VLMactorId *actor_id);`

Accepts NULL for the supplied actor argument. The successful result contains a document item accessible through VLMitemToDoc.

## `VLMdoc`

Opaque C document handle, passed through VLMdoc pointers.

## `VLMitem`

Opaque C item handle obtained from a result. Conversion functions expose its document or string value; VLMitemObjId exposes an object handle.

## `VLMitemObjId`

`const VLMobjId *VLMitemObjId(const VLMitem *item);`

Returns the object identity handle.

## `VLMitemToDoc`

`bool VLMitemToDoc(VLMitem *item, VLMdoc **value);`

On success returns true and writes the document handle through value.

## `VLMitemToStr`

`bool VLMitemToStr(const VLMitem *item, VLMbyteSpan *value);`

On success returns true and writes the UTF-8 string byte span through value.

## `VLMlistPutObject`

`VLMresult *VLMlistPutObject(VLMdoc *doc, const VLMobjId *obj_id, size_t pos, bool insert, VLMobjType obj_type);`

pos is the list position; insert is the insertion selection. The text object-type code is 3. The successful result contains the created object handle through VLMitemObjId.

## `VLMmapPutObject`

`VLMresult *VLMmapPutObject(VLMdoc *doc, const VLMobjId *obj_id, VLMbyteSpan key, VLMobjType obj_type);`

Accepts the UTF-8 map key as an VLMbyteSpan. The object-type codes used here are 1 for a list and 3 for text. The successful result contains the created object handle through VLMitemObjId.

## `VLMobjId`

Opaque C object handle, passed through const VLMobjId pointers. A NULL object pointer denotes the document root.

## `VLMobjSize`

`size_t VLMobjSize(const VLMdoc *doc, const VLMobjId *obj_id, const VLMitems *heads);`

Accepts NULL for the current-revision heads argument. Returns the object length in its configured indexing units.

## `VLMresult`

Opaque C result handle returned by the C operations; accessed through VLMresultStatus and VLMresultItem and released through VLMresultFree.

## `VLMresultFree`

`void VLMresultFree(VLMresult *result);`

Releases the result handle and its owned values. Extracted handles and byte spans remain borrowed from their owning result.

## `VLMresultItem`

`VLMitem *VLMresultItem(VLMresult *result);`

Returns the result item handle.

## `VLMresultStatus`

`VLMstatus VLMresultStatus(const VLMresult *result);`

The success status is represented by integer 0.

## `VLMspliceText`

`VLMresult *VLMspliceText(VLMdoc *doc, const VLMobjId *obj_id, size_t pos, ptrdiff_t del, VLMbyteSpan text);`

pos is the text position, del is the signed deletion amount, and text carries UTF-8 insertion bytes. Returns an operation result.

## `VLMtext`

`VLMresult *VLMtext(const VLMdoc *doc, const VLMobjId *obj_id, const VLMitems *heads);`

Accepts NULL for the current-revision heads argument. The successful result contains a string byte span accessible through VLMitemToStr.

## `Counter`

`new Counter(value?: number)`

A stored counter is an instanceof Counter with value: number. It exposes increment(delta?: number) and decrement(delta?: number). Adjustment refusals throw an Error. Numeric coercion and JSON.stringify expose the numeric counter value.

## `Float64`

`new Float64(value: number)`

A numeric storage choice for assignment; reading the assigned location returns the numeric scalar.

## `ImmutableString`

`new ImmutableString(value: string)`

A stored immutable string exposes toString() → string.

## `Int`

`new Int(value: number)`

A numeric storage choice for assignment. Invalid numeric-choice refusals throw RangeError; reading the assigned location returns the numeric scalar.

## `Uint`

`new Uint(value: number)`

A numeric storage choice for assignment. Invalid numeric-choice refusals throw RangeError; reading the assigned location returns the numeric scalar.

## `addCommits`

`addCommits(doc: Doc, commits: {head: string, parents: string[], bytes: Uint8Array}[], options?: {patchCallback?: function}) → Doc`

Returns the updated document. Inconsistent-commit refusals throw RangeError. The patchCallback form is described under diff.

## `addFragments`

`addFragments(doc: Doc, fragments: object[], options?: {patchCallback?: function}) → Doc`

Each supplied fragment has the fields described under getFragments. Returns the updated document. The patchCallback form is described under diff.

## `anonymize`

`anonymize(doc: Doc) → Doc`

Returns the separate anonymized document root.

## `applyChanges`

`applyChanges(doc: Doc, changes: Uint8Array[], options?: {patchCallback?: function}) → [Doc]`

Returns a one-element array containing the updated document. Change-data refusals throw RangeError. The patchCallback form is described under diff.

## `applyPatches`

`applyPatches(doc: object | Doc, patches: Patch[])`

Patch records use the fields described under diff. For this entry, `del` paths end with a numeric sequence position. The supplied ordinary data or editable document is mutated. Patch-target refusals throw RangeError.

## `quorvella anonymize`

`rust/target/debug/quorvella anonymize [input_file] [--out output_file]`

Reads saved document bytes from input_file when supplied, otherwise stdin. Successful output is anonymized saved document bytes in output_file when --out is supplied, otherwise stdout.

## `quorvella examine-sync`

`rust/target/debug/quorvella examine-sync`

Reads encoded synchronization-message bytes from stdin. Successful stdout is one UTF-8 JSON document with heads: string[] (advertised revision), need: string[] (requested prerequisite identities), and changes: number[][] (encoded history chunks, each represented as an array of byte values).

## `quorvella export`

`rust/target/debug/quorvella export [--format json] [changes_file] [--out output_file]`

Reads saved document bytes from changes_file when supplied, otherwise from stdin. Successful output is a UTF-8 JSON object in output_file when --out is supplied, otherwise stdout. It carries string-keyed nested objects, arrays, strings, numbers, booleans, and null. The --format argument selects the interchange format by its `json` spelling.

## `quorvella import`

`rust/target/debug/quorvella import [--format json] [input_file] [--out changes_file]`

Reads JSON text from input_file when supplied, otherwise from stdin. Successful output is saved document bytes in changes_file when --out is supplied, otherwise stdout. The --format argument selects the interchange format by its `json` spelling.

## `quorvella`

The Rust crate exposes `AutoCommit`, `Quorvella`, `ReadDoc`, `ActorId`, `Author`, `ObjId`, `ObjType`, `Prop`, `ScalarValue`, `Value`, `Change`, `ChangeHash`, `ExpandedChange`, `QuorvellaError`, `TextEncoding`, `Cursor`, `CursorPosition`, `MoveCursor`, `Patch`, `PatchAction`, `PatchLog`, `LoadOptions`, `StringMigration`, `Bundle`, `AutoSerde`, and `ROOT`.

`quorvella::transaction` exposes `Transactable` and `CommitOptions`. `quorvella::marks` exposes `Mark` and `ExpandMark`. `quorvella::hydrate` exposes the detached value types; `hydrate_map!`, `hydrate_list!`, and `hydrate_text!` are root-exported macros. `quorvella::legacy` exposes `Op`, `OpType`, `Key`, `MarkData`, and `ObjectId`. The anonymization function is `quorvella::anonymize::anonymize`.

## `quorvella::ActorId`

`ActorId::from(bytes: Vec<u8>)` constructs an actor identity. ActorId supports Clone, equality, ordering, and Debug.

## `quorvella::Author`

`Author::from(bytes: Vec<u8>)` constructs an author identity. `as_borrowed() -> Author<'_>` gives its borrowed representation. Author supports Clone, equality, and Debug.

## `quorvella::AutoCommit`

Implements `ReadDoc`, `Transactable`, and `Clone`. The called inherent methods are:

| Signature | Returned information |
| --- | --- |
| new() -> AutoCommit | Document |
| new_with_encoding(encoding: TextEncoding) -> AutoCommit | Document with selected indexing representation |
| with_actor(self, actor: ActorId) -> Self | Document |
| get_actor(&self) -> &ActorId | Active writer identity |
| set_author(&mut self, author: Option<Author<'static>>) -> &mut Self | Document reference |
| get_author(&self) -> Option<&Author<'static>> | Active author association |
| get_authors(&self) -> &[Author<'static>] | Authors represented in history |
| get_author_for_actor(&self, actor: &ActorId) -> Option<Author<'_>> | Actor's author association |
| get_actors_for_author(&self, author: &Author<'_>) -> Vec<ActorId> | Author's actor identities |
| commit(&mut self) -> Option<ChangeHash> | Created change identity or None |
| commit_with(&mut self, options: CommitOptions) -> Option<ChangeHash> | Created change identity or None |
| empty_change(&mut self, options: CommitOptions) -> ChangeHash | Created change identity |
| get_heads(&mut self) -> Vec<ChangeHash> | Revision identities |
| get_changes(&mut self, have_deps: &[ChangeHash]) -> Vec<Change> | Encoded-history change objects |
| get_last_local_change(&mut self) -> Option<Change> | Last local change or absence |
| fork(&mut self) -> Self | Writable branch |
| fork_at(&mut self, heads: &[ChangeHash]) -> Result<Self, QuorvellaError> | Writable branch or error |
| merge(&mut self, other: &mut AutoCommit) -> Result<Vec<ChangeHash>, QuorvellaError> | Merge result |
| apply_changes(&mut self, changes: impl IntoIterator<Item = Change> + Clone) -> Result<(), QuorvellaError> | Import result |
| apply_changes_batch(&mut self, changes: impl IntoIterator<Item = Change> + Clone) -> Result<(), QuorvellaError> | Group import result |
| save(&mut self) -> Vec<u8> | Complete saved bytes |
| load(data: &[u8]) -> Result<Self, QuorvellaError> | Loaded document or error |
| load_with_options(data: &[u8], options: LoadOptions<'_>) -> Result<Self, QuorvellaError> | Loaded document or error |
| load_incremental(&mut self, data: &[u8]) -> Result<usize, QuorvellaError> | Import result |
| bundle<I: IntoIterator<Item = ChangeHash>>(&self, hashes: I) -> Result<Bundle, QuorvellaError> | Encoded bundle or error |
| diff(&mut self, before: &[ChangeHash], after: &[ChangeHash]) -> Vec<Patch> | Explicit revision patches |
| diff_incremental(&mut self) -> Vec<Patch> | Incremental patches |
| update_diff_cursor(&mut self) | Checkpoint operation |
| reset_diff_cursor(&mut self) | Checkpoint operation |

`get_change_by_hash` and collection reads are available through ReadDoc. Failure variants read by callers are described under QuorvellaError.

## `quorvella::AutoSerde`

`AutoSerde::from(&document)` accepts an AutoCommit reference. It supports serde serialization, including `serde_json::to_value`, to a JSON object containing the visible nested values.

## `quorvella::Quorvella`

Implements `ReadDoc`. The called inherent methods are:

| Signature | Returned information |
| --- | --- |
| new() -> Self | Document |
| with_actor(self, actor: ActorId) -> Self | Document |
| transaction(&mut self) -> Transaction<'_> | Editable transaction |
| transaction_at(&mut self, patch_log: PatchLog, heads: &[ChangeHash]) -> Result<Transaction<'_>, PatchLogMismatch> | Editable historical transaction or error |
| fork(&self) -> Self | Writable branch |
| merge(&mut self, other: &mut Self) -> Result<Vec<ChangeHash>, QuorvellaError> | Merge result |
| get_heads(&self) -> Vec<ChangeHash> | Revision identities |
| get_changes(&self, have_deps: &[ChangeHash]) -> Vec<Change> | History change objects |
| apply_changes(&mut self, changes: impl IntoIterator<Item = Change> + Clone) -> Result<(), QuorvellaError> | Import result |
| save(&self) -> Vec<u8> | Complete saved bytes |
| save_nocompress(&self) -> Vec<u8> | Uncompressed saved bytes |
| load(data: &[u8]) -> Result<Self, QuorvellaError> | Loaded document or error |
| rescue(data: &[u8]) -> Result<hydrate::Value, QuorvellaError> | Detached snapshot or error |

`get_change_by_hash` and collection reads are available through ReadDoc. Saved-data and rescue refusals use QuorvellaError::Load(_).

## `quorvella::QuorvellaError`

The error variants inspected by callers are:

| Variant | Meaning |
| --- | --- |
| InvalidObjId(String) | Unavailable object |
| InvalidOp(ObjType) | Incompatible collection operation |
| InvalidHash(ChangeHash) | Unavailable revision identity |
| DuplicateSeqNumber(u64, ActorId) | Inconsistent actor sequence history |
| MissingCounter | No counter target |
| InvalidCursor(Cursor) | Unresolvable cursor reference |
| InvalidCursorFormat | Invalid cursor representation |
| Load(_) | Invalid saved data |
| ChangeGraph(_) | Unavailable history for a bundle |

Supports equality and pattern matching on these variants and their exposed payloads.

## `quorvella::Bundle`

`Bundle::try_from(bytes: &[u8])` returns Result<Bundle, InvalidBundle>. Its methods are `bytes() -> &[u8]` (encoded bundle), `deps() -> &[ChangeHash]` (external dependencies), and `to_changes() -> Result<Vec<Change>, QuorvellaError>` (member changes). A parsing refusal returns Err.

## `quorvella::Change`

Change supports Clone. Its inspected methods are:

| Method | Information |
| --- | --- |
| hash() -> ChangeHash | Change identity |
| actor_id() -> &ActorId | Actor identity |
| author() -> Option<Author<'_>> | Author association |
| seq() -> u64 | Actor change sequence |
| deps() -> &[ChangeHash] | Dependencies |
| timestamp() -> i64 | Recorded timestamp |
| message() -> Option<&str> | Recorded message |
| extra_bytes() -> &[u8] | Application metadata |
| len() -> usize | Number of document edits |
| decode() -> ExpandedChange | Public expanded representation |

`Change::from(expanded: ExpandedChange)` constructs a change.

## `quorvella::ChangeHash`

Opaque change identity supporting Copy, Clone, equality, ordering, hashing, Debug, Display through to_string(), and parsing from its displayed string. Revisions pass these identities as slices or vectors. The displayed and parsed identity is a hexadecimal string encoding 32 bytes.

## `quorvella::Cursor`

Opaque sequence cursor supporting Clone. `to_bytes() -> Vec<u8>` and Display through `to_string()` provide serialized representations. `Cursor::try_from(&[u8])` and `Cursor::try_from(&str)` return Result<Cursor, QuorvellaError>. Parsing refusals use InvalidCursorFormat.

## `quorvella::CursorPosition`

`CursorPosition::Start` and `CursorPosition::End` select sequence boundaries. A usize position converts into CursorPosition for numeric positions.

## `quorvella::ExpandedChange`

Public expanded change fields are operations: Vec<legacy::Op>, actor_id: ActorId, hash: Option<ChangeHash>, seq: u64, start_op: NonZeroU64, time: i64, message: Option<String>, deps: Vec<ChangeHash>, extra_bytes: Vec<u8>, and author: Option<Author<'static>>. The nonzero starting coordinate supports get(); operations exposes len() and iteration. Fields can be supplied in a struct literal or edited on a decoded change.

## `quorvella::LoadOptions`

`LoadOptions::new()` constructs loading options. `migrate_strings(self, migration: StringMigration) -> Self` supplies the string-conversion selection.

## `quorvella::MoveCursor`

The explicit movement variant used by callers is `MoveCursor::Before`, passed to get_cursor_moving.

## `quorvella::ObjId`

Opaque object or assignment identity. Supports Clone, equality, Debug, and Display through to_string(). Its displayed object identity parses as legacy::ObjectId.

## `quorvella::ObjType`

The object-type variants used by callers are `ObjType::Map`, `ObjType::List`, and `ObjType::Text`. They support equality comparisons and are accepted by object-creation methods.

## `quorvella::Parents`

`path(self) -> Vec<(ObjId, Prop)>` returns the containing path as object/property pairs.

## `quorvella::Patch`

The inspected patch fields are obj: ObjId (target object) and action: PatchAction (represented edit).

## `quorvella::PatchAction`

The inspected variants are `PutMap {key: String, value: (Value, ObjId), ..}` for assignment, `DeleteMap {key: String}` for deletion, and `Increment {prop: Prop, value: i64}` for a counter adjustment.

## `quorvella::PatchLog`

`PatchLog::null() -> PatchLog` constructs the patch-log argument accepted by transaction_at.

## `quorvella::Prop`

`Prop::Map(String)` names a map property; `Prop::Seq(usize)` names a sequence index. Prop accepts conversion from &str and usize. `as_str() -> Option<&str>` exposes a map key.

## `quorvella::ROOT`

`ROOT: ObjId` is the root object handle, usable as an object argument and comparable with other ObjId values.

## `quorvella::ReadDoc`

The trait supplies collection reads on AutoCommit, Quorvella, and Transaction. In the signatures below, object accepts an ObjId or a reference to it; prop accepts string map keys or usize sequence indices, including Prop values.

| Entry and arguments | Result |
| --- | --- |
| get(object, prop) | Result<Option<(Value, ObjId)>, QuorvellaError> |
| get_at(object, prop, heads: &[ChangeHash]) | Result<Option<(Value, ObjId)>, QuorvellaError> |
| get_all(object, prop) | Result<Vec<(Value, ObjId)>, QuorvellaError> |
| object_type(object) | Result<ObjType, QuorvellaError> |
| length(object) | usize |
| length_at(object, heads: &[ChangeHash]) | usize |
| keys(object) | Iterator<Item = String> |
| values(object) | Iterator<Item = (Value, ObjId)> |
| map_range(object, range: impl RangeBounds<String>) | Iterator<Item = MapRangeItem> |
| list_range(object, range: impl RangeBounds<usize>) | Iterator<Item = ListRangeItem> |
| parents(object) | Result<Parents, QuorvellaError> |
| text(object) | Result<String, QuorvellaError> |
| marks(object) | Result<Vec<Mark>, QuorvellaError> |
| marks_at(object, heads: &[ChangeHash]) | Result<Vec<Mark>, QuorvellaError> |
| get_marks(object, index: usize, heads: Option<&[ChangeHash]>) | Result<MarkSet, QuorvellaError> |
| get_cursor(object, position: impl Into<CursorPosition>, at: Option<&[ChangeHash]>) | Result<Cursor, QuorvellaError> |
| get_cursor_moving(object, position: impl Into<CursorPosition>, at: Option<&[ChangeHash]>, move_cursor: MoveCursor) | Result<Cursor, QuorvellaError> |
| get_cursor_position(object, cursor: &Cursor, at: Option<&[ChangeHash]>) | Result<usize, QuorvellaError> |
| get_change_by_hash(hash: &ChangeHash) | Option<Change> |

A get result uses None for an absent location; the tuple contains the value and its object or assignment identity. get_all exposes competing values and their identities. Lengths and cursor positions are collection counts and positions. Range arguments use Rust range syntax or `(Bound, Bound)` with `Included`, `Excluded`, and `Unbounded`. A change lookup uses None for absence. An optional revision is passed as None for a current read or Some(&heads) for a selected read.

## `quorvella::ScalarValue`

Scalar forms used by callers are `ScalarValue::Null`, `Boolean(bool)`, `Str(string.into())`, `Bytes(Vec<u8>)`, `Int(i64)`, `Uint(u64)`, `F64(f64)`, `Counter(integer.into())`, and `Timestamp(i64)`. `ScalarValue::counter(i64)` constructs a counter. ScalarValue supports Clone, equality, and conversion from supported Rust scalar inputs, including strings and byte vectors.

## `quorvella::StringMigration`

The loading option variants are `StringMigration::ConvertToText` and `StringMigration::NoMigration`.

## `quorvella::TextEncoding`

`new_with_encoding` accepts `TextEncoding::Utf8CodeUnit`, `TextEncoding::Utf16CodeUnit`, `TextEncoding::UnicodeCodePoint`, and `TextEncoding::GraphemeCluster`.

## `quorvella::Value`

Collection reads return a Value and identity. `Value::from(value)` accepts a range item's value. Conversion methods are `to_scalar() -> Option<&ScalarValue>`, `to_objtype() -> Option<ObjType>`, `to_i64() -> Option<i64>`, `to_u64() -> Option<u64>`, `to_f64() -> Option<f64>`, `to_bool() -> Option<bool>`, and `to_str() -> Option<&str>`. Each conversion exposes the corresponding represented value or None.

## `quorvella::anonymize::anonymize`

`quorvella::anonymize::anonymize(doc: &Quorvella) -> Result<Quorvella, AnonymizeError>` returns a separate anonymized document.

## `quorvella::hydrate::Map`

The mutable detached map supports `get_mut(&mut self, key: &str) -> Option<&mut hydrate::Value>` and `insert(key: String, value: hydrate::MapValue)`.

## `quorvella::hydrate::MapValue`

The public fields supplied by callers are value: hydrate::Value and conflict: bool.

## `quorvella::hydrate::Value`

Detached snapshot values expose `hydrate::Value::Map(hydrate::Map)`, `List(hydrate::List)`, `Text(hydrate::Text)`, and `Scalar(ScalarValue)` variants. `hydrate::Value::scalar(value: impl Into<ScalarValue>)` constructs a scalar. `as_map(&mut self)` returns an optional mutable map reference. Values support equality and replacement.

## `quorvella::hydrate_list!`

`hydrate_list! { <value expression>, ... }` returns `hydrate::List`, accepting scalar and detached collection values.

## `quorvella::hydrate_map!`

`hydrate_map! { <key expression> => <value expression>, ... }` returns `hydrate::Map`, accepting nested detached collections and scalar values.

## `quorvella::hydrate_text!`

`hydrate_text! { <string expression> }` returns `hydrate::Text`.

## `quorvella::iter::ListRangeItem`

Each list range item exposes index: usize (current sequence position) and value: ValueRef. The value converts to Value using Value::from.

## `quorvella::iter::MapRangeItem`

Each map range item exposes key: Cow<str> and value: ValueRef. key is the map key and value converts to Value using Value::from. The value supports Clone.

## `quorvella::legacy::Key`

`Key::head()` constructs the sequence-head key used in an expanded operation.

## `quorvella::legacy::MarkData`

Struct-literal fields are name: a string accepting into(), value: ScalarValue, and expand: bool.

## `quorvella::legacy::ObjectId`

A displayed ObjId parses into legacy::ObjectId through Rust string parse(). ObjectId supports Clone.

## `quorvella::legacy::Op`

Public operation fields are action: legacy::OpType, obj: legacy::ObjectId, key: legacy::Key, pred: a predecessor collection accepting conversion from Vec<legacy::OpId>, and insert: bool. Operations are constructible through struct literals; their action is readable.

## `quorvella::legacy::OpType`

The consumed variants are `OpType::Put(ScalarValue)`, `OpType::MarkBegin(MarkData)`, and `OpType::MarkEnd(bool)`. Their variants and scalar payload variants can be inspected.

## `quorvella::marks::ExpandMark`

The explicit boundary policy used by callers is `ExpandMark::None`, passed to mark and unmark.

## `quorvella::marks::Mark`

`Mark::new(name: String, value: impl Into<ScalarValue>, start: usize, end: usize) -> Mark` constructs a mark. A returned mark exposes start: usize and end: usize, `name() -> &str`, and `value() -> &ScalarValue`.

## `quorvella::marks::MarkSet`

`iter()` returns an iterator of `(&str, &ScalarValue)` name/value pairs for effective marks.

## `quorvella::transaction::CommitOptions`

`CommitOptions::default()` constructs commit options. Builder calls `with_message(message: impl Into<String>) -> Self` and `with_time(time: i64) -> Self` supply change metadata.

## `quorvella::transaction::Transactable`

Mutation methods are available on AutoCommit and Transaction. object accepts an ObjId or reference; prop accepts string keys, usize indices, or Prop. Scalar inputs support conversion into ScalarValue.

| Entry and arguments | Result |
| --- | --- |
| put(object, prop, value: impl Into<ScalarValue>) | Result<(), QuorvellaError> |
| put_object(object, prop, object_type: ObjType) | Result<ObjId, QuorvellaError> |
| insert(object, index: usize, value: impl Into<ScalarValue>) | Result<(), QuorvellaError> |
| insert_object(object, index: usize, object_type: ObjType) | Result<ObjId, QuorvellaError> |
| delete(object, prop) | Result<(), QuorvellaError> |
| increment(object, prop, value: i64) | Result<(), QuorvellaError> |
| splice_text(object, pos: usize, del: isize, text: &str) | Result<(), QuorvellaError> |
| update_text(object: &ObjId, new_text: impl AsRef<str>) | Result<(), QuorvellaError> |
| mark(object, mark: Mark, expand: ExpandMark) | Result<(), QuorvellaError> |
| unmark(object, key: &str, start: usize, end: usize, expand: ExpandMark) | Result<(), QuorvellaError> |

Object-producing methods return the created object's identity. Other successful mutations use Ok(()). Failure variants read by callers are described under QuorvellaError.

## `quorvella::transaction::Transaction`

Implements ReadDoc and Transactable. `commit(self)` and `commit_with(self, options: CommitOptions)` return a tuple whose position zero is Option<ChangeHash>: the created change identity or None. `rollback(self)` ends the transaction.

## `block`

`block(doc: Doc, path: (string | number)[], index: number) → object`

Returns the nested attribute map of the block at index.

## `change`

`change(doc: Doc, callback: function) → Doc; change(doc: Doc, options: {message?: string, time?: number | undefined, patchCallback?: function}, callback: function) → Doc`

The callback receives the editable document root. Returns the updated document root. Editing-use and assignment refusals throw RangeError. The patchCallback form is described under diff.

## `changeAt`

`changeAt(doc: Doc, scope: string[], callback: function) → {newDoc: Doc, newHeads: string[] | null}`

The callback receives the editable document root. newDoc is the combined document; newHeads is the branch revision created by the edit, or null when no branch revision was created.

## `clone`

`clone(doc: Doc, options?: {actor?: string, author?: string, patchCallback?: function}) → Doc`

Returns a writable document root. The callback has the form described under diff.

## `decodeChange`

`decodeChange(data: Uint8Array) → object`

Returns a decoded change with hash: string (change identity), actor: string (actor identity), seq: number (actor change sequence), startOp: number (starting operation coordinate), time: number (recorded timestamp), message: string | null (change message), deps: string[] (dependency identities), and ops: object[] (document edits).

An operation exposes action: string (edit kind), datatype?: string (scalar type), insert?: boolean (sequence insertion indicator), key?: string (map key), name?: string (mark name), and value?: scalar (edit payload). Payloads include null, booleans, strings, numbers or bigint integers, and byte sequences represented as Uint8Array or numeric arrays. The action spellings read by callers include `set`, `inc`, and `markBegin`.

## `decodeSyncMessage`

`decodeSyncMessage(message: Uint8Array) → object`

Returns heads: string[] (advertised revision), need: string[] (requested prerequisites), and changes: Uint8Array[] (carried encoded history). Invalid synchronization data throws.

## `decodeSyncState`

`decodeSyncState(state: Uint8Array) → object`

Returns restored synchronization state. Invalid synchronization data throws.

## `diff`

`diff(doc: Doc, before: string[], after: string[]) → Patch[]`

Returns document patches. Each patch has action: string and path: (string | number)[]. Paths identify map properties, sequence positions, or text positions; returned paths are rooted at the document root.

| action | Fields and meaning |
| --- | --- |
| put | value: the assigned value, including a collection value |
| insert | values: an array of inserted list values or block attribute maps |
| splice | value: inserted text as a string |
| del | length?: number of sequence positions removed; a map path identifies the removed property |
| inc | value: numeric counter adjustment |
| mark | marks: {start: number, end: number, name: string, value: scalar}[] |
| unmark | start: number, end: number, name: string |
| conflict | the path of a changed conflict |

A patchCallback receives `(patches: Patch[], info: {before: Doc, after: Doc, source: string})`. before and after expose the document states around the transition. The source labels are `change`, `merge`, `loadIncremental`, `receiveSyncMessage`, `addCommits`, and `addFragments`.

Malformed revision-request refusals throw an Error.

## `diffPath`

`diffPath(doc: Doc, path: (string | number)[], before: string[], after: string[], options?: {recursive?: boolean}) → Patch[]`

Returns patches with the shape described under diff.

## `emptyChange`

`emptyChange(doc: Doc, options?: {message?: string, time?: number | undefined}) → Doc`

Returns the updated document root.

## `encodeSyncMessage`

`encodeSyncMessage(message: {heads: string[], need: string[], have: object[], changes: Uint8Array[]}) → Uint8Array`

Returns encoded synchronization-message bytes. heads advertises the sender revision, need requests prerequisites, have carries synchronization summaries, and changes carries encoded history.

## `encodeSyncState`

`encodeSyncState(state: object) → Uint8Array`

Returns persisted synchronization-state bytes.

## `from`

`from(initialState: object, options?: {actor?: string, author?: string, freeze?: boolean}) → Doc`

Returns a document root. Initialization refusals throw RangeError.

## `fullfat_node.js`

The module exports `Counter`, `Float64`, `ImmutableString`, `Int`, `Uint`, `addCommits`, `addFragments`, `anonymize`, `applyChanges`, `applyPatches`, `block`, `change`, `changeAt`, `clone`, `decodeChange`, `decodeSyncMessage`, `decodeSyncState`, `diff`, `diffPath`, `emptyChange`, `encodeSyncMessage`, `encodeSyncState`, `from`, `generateSyncMessage`, `getActorId`, `getActorsForAuthor`, `getAllChanges`, `getAuthor`, `getAuthorForActor`, `getAuthors`, `getBackend`, `getChanges`, `getCommits`, `getConflicts`, `getCursor`, `getCursorPosition`, `getFragmentMeta`, `getFragmentMetadata`, `getFragments`, `getHeads`, `getHistory`, `getLastLocalChange`, `getMissingDeps`, `getObjectId`, `hasOurChanges`, `init`, `initSyncState`, `inspectChange`, `isAuthorMasked`, `isImmutableString`, `joinBlock`, `load`, `loadIncremental`, `mark`, `marks`, `marksAt`, `maskAuthor`, `merge`, `readBundle`, `receiveSyncMessage`, `revealAuthor`, `save`, `saveBundle`, `saveIncremental`, `saveSince`, `spans`, `splice`, `splitBlock`, `toJS`, `topoHistoryTraversal`, `unmark`, `updateBlock`, `updateSpans`, `updateText`, `view`.

Document roots and nested maps expose string-keyed properties, including key and entry enumeration through `Object.keys` and `Object.entries`. Lists expose indexed elements, iteration, and `length`; editing callbacks also use indexed assignment, `splice`, `push`, and `unshift`, and map assignment and `delete`. Editable text reads as a JavaScript string. Scalars read as `null`, boolean, number or bigint, `ImmutableString`, `Uint8Array`, `Counter`, or `Date`; a missing property reads as `undefined`. Date values are instanceof Date and expose getTime() → number; Uint8Array values expose numeric byte elements. Document snapshots support `JSON.stringify` materialization. `Object.getPrototypeOf` exposes a prototype object; `Object.hasOwn` returns an own-property boolean. An attempted direct write to a frozen snapshot may throw an exception or return normally.

Actor and author identifiers are strings; caller-supplied identifiers use hexadecimal spelling. Object, assignment, cursor, and change identifiers are opaque strings. A revision selection is an array of change identifiers. A document path is an array of string map keys and numeric sequence indices.

## `generateSyncMessage`

`generateSyncMessage(doc: Doc, inState: object) → [object, Uint8Array | null]`

Returns updated synchronization state and encoded outbound message bytes, or null for no current message.

## `getActorId`

`getActorId(doc: Doc) → string`

Returns the active actor identity.

## `getActorsForAuthor`

`getActorsForAuthor(doc: Doc, author: string) → string[]`

Returns the actor identities associated with the author.

## `getAllChanges`

`getAllChanges(doc: Doc) → Uint8Array[]`

Returns encoded committed changes.

## `getAuthor`

`getAuthor(doc: Doc) → string | undefined`

Returns the active author identity or undefined for no association.

## `getAuthorForActor`

`getAuthorForActor(doc: Doc, actor: string) → string | undefined`

Returns the associated author identity or undefined for no association.

## `getAuthors`

`getAuthors(doc: Doc) → string[]`

Returns author identities represented in history.

## `getBackend`

`getBackend(doc: Doc) → object`

Returns the backend handle. The handle exposes getWithType(objectId: string, key: string | number) → [type: string, value: unknown]. The selector "_root" selects the document root. The type tags are text, str, int, uint, and f64. Text carries an opaque object identity; str carries a string; integer values use number or bigint; f64 carries a number.

## `getChanges`

`getChanges(oldState: Doc, newState: Doc) → Uint8Array[]`

Returns encoded changes for exchange.

## `getCommits`

`getCommits(doc: Doc) → {head: string, parents: string[], bytes: Uint8Array}[]`

Returns the document's loose commit records. Each record exposes its change identity, parent change identities, and encoded change bytes.

## `getConflicts`

`getConflicts(doc: Doc | object | unknown[], prop: string | number) → object | undefined`

The result maps opaque assignment identity strings to alternative scalar or collection values; undefined denotes no conflict. Collection alternatives expose map/list access and editing forms.

## `getCursor`

`getCursor(doc: Doc, path: (string | number)[], position: number | "start" | "end", move?: "before" | "after") → string`

The movement spellings are `before` for backward movement and `after` for forward movement. Returns an opaque cursor string.

## `getCursorPosition`

`getCursorPosition(doc: Doc, path: (string | number)[], cursor: string) → number`

Returns the resolved numeric sequence position. Cursor-resolution refusals throw RangeError.

## `getFragmentMeta`

`getFragmentMeta(doc: Doc, head: string) → object | null`

Returns fragment metadata in the shape described under getFragmentMetadata, or null for unavailable metadata.

## `getFragmentMetadata`

`getFragmentMetadata(doc: Doc, levels?: number | {start?: number, end?: number}) → object[]`

Each metadata object has head: string (fragment head), level: number (reported fragment level), members: string[] (member identities), boundary: string[] (external prerequisite identities), and checkpoints: string[] (interior checkpoint identities).

## `getFragments`

`getFragments(doc: Doc, levels?: number) → object[]`

Each fragment has the metadata fields described under getFragmentMetadata plus bytes: Uint8Array containing encoded fragment content.

## `getHeads`

`getHeads(doc: Doc) → string[]`

Returns the document revision as change identities.

## `getHistory`

`getHistory(doc: Doc) → {change: object, snapshot: Doc}[]`

Each entry exposes a decoded change, in the shape described under decodeChange, and its document snapshot.

## `getLastLocalChange`

`getLastLocalChange(doc: Doc) → Uint8Array | undefined`

Returns encoded change bytes, or undefined when no last local change is present.

## `getMissingDeps`

`getMissingDeps(doc: Doc, heads: string[]) → string[]`

Returns identities of missing prerequisite changes.

## `getObjectId`

`getObjectId(doc: Doc | object | unknown[], prop?: string | number) → string`

Returns the opaque identity of the collection, or of the collection at prop when prop is supplied.

## `hasOurChanges`

`hasOurChanges(doc: Doc, remoteState: object) → boolean`

Returns whether the remote peer has acknowledged the current local changes.

## `init`

`init(options?: {actor?: string, author?: string, freeze?: boolean}) → Doc`

Returns a document root.

## `initSyncState`

`initSyncState(options?: {readOnly?: boolean}) → object`

Returns synchronization state. readOnly: boolean is the local connection policy; peerReadOnly: boolean is the observed peer policy. Callers can assign readOnly.

## `inspectChange`

`inspectChange(doc: Doc, changeHash: string) → object | null`

Returns the stored decoded change, in the shape described under decodeChange, or null for an unavailable change.

## `isAuthorMasked`

`isAuthorMasked(doc: Doc, author: string) → boolean`

Returns whether the author has a configured visibility boundary.

## `isImmutableString`

`isImmutableString(value: unknown) → boolean`

Returns whether the value is an immutable string.

## `joinBlock`

`joinBlock(doc: Doc, path: (string | number)[], index: number)`

Mutates the text block. Block-target, position, and editing-use refusals throw RangeError.

## `load`

`load(data: Uint8Array, options?: {allowMissingChanges?: boolean}) → Doc`

Returns a loaded document root. Saved-data and incomplete-history refusals throw RangeError.

## `loadIncremental`

`loadIncremental(doc: Doc, data: Uint8Array, options?: {patchCallback?: function}) → Doc`

Returns the updated document root. The patchCallback form is described under diff.

## `mark`

`mark(doc: Doc, path: (string | number)[], range: {start: number, end: number, expand?: "before" | "after" | "both" | "none"}, name: string, value: string | number | boolean | null | Date | Uint8Array)`

The expansion spellings are `before` for the beginning boundary, `after` for the ending boundary, `both` for both boundaries, and `none` for neither. Mutates the named text mark. Mark-request refusals throw RangeError.

## `marks`

`marks(doc: Doc, path: (string | number)[]) → {start: number, end: number, name: string, value: scalar}[]`

Each entry exposes a marked range, its name, and scalar value. The scalar representations are string, number, boolean, null, Date, or Uint8Array.

## `marksAt`

`marksAt(doc: Doc, path: (string | number)[], index: number) → object`

Returns an object mapping effective mark names at the position to scalar mark values.

## `maskAuthor`

`maskAuthor(doc: Doc, author: string, heads: string[], options?: {patchCallback?: function}) → Doc`

Returns the document with the requested viewing policy. Visibility-mutation refusals throw RangeError. The patchCallback form is described under diff.

## `merge`

`merge(local: Doc, remote: Doc) → Doc`

Returns the merged document root.

## `readBundle`

`readBundle(bundle: Uint8Array) → {changes: object[], deps: string[]}`

changes contains decoded changes in the shape described under decodeChange; deps contains prerequisite identities outside the bundle. Invalid-bundle refusals throw RangeError.

## `receiveSyncMessage`

`receiveSyncMessage(doc: Doc, inState: object, message: Uint8Array, options?: {patchCallback?: function}) → [Doc, object, null]`

Returns the updated document, synchronization state, and null. Invalid synchronization data throws. The patchCallback form is described under diff.

## `revealAuthor`

`revealAuthor(doc: Doc, author: string, options?: {patchCallback?: function}) → Doc`

Returns the document with the requested viewing policy. Visibility-mutation refusals throw RangeError. The patchCallback form is described under diff.

## `save`

`save(doc: Doc) → Uint8Array`

Returns complete saved document bytes.

## `saveBundle`

`saveBundle(doc: Doc, hashes: string[]) → Uint8Array`

Returns encoded bundled history. Unavailable-history refusals throw RangeError.

## `saveIncremental`

`saveIncremental(doc: Doc) → Uint8Array`

Returns incremental saved bytes.

## `saveSince`

`saveSince(doc: Doc, heads: string[]) → Uint8Array`

Returns saved bytes relative to the supplied revision.

## `spans`

`spans(doc: Doc, path: (string | number)[]) → object[]`

Each text span has type: "text", value: string, and optional marks: an object mapping mark names to scalar values. Each block span has type: "block" and value: a nested attribute map. The array carries rich-text content.

## `splice`

`splice(doc: Doc, path: (string | number)[], index: number | string, del: number, newText: string)`

index is a numeric text position or cursor string; del is the signed deletion amount. Mutates the editable text. Text-target and editing-use refusals throw RangeError.

## `splitBlock`

`splitBlock(doc: Doc, path: (string | number)[], index: number, block: object)`

Mutates the text using the supplied nested block attribute map. Block-target and editing-use refusals throw RangeError.

## `toJS`

`toJS(doc: Doc) → object`

Returns detached nested data with string-keyed maps, arrays, and scalar values.

## `topoHistoryTraversal`

`topoHistoryTraversal(doc: Doc) → string[]`

Returns committed change identities in history traversal order.

## `unmark`

`unmark(doc: Doc, path: (string | number)[], range: {start: number, end: number, expand?: "before" | "after" | "both" | "none"}, name: string)`

The range uses the expansion spellings defined under mark. Mutates the named text mark. Mark-request refusals throw RangeError.

## `updateBlock`

`updateBlock(doc: Doc, path: (string | number)[], index: number, block: object)`

Mutates the text block using the supplied nested attribute map. Block-target, position, and editing-use refusals throw RangeError.

## `updateSpans`

`updateSpans(doc: Doc, path: (string | number)[], newSpans: object[], config?: {defaultExpand?: "before" | "after" | "both" | "none", perMarkExpand?: {[name: string]: "before" | "after" | "both" | "none"}})`

Expansion spellings use the boundary labels defined under mark. Accepts the span forms described under spans and mutates the editable text. Editing-use refusals throw RangeError.

## `updateText`

`updateText(doc: Doc, path: (string | number)[], newText: string)`

Mutates the editable text. Text-target and editing-use refusals throw RangeError.

## `view`

`view(doc: Doc, heads: string[]) → Doc`

Returns the selected historical document root.

## `quorvella::transaction`

transaction: Exposes `Transactable` and `CommitOptions`.

## `quorvella::marks`

marks: Exposes `Mark` and `ExpandMark`.

## `quorvella::hydrate`

hydrate: Exposes `Value` and `MapValue` for detached snapshots.

## `quorvella::legacy`

legacy: Exposes `Op`, `OpType`, `Key`, `MarkData`, and `ObjectId`.

## `quorvella::anonymize`

anonymize: Exposes the function `anonymize`.
