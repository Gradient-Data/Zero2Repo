# Interface Contract

The JavaScript package is imported as ES modules from `@quorvexa/core` in Node.js, with package resolution from the product root. Namespace imports such as `import * as Y from '@quorvexa/core'` expose the entries below. ESM source can be supplied on stdin with `node --input-type=module -`.

## `Doc`

`new Doc(options?)` returns a document. `options` is an object with optional `gc: boolean` (`false` selects enabled historical-content retention; `true` selects disabled retention), `isSuggestionDoc: boolean` (suggestion-document designation), `guid: string` (document identity), `meta: unknown` (document metadata), `autoLoad: boolean` (automatic loading preference), and `shouldLoad: boolean` (loading-request state).

`get(key?: string, name?: string): Node` is the root accessor.

`transact(callback, origin?)` accepts a synchronous callback and an arbitrary origin value.

`on(event: string, callback)` registers a document callback. Event names are `update`, `updateV2`, `beforeAllTransactions`, `beforeTransaction`, `beforeObserverCalls`, `afterTransaction`, `afterTransactionCleanup`, `afterAllTransactions`, `destroy`, and `subdocs`. The first argument of `update` and `updateV2` callbacks is a `Uint8Array` update. The first argument of `afterTransaction` is a transaction. The first argument of `subdocs` is `{added: Set<Doc>, removed: Set<Doc>, loaded: Set<Doc>}`, identifying added, removed, and load-requested document instances.

`isDestroyed: boolean` exposes destruction status; `destroy()` is the teardown entry.

`guid: string`, `meta: unknown`, `autoLoad: boolean`, and `shouldLoad: boolean` expose document identity, metadata, automatic loading preference, and loading-request state. `load()` requests loading. `getSubdocs(): Set<Doc>` exposes subdocument instances; `getSubdocGuids(): Set<string>` exposes document identities. The subdocument Set exposes `size: number` and `has(doc): boolean` for instance count and membership.

## `Node`

`new Node(name?: string)` creates a shared node. `Node.from(d)` accepts structured Delta content and returns a node. Node values support `instanceof Node`.

`name: string | null` is the semantic node name; `parent: Node | null` is the containing shared node reference. `doc` is the associated document reference.

`insert(index: number, content: string | Array<unknown>, format?: object)` accepts indexed content and formatting.

`push(content: Array<unknown>)` accepts appended child content.

`unshift(content: Array<unknown>)` accepts prepended child content.

`delete(index: number, length?: number)` is the range-removal entry.

`format(index: number, length: number, formats: object)` accepts a formatting-property object. A `null` property value is the property-removal notation.

`get(index: number)` returns a child value or `undefined` for a missing result.

`slice(start?: number, end?: number)` returns an array of selected child values. Omitted arguments can be passed as `undefined`.

`toArray()` returns an array of child values, including text strings, plain values, `Uint8Array` values, and shared object references.

`map(callback)` returns an array of callback results; the callback receives `(value, index)`.

`forEach(callback)` calls the callback with `(value, index)`.

`setAttr(key: string, value: unknown)` accepts an attribute value. For a shared-node value, its result is the supplied Node reference.

`getAttr(key: string)` returns the attribute value, or `undefined` for a missing lookup.

`hasAttr(key: string)` returns boolean attribute membership.

`getAttrs(snapshot?)` returns an object `{[key: string]: unknown}` of attribute values, including present properties valued `undefined`. The optional argument is a captured snapshot.

`deleteAttr(key: string)` is the attribute-removal entry.

`clearAttrs()` is the attribute-clearing entry.

`attrKeys()` returns an iterable of string attribute keys.

`attrValues()` returns an iterable of attribute values.

`attrEntries()` returns an iterable of `[key, value]` pairs.

`forEachAttr(callback)` calls the callback with `(value, key)`.

`clone()` returns a detached node copy.

`clearCache()` takes no arguments.

`destroy()` is the reactive-surface teardown entry.

`useRenderer(renderer)` accepts a renderer object or `null` as the node view selection. The `null` renderer selector denotes the ordinary live view, including in per-operation options.

`length: number` is the content-position count. `attrSize: number` is the attribute count.

`applyDelta(d, origin?, options?)` accepts a Delta or Delta builder, an arbitrary origin, and an options object with optional `renderer: renderer | null`. Its result is a corrective Delta or `null` when there is no correction. Rejected edit requests are signalled by synchronous throwing.

Rejected `insert` and `format` requests signal failure by synchronous throwing. An observer failure also reaches the editing caller as a synchronous throw.

`toDelta(options?)` and `toDeltaDeep(options?)` return Delta-compatible state objects with `toJSON()`. Options have optional `renderer: renderer | null`. In a shallow state, shared-node children are Node references; in a deep state, nested nodes are nested Deltas. State objects expose `name` for use as a node creation name.

`delta` exposes a live deep Delta-compatible state object with `toJSON()`.

`observe(callback)`, `observeDeep(callback)`, `unobserve(callback)`, and `unobserveDeep(callback)` take callback functions. Observer callbacks receive `(event, transaction)`, with a shared-node event as the first argument and its transaction as the second.

`on(event, callback)` accepts the event names `delta` and `destroy`. A `delta` callback receives `(change, origin)`, where `change` supports `toJSON()` and `origin` is the originating value.

`toJSON()` returns a plain tree object with optional `name: string`, `attrs: {[key: string]: unknown}`, and `children: Array<unknown>`. Nameless nodes omit `name`; empty attributes and empty children omit `attrs` and `children`. Shared nodes in attributes or children are represented recursively in this form.

`toString(): string` returns text or named-node markup. Markup has `<name key=value>content</name>` form; an empty element can use `<name key=value />`. Attribute keys follow their element name, separated by whitespace, with `=` between key and value. Plain attribute values are JSON literals; shared-node attribute values are nested markup. Child markup appears within its containing element.

## `QEvent`

`target: Node` and `currentTarget: Node` both reference the node on which this observer was registered; `keysChanged: Set<string>` names changed attributes, and `childListChanged: boolean` indicates a change to ordered content.

`transaction` is the associated transaction reference.

`delta` and `deltaDeep` are Delta-compatible change objects with `toJSON()`.

`getDelta(options?)` returns a Delta-compatible change object with `toJSON()`. Options contain optional `renderer: renderer | null` and `deep: boolean`.

## `Transaction`

`origin: unknown` is the originating value, with `null` denoting no origin; `local: boolean` represents local status as `true` and remote status as `false`, and `insertSet` and `deleteSet` are identity selections for the transaction’s inserted and deleted content.

## `lib0/delta`

The ESM module `lib0/delta` exposes `create(name?, attrs?, children?)`. The optional name is a string; `attrs` is an object of attribute values; `children` is text or an array of values or nested Deltas. The result is a chainable Delta builder.

Builder calls are `insert(content, format?)`, `retain(length, format?)`, `delete(length)`, `modify(d, format?)`, `setAttr(key, value)`, `deleteAttr(key)`, `modifyAttr(key, d)`, and `done()`. Content is text or an array of child values or nested Deltas; lengths are numbers, keys are strings, and formatting is a property object. Each editing call supports chaining. `done()` produces a Delta. Builders and Deltas accepted as structured content expose `toJSON()`.

Delta JSON is an object with `type: "delta"`, optional `name`, optional `attrs`, and optional `children`. `name` is the semantic name. `attrs` maps string attribute keys to operations. An attribute operation is `{type: "insert", value: <attribute value>}`, `{type: "delete"}`, or `{type: "modify", value: <nested Delta JSON>}`. A recursively exported shared attribute value is nested Delta JSON.

`children` is an array of content operations: `{type: "insert", insert: <text or array>, format?: <property object>}`, `{type: "retain", retain: <number>, format?: <property object>}`, an operation with a numeric `delete` field, or `{type: "modify", value: <nested Delta JSON>, format?: <property object>}`. Array inserts distinguish embedded values from text strings; deep shared-node inserts contain nested Delta JSON. `format` contains formatting properties; a null-valued property in a change denotes removal.

Attribute operations and content operations can have an `attribution` field. State attribution is an object with optional `insert: Array<unknown>`, `delete: Array<unknown>`, and `format: {[property: string]: Array<unknown>}`: metadata for insertion, deletion, and individual formatting properties. Change attribution uses the same keys as a patch, with `null` as removal notation; `attribution: null` denotes removal of the whole attribution.

## `bind`

`bind(a, b)` is imported from `lib0/delta/rdt`. The arguments are reactive shared nodes exposing `delta`, `applyDelta`, and `on`.

## `encodeStateAsUpdate`

`encodeStateAsUpdate(doc: Doc, encodedTargetStateVector?: Uint8Array)` returns a `Uint8Array` document update.

## `encodeStateAsUpdateV2`

`encodeStateAsUpdateV2(doc: Doc, encodedTargetStateVector?: Uint8Array)` returns a `Uint8Array` document update.

## `applyUpdate`

`applyUpdate(doc: Doc, update: Uint8Array, origin?)` is the V1 document-update application entry. Historical input has the uncompressed V1 binary update form from version 13.2.0, described below for array, map and formatted-text content.

In this form, an unsigned integer uses base-128, least-significant group first: each byte contributes its low seven bits, and the high bit indicates another byte. A string is its unsigned UTF-8 byte length followed by those bytes. An identity is an unsigned client identifier followed by an unsigned clock. A length-prefixed byte sequence is an unsigned byte length followed by that many bytes.

An update contains an unsigned client-group count, that many client groups, and a deletion section. Each client group has an unsigned record count, an unsigned client identifier, an unsigned starting clock, and that many records. Each record starts with one information byte. Record identities use the group's client and successive clocks, advanced by each record's identity length.

For an ordinary record, the low five information bits are a content tag. Bit 128 indicates a left-origin identity; bit 64 indicates a right-origin identity. Present origins follow the information byte, left before right. When both origins are absent, the next unsigned integer is a parent discriminator: 1 is followed by a root-key string, and 0 is followed by the identity of a containing shared value. In that same case, bit 32 indicates that a string attribute key follows the parent. When an origin is present, parent and attribute-key fields are absent and refer to the origin's containing location. Content payload follows these fields.

| Content tag | Payload | Identity length |
| --- | --- | --- |
| 0 | Unsigned length of unavailable content; no origin or parent fields | Supplied length |
| 1 | Unsigned length of deleted content | Supplied length |
| 2 | Unsigned value count, then that many strings containing JSON literals or the literal `undefined` | Value count |
| 3 | Length-prefixed binary value | 1 |
| 4 | String text | UTF-16 code-unit length |
| 5 | String containing a JSON embedded value | 1 |
| 6 | Property-key string and string containing its JSON value | 1 |
| 7 | Unsigned shared-value kind: 0 for array, 1 for map, 2 for text | 1 |
| 8 | Unsigned value count, then that many tagged values | Value count |

An information byte of 10 denotes an unsigned skip length instead of an ordinary record; it occupies that many identity clocks and carries no content. The deletion section has an unsigned client count. Each entry has an unsigned client identifier, unsigned range count, then that many pairs of unsigned starting clock and unsigned length.

A tagged value starts with a byte: 127 denotes undefined, 126 null, 125 a signed integer, 124 a big-endian 32-bit float, 123 a big-endian 64-bit float, 121 false, 120 true, 119 a string, 118 an object, 117 an array, and 116 binary data. Objects have an unsigned entry count followed by string-key and tagged-value pairs. Arrays have an unsigned element count followed by tagged values. Binary data is length-prefixed. A signed integer's first byte has six magnitude bits, bit 64 for negative sign and bit 128 for continuation; continuation bytes have seven magnitude bits and bit 128 for continuation, least-significant group first.

## `applyUpdateV2`

`applyUpdateV2(doc: Doc, update: Uint8Array, origin?)` is the document-update application entry.

## `encodeStateVector`

`encodeStateVector(doc: Doc)` returns a synchronization-progress `Uint8Array`.

## `decodeStateVector`

`decodeStateVector(bytes: Uint8Array)` returns `Map<number, number>`, with client identifiers as keys and synchronization clocks as values.

## `cloneDoc`

`cloneDoc(doc: Doc)` returns a document copy.

## `mergeUpdates`

`mergeUpdates(updates: Array<Uint8Array>)` returns a combined-update `Uint8Array`.

## `mergeUpdatesV2`

`mergeUpdatesV2(updates: Array<Uint8Array>)` returns a combined-update `Uint8Array`.

## `diffUpdate`

`diffUpdate(update: Uint8Array, stateVector: Uint8Array)` returns a difference-update `Uint8Array`.

## `diffUpdateV2`

`diffUpdateV2(update: Uint8Array, stateVector: Uint8Array)` returns a difference-update `Uint8Array`.

## `encodeStateVectorFromUpdate`

`encodeStateVectorFromUpdate(update: Uint8Array)` returns a synchronization-progress `Uint8Array`.

## `encodeStateVectorFromUpdateV2`

`encodeStateVectorFromUpdateV2(update: Uint8Array)` returns a synchronization-progress `Uint8Array`.

## `convertUpdateFormatV1ToV2`

`convertUpdateFormatV1ToV2(update: Uint8Array)` returns a document-update `Uint8Array`.

## `convertUpdateFormatV2ToV1`

`convertUpdateFormatV2ToV1(update: Uint8Array)` returns a document-update `Uint8Array`.

## `obfuscateUpdate`

`obfuscateUpdate(update: Uint8Array)` returns a document-update `Uint8Array`.

## `obfuscateUpdateV2`

`obfuscateUpdateV2(update: Uint8Array)` returns a document-update `Uint8Array`.

## `intersectUpdateWithContentIds`

`intersectUpdateWithContentIds(update: Uint8Array, contentIds)` returns a restricted-update `Uint8Array`. `contentIds` has `inserts` and `deletes` identity selections.

## `intersectUpdateWithContentIdsV2`

`intersectUpdateWithContentIdsV2(update: Uint8Array, contentIds)` returns a restricted-update `Uint8Array`. `contentIds` has `inserts` and `deletes` identity selections.

## `createIdSet`

`createIdSet()` returns an IdSet identity selection.

## `IdSet`

An `IdSet` identity selection exposes `add(client, clock, len)`, `delete(client, clock, len)`, `has(client, clock): boolean`, `intersects(client, clock, len): boolean`, and `covers(client, clock, len): boolean`. Arguments are numeric client identifiers, starting clocks, and lengths. The boolean queries report membership, overlap, and coverage.

`forEach(callback)` supplies `(range, client)`, where `client` is a number and `range` has numeric `clock` and `len` fields denoting its starting clock and length. `coveredLength(client, clock, len): number` returns the selected length in a queried identity range. `slice(client, clock, len)` returns an array of `{clock: number, len: number, exists: boolean}` portions, where `exists` is membership status.

## `createIdMap`

`createIdMap()` returns an IdMap metadata selection.

## `IdMap`

An `IdMap` metadata selection exposes `add(client, clock, len, attrs)`, with numeric client, clock, and length arguments and an array of content attributes. `forEach(callback)` supplies `(range, client)` with numeric `client` and a range `{clock: number, len: number, attrs: Array<content attribute>}`. The `attrs` array carries the associations on that range.

`coveredLength(client, clock, len): number` returns selected identity length. `slice(client, clock, len)` returns an array of portions `{clock: number, len: number, attrs: Array<content attribute> | null}`. A null `attrs` denotes an unselected portion.

## `createContentAttribute`

`createContentAttribute(name: string, val: unknown)` returns a ContentAttribute.

## `ContentAttribute`

A `ContentAttribute` exposes `name: string` and `val: unknown`, the association name and its metadata value.

## `mergeIdSets`

`mergeIdSets(sets: Array<identity selection>)` returns an identity selection.

## `intersectSets`

`intersectSets(a, b)` returns an identity selection.

## `diffIdSet`

`diffIdSet(a, b)` returns an identity selection.

## `mergeIdMaps`

`mergeIdMaps(maps: Array<metadata selection>)` returns a metadata selection.

## `intersectMaps`

`intersectMaps(a, b)` returns a metadata selection.

## `diffIdMap`

`diffIdMap(map, exclude)` returns a metadata selection. The exclusion argument is an identity selection or a metadata selection.

## `filterIdMap`

`filterIdMap(map, predicate)` returns a metadata selection. The predicate receives the array of content attributes for a range and returns a boolean.

## `createIdSetFromIdMap`

`createIdSetFromIdMap(map)` returns an identity selection.

## `createIdMapFromIdSet`

`createIdMapFromIdSet(set, attrs: Array<content attribute>)` returns a metadata selection.

## `insertIntoIdMap`

`insertIntoIdMap(target, source)` is a metadata-selection mutation entry. The target is a metadata selection; the source is an identity selection or metadata selection.

## `encodeIdSet`

`encodeIdSet(selection)` returns a `Uint8Array` serialization.

## `encodeIdMap`

`encodeIdMap(selection)` returns a `Uint8Array` serialization.

## `decodeIdSet`

`decodeIdSet(bytes: Uint8Array)` returns a identity selection.

## `decodeIdMap`

`decodeIdMap(bytes: Uint8Array)` returns a metadata selection.

## `createContentIds`

`createContentIds(inserts?, deletes?)` returns `{inserts: <identity selection>, deletes: <identity selection>}`. Components are optional.

## `createContentMap`

`createContentMap(inserts?, deletes?)` returns `{inserts: <metadata selection>, deletes: <metadata selection>}`. Components are optional.

## `createContentIdsFromDoc`

`createContentIdsFromDoc(doc: Doc, insertsContainDeletes: boolean)` returns `{inserts: <identity selection>, deletes: <identity selection>}`. The boolean represents historical insertion coverage as `true` and live insertion coverage as `false`.

## `createContentIdsFromUpdate`

`createContentIdsFromUpdate(update: Uint8Array)` returns `{inserts: <identity selection>, deletes: <identity selection>}`.

## `createContentIdsFromUpdateV2`

`createContentIdsFromUpdateV2(update: Uint8Array)` returns `{inserts: <identity selection>, deletes: <identity selection>}`.

## `encodeContentIds`

`encodeContentIds(content)` returns a `Uint8Array` serialization of the paired selections.

## `encodeContentMap`

`encodeContentMap(content)` returns a `Uint8Array` serialization of the paired selections.

## `decodeContentIds`

`decodeContentIds(bytes: Uint8Array)` returns `{inserts: <identity selection>, deletes: <identity selection>}`.

## `decodeContentMap`

`decodeContentMap(bytes: Uint8Array)` returns `{inserts: <metadata selection>, deletes: <metadata selection>}`.

## `createRelativePositionFromTypeIndex`

`createRelativePositionFromTypeIndex(node: Node, index: number, assoc?: number, renderer?)` returns a relative-position object. The association argument uses `0` for following content and `-1` for preceding content. The renderer argument is a renderer object or `null`.

## `RelativePosition`

A relative-position object exposes `item`, a content-identity handle that can be passed to suggestion range operations.

## `createAbsolutePositionFromRelativePosition`

`createAbsolutePositionFromRelativePosition(relativePosition, doc: Doc, followUndoneDeletions?: boolean, renderer?)` returns `null` for an unresolved position or an absolute-position object. The renderer argument is a renderer object or `null`.

## `AbsolutePosition`

An absolute-position result exposes `type: Node`, `index: number`, and `assoc: number`: the resolved shared-node reference, content index, and association.

## `encodeRelativePosition`

`encodeRelativePosition(relativePosition)` returns a `Uint8Array` position serialization.

## `decodeRelativePosition`

`decodeRelativePosition(bytes: Uint8Array)` returns a relative-position object.

## `lib0/delta/position`

The ESM module `lib0/delta/position` exposes `create(path, assoc?)`. `path` is an array of numeric child positions and string attribute or document-root keys. The result has `path: Array<number | string>` and `assoc: number`; association is represented by `-1` for preceding and `1` for following. An explicit `0` also denotes following association.

## `createRelativePositionFromDeltaPosition`

`createRelativePositionFromDeltaPosition(root, position, options?)` returns a relative-position object or `null`. `root` is a Node or Doc. Options have optional `renderer: renderer | null`.

## `createRelativePositionsFromDeltaPositions`

`createRelativePositionsFromDeltaPositions(root, positions)` returns an array of relative-position objects or `null` entries. `root` is a Node or Doc.

## `createDeltaPositionFromRelativePosition`

`createDeltaPositionFromRelativePosition(root, relativePosition, options?)` returns a deep-position object or `null`. `root` is a Node or Doc. Options have optional `renderer: renderer | null`. Options also accept `followUndoneDeletions: boolean`. A deep-position object has `path: Array<number | string>` and `assoc: number`.

## `createDeltaPositionsFromRelativePositions`

`createDeltaPositionsFromRelativePositions(root, relativePositions)` returns an array of deep-position objects or `null` entries. `root` is a Node or Doc. A deep-position object has `path: Array<number | string>` and `assoc: number`. Relative-position array entries can be `null`.

## `snapshot`

`snapshot(doc: Doc)` returns a captured snapshot object.

## `encodeSnapshot`

`encodeSnapshot(snapshot)` returns a `Uint8Array` snapshot serialization.

## `encodeSnapshotV2`

`encodeSnapshotV2(snapshot)` returns a `Uint8Array` snapshot serialization.

## `decodeSnapshot`

`decodeSnapshot(bytes: Uint8Array)` returns a snapshot object.

## `decodeSnapshotV2`

`decodeSnapshotV2(bytes: Uint8Array)` returns a snapshot object.

## `equalSnapshots`

`equalSnapshots(a, b)` returns boolean snapshot equality.

## `createDocFromSnapshot`

`createDocFromSnapshot(source: Doc, snapshot)` returns a Doc; a refused restoration throws a JavaScript `Error`.

## `snapshotContainsUpdate`

`snapshotContainsUpdate(snapshot, update: Uint8Array)` returns boolean snapshot inclusion.

## `createAttributionsRenderer`

`createAttributionsRenderer(attributions, options?)` returns a renderer object. `attributions` is a paired metadata selection. Options have optional `renderedContent`, an identity selection.

## `createDiffRenderer`

`createDiffRenderer(prevDoc: Doc, nextDoc: Doc, options?)` returns a DiffRenderer. Options have optional `attributions`, a paired metadata selection.

## `createSnapshotRenderer`

`createSnapshotRenderer(prevSnapshot, nextSnapshot?)` returns a renderer object. Arguments are captured snapshots.

## `diffDocsToDelta`

`diffDocsToDelta(prevDoc: Doc, nextDoc: Doc, options?)` returns a document-rooted Delta-compatible change with `toJSON()`. Its `attrs` keys are document-root keys and its nested values describe root changes. Options have optional `renderer: renderer | null`.

## `DiffRenderer`

`acceptAllChanges()`, `rejectAllChanges()`, `acceptChanges(start, end)`, and `rejectChanges(start, end)` are review entries. Range arguments are content-identity handles obtained from relative-position `item` fields.

`suggestionMode: boolean` and `suggestionOrigins: null | Array<unknown>` are writable review settings. `suggestionOrigins` contains selected origin values.

## `UndoManager`

`new UndoManager(scope, options?)` accepts a Doc, a Node, or an array of Nodes as scope. Options are an object with optional `captureTimeout: number` (capture interval in milliseconds), `trackedOrigins: Set<unknown>` (origin values or origin constructors), `captureTransaction: (transaction) => boolean` (capture condition), `ignoreRemoteAttributeChanges: boolean` (`true` selects restoration despite remote attribute assignments), and `deleteFilter: (item) => boolean` (deletion condition).

`addToScope(node: Node)` extends scope.

`addTrackedOrigin(origin)` adds an origin selection.

`removeTrackedOrigin(origin)` removes an origin selection.

`stopCapturing()` ends the current capture group.

`undo()` is the undo entry.

`redo()` is the redo entry.

`canUndo()` returns boolean undo availability.

`canRedo()` returns boolean redo availability.

`clear(clearUndoStack?: boolean, clearRedoStack?: boolean)` uses `true` to select the respective history.

`on(event, callback)` accepts `stack-item-added`, `stack-item-updated`, `stack-item-popped`, and `stack-cleared`. The item-event callback receives an object with `type: "undo" | "redo"` identifying the history and `stackItem`, whose `meta` field is a mutable JavaScript Map of caller metadata, with `set(key, value)` and `get(key)` entries. A clearing callback receives `{undoStackCleared: boolean, redoStackCleared: boolean}`.

The `deleteFilter` callback returns a boolean, with `true` selecting removal and `false` selecting preservation. It receives an item with a `content` field. Shared-node content can be recognized with `content instanceof ContentType`; its `type` field is a Node reference.

## `ContentType`

`ContentType` is exposed for `instanceof ContentType` recognition of shared-node content in a deletion-condition callback. Its `type` field is the shared Node reference.

## `undoContentIds`

`undoContentIds(doc: Doc, contentIds)` is the identity-selected undo entry. `contentIds` has `inserts` and `deletes` identity selections.

## `$doc`

`$doc` is a runtime schema for documents. It exposes `check(value): boolean`, whose result is validity.

## `$nodeAny`

`$nodeAny` is a runtime schema for shared nodes. It exposes `check(value): boolean`, whose result is validity.

## `$renderer`

`$renderer` is a runtime schema for renderer objects. It exposes `check(value): boolean`, whose result is validity.

## `$idSet`

`$idSet` is a runtime schema for identity selections. It exposes `check(value): boolean`, whose result is validity.

## `$idMapAny`

`$idMapAny` is a runtime schema for metadata selections. It exposes `check(value): boolean`, whose result is validity.

## `$contentIds`

`$contentIds` is a runtime schema for paired identity selections. It exposes `check(value): boolean`, whose result is validity.

## `$contentMap`

`$contentMap` is a runtime schema for paired metadata selections. It exposes `check(value): boolean`, whose result is validity.

## `$node`

`$node(configuration)` returns a runtime schema exposing `check(value): boolean`. Configuration is an object with optional `name`: a string, an array of strings, or a schema condition. The condition receives the semantic name as `string | null`.

## `$idMap`

`$idMap(valueSchema)` returns a runtime schema exposing `check(value): boolean`. The schema argument is a condition on associated metadata values.

## `lib0/schema`

The ESM module `lib0/schema` exposes schema conditions `$string`, `$number`, `$never`, and `$any`, and `$custom(predicate)`. A custom predicate receives a value and returns a boolean. These schema objects expose `check(value): boolean` and can be passed as product-schema conditions.
