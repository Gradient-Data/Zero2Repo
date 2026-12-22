# Quorvexa Full PRD

Quorvexa provides shared documents for collaborative editing of structured content, rich text, and application data, with portable updates, history, and change review.

### FP-01: Shared documents and roots

- A caller can create an empty document and obtain an initially empty shared root by a caller-chosen key. Repeated access to that key returns the same shared root; different keys keep independent content. Separate documents keep their roots and edits independent, including when they use the same keys.

- Omitting the root key selects the same root as an explicitly empty key. A root created without a semantic node name is nameless; a supplied creation name and existing content are preserved by subsequent access.

- Destroying a document makes its destroyed status observable and delivers destruction notifications for the document and its existing roots. Document listeners registered before destruction receive no subsequent document notifications. Existing root content remains readable and editable after document destruction.

### FP-02: Ordered shared content

- A shared node accepts ordered child values consisting of strings, numbers, booleans, null values, plain objects, arrays, binary data, and nested shared nodes. Insertion positions are integer gaps from zero through the current content length. Inserting a list at such a position preserves the supplied element order and shifts the following children; callers can also prepend and append content.

- Callers can read children by position, obtain ordered ranges, enumerate children, and obtain a result for each child through a caller-supplied transformation. For non-text children, the reported length counts one position per child; an absent indexed child is reported as missing.

- A requested child range includes its start and excludes its end. Omitted bounds select the full available range, and negative bounds count back from the end.

- Removing a range of existing children leaves the remaining children in their prior order. Omitting the removal length removes one child; removing zero children at a valid position leaves the content unchanged.

- Insertion starting beyond the current content length is refused as an out-of-range edit.

- A nested shared node remains editable through its containing node, identifies that containing node as its parent, and keeps its own child content distinct from its siblings. A root has no parent.

### FP-03: Shared attributes

- A shared node stores attributes under caller-chosen string keys. Setting an attribute creates or replaces its value without changing other attributes or the node's ordered children. Attribute values support strings, numbers, booleans, null, undefined, plain objects, arrays, binary data, and nested shared nodes.

- Attribute lookup returns stored values and reports an absent key as missing. Membership distinguishes an absent key from a present key whose value is null or undefined. Attribute counts, key enumeration, value enumeration, pair enumeration, and visiting every pair include exactly the currently present attributes.

- Removing an attribute makes that key absent; removing an already absent key leaves the attributes unchanged. Clearing attributes removes all attributes while preserving ordered children.

- A shared node stored as an attribute remains independently editable through that attribute and identifies its containing shared node as its parent.

### FP-04: Rich text and range formatting

- A shared node accepts textual insertion and range deletion at valid positions. Text lengths and edit positions count 16-bit code units. For edits whose boundaries do not split a surrogate pair, text-only string output preserves the remaining text in order.

- Inserted text can carry caller-defined formatting properties. Insertion without formatting produces unformatted text; formatting outside the inserted range remains unchanged.

- Applying formatting to a range changes only the supplied formatting properties within that range. Removing a property clears it within the range, preserves other properties, and preserves the text when the range boundaries do not split a surrogate pair. False-valued formatting remains distinguishable from an absent property.

- Rich text can contain embedded plain values and shared nodes among textual runs. Each embedded value occupies one edit position, and exported rich content preserves the distinction between textual content, embedded values, and their formatting.

- A formatting range that requires advancing beyond the available content is refused as an out-of-range edit.

### FP-05: Structured changes and content export

- A caller can apply a structured delta that inserts text or child values, retains existing positions, removes content, changes range formatting, sets or removes attributes, and modifies a nested shared node through a child position or attribute. Positions within one change advance over retained and inserted content; removal consumes existing content without advancing over the removed positions.

- Exporting a node as a state delta preserves its name, current attributes, ordered content, and formatting. A shallow export provides editable references to nested shared nodes; edits through those references affect the source tree. A deep export includes complete nested node content. For trees whose attribute values are plain data, applying the deep state to an empty shared node created with the exported name reproduces the exported content.

- A caller can prepare a detached shared tree with plain-data attributes from structured content and later attach it to a document as a child or attribute. Attachment preserves the prepared name, attributes, children, and formatting.

- For shared trees whose attribute values are plain data, cloning produces detached content that can be attached elsewhere. The attached copy preserves the original's name, attributes, ordered content, formatting, and nested children; subsequent edits to either shared tree do not edit the other tree.

- A caller can export a shared tree as ordinary structured data, recursively including nested nodes, or as a string containing its textual content and named-node markup. Named nodes preserve their names, attributes, and child order in the string representation.

- An empty structured change leaves the document unchanged. A request to modify a nested node where the addressed child or attribute is not a shared node is refused as an invalid edit target.

### FP-06: Transactions and change observation

- A caller can group several edits to one document into a transaction. Nested transaction requests join the enclosing transaction, and each changed node that existed before the transaction receives one direct change notification describing its net changes.

- A caller can associate an origin with a transaction and recover that same origin from its change notifications. An origin supplied while applying a structured change is used when no enclosing transaction supplies the origin; edits without an origin identify the absence of an origin.

- Direct observers receive changes to their node; deep observers receive changes to that node and its existing descendants. Notifications identify the changed node and distinguish changed attributes from changed ordered content. Removing an observer stops its later notifications. Each deep observer receives one combined notification per transaction affecting its node or existing descendants.

- A change notification can supply a delta describing the net edit, with a deep form that includes nested edits. Content created and removed within the same transaction contributes no insertion or deletion to the ordinary net change. Ordinary change deltas preserve surviving content without reporting it as deleted and reinserted.

- Changes made by an observer produce further notifications after the current observer invocation returns. The resulting document includes those edits when the initiating edit returns.

- If a direct change observer throws, the edit remains applied, the other registered direct change observers and document-update listeners still receive the change, and the caller receives an observer failure. Later edits remain usable.

### FP-07: Reactive editor bindings

- A shared node exposes its current deep state together with a stream of deep change deltas. For ordinary live content, applying the emitted changes to the previously exposed state yields the current node content after local edits and nested edits. Each transaction changing that state produces one combined deep change delta for the node.

- In the ordinary live view, a previously obtained live state remains current across edits to the node and its descendants.

- Change deltas preserve the originating transaction's origin, allowing a binding to recognize its own changes. For shared trees whose attribute values are plain data, compatible bidirectional bindings propagate edits in either direction without repeatedly echoing the same edit.

- Destroying a node's reactive surface notifies its binding listeners and stops their later notifications without deleting its shared content or removing its direct and deep change observers. A caller can subsequently obtain a usable reactive state again.

### FP-08: Document updates and convergence

- A caller can export a document's changes as a portable binary update, apply an update to another document, and obtain updates from change notifications. Each update notification carries only the insertions and deletions newly made by its transaction, excluding earlier unchanged history. Applying a full document update to an empty document reproduces the attributes, ordered content, nested nodes, and formatting under their original root keys.

- Replicas may edit while disconnected. After all their updates have been delivered, they converge to the same visible content despite different delivery orders and repeated delivery of the same updates.

- Concurrent insertions preserve the inserted content and each insertion's supplied order. Concurrent assignments to the same attribute resolve to one submitted value consistently across replicas; independent keys and independent surviving content keep their edits.

- An update whose referenced earlier changes have not arrived remains pending; supplying those changes later makes its applicable effects visible. Exporting a document with pending changes preserves them for subsequent delivery.

- A caller can obtain a document's synchronization progress and request an update containing insertions absent from a recipient's reported progress, together with the source's deletions. Applying the resulting update to a recipient with that reported history incorporates the source's missing edits while preserving the recipient's own edits.

- Applying a remote update preserves a caller-supplied origin and makes its remote status distinguishable from a local edit in transaction notifications. Reapplying an already integrated update does not create another visible edit.

### FP-09: Binary update processing

- A caller can combine overlapping, duplicated, or disjoint updates into a single update. Applying the combined result has the same document effect as applying the supplied updates, including deletions and changes awaiting earlier updates.

- A caller can derive synchronization progress from an update and subtract a recipient's progress directly from update data. Only a continuous known history contributes to the reported progress; a gap does not imply receipt of the missing changes.

- The product supports two document update formats and conversion in both directions. Conversion preserves the edits' effects, so converted updates remain usable with matching readers and existing document history.

- Updates in the earlier format containing arrays, maps, and formatted text remain readable as current shared content, preserving their values, nesting, and formatting. Historical origins address exact identity positions within runs, remain usable as anchors after deletion, and supply the containing node and key when those are omitted; content inside a deleted containing node is not visible. Historical run placement is after its left origin and before its right origin, with the current conflicting branch consisting of encountered runs since the most recent predecessor established by this rule: encountered runs with the same left origin and a smaller numeric writer precede it and end the current conflicting branch; a same-left run with a larger writer and the same right origin follows it; a run with a different left origin belongs to an already encountered origin branch, and precedes it only when that origin is outside the current conflicting branch; a run whose left origin is outside the encountered interval ends that interval, and placement never crosses the right origin. A historical keyed value is the last undeleted assignment in that order, and historical formatting markers affect subsequent text until the named property is replaced or cleared.

- A caller can produce an obfuscated update that remains applicable while replacing textual content, embedded plain values, attribute names and values, formatting names and values, and semantic node names. Obfuscation conceals readable source text, including text inside structured payload values; structural information can remain visible. Obfuscation preserves text lengths, child counts, attribute counts, and the relationships needed to apply the update.

### FP-10: Content selection and attribution metadata

- A caller can obtain separate selections of inserted and deleted content from a document or update. A document's insertion selection can include all historically inserted content or only content that remains live; the deletion selection identifies deleted content. New selections start empty; an omitted component of a paired insertion-and-deletion selection is empty.

- A caller can form content selections from ranges of content identities, add and remove ranges, and ask about membership, overlap, and complete coverage. Union includes content selected by any input, intersection includes content selected by both inputs, and subtraction removes content selected by the second input. Empty ranges select nothing.

- A caller can associate named metadata values with selected content and retain multiple associations on overlapping selections. Combining selections keeps the coverage of either input; intersecting keeps only their shared coverage. Both operations retain the contributing associations from both inputs on the content they keep. Subtraction removes the second input's coverage and retains the first input's associations on the remaining content. Filtering evaluates a caller-supplied condition on the complete collection of associations for content and keeps that content with all its associations only when the condition accepts it. Converting attributed content to a plain selection preserves its coverage.

- Content selections and their metadata can be serialized and restored without changing coverage or metadata associations when the metadata consists of strings, numbers, booleans, null or undefined values, binary data, or acyclic arrays and plain objects recursively containing these values.

- A caller can restrict an update to selected insertions and deletions. Selection preserves the requested content across separated ranges and leaves unselected changes unapplied; selected changes remain subject to their original history prerequisites. An earlier unselected identity of the same writer is not a prerequisite merely because it precedes the selected identity; missing referenced parents or ordering anchors remain prerequisites.

- Callers can enumerate a selection's covered identity ranges and inspect a requested positive-length identity range, distinguishing selected from unselected portions. For a metadata selection, inspection returns the associations on each selected portion. The reported covered length counts the selected content identities in the requested range once each, regardless of overlapping ranges or the number of metadata associations.

### FP-11: Stable document positions

- A caller can anchor a position in live shared ordered content and later resolve it to the corresponding shared node and current index. The caller chooses association with the preceding or following content; the default is following content. Insertion at the anchored gap leaves a preceding-associated position before the new content and a following-associated position after it.

- Anchored positions follow shifts caused by edits before their associated content. A following-associated position at the end stays at the end; deletion of associated content resolves to the boundary left by its removal while the containing node remains live.

- Positions in a still-live containing node can be serialized and resolved in another replica containing the referenced history. A position whose referenced history is unavailable is reported as unresolved.

- Callers can convert positions in a deep content view to stable anchors and back, through ordered children and shared-node attributes, starting from a shared node or a document root. An attribute-leaf anchor continues to identify that attribute after replacement of its value and becomes unresolved after its deletion.

- An empty position path, descent into a plain value, a missing attribute, and an out-of-range intermediate child position are unresolved. Document-relative positions must descend through a root key into its content. Converting a collection of positions preserves input order and reports resolution independently for each position.

- When deletion of content associated with an anchor is undone in the same document, resolution follows the restored content by default. A caller can instead resolve against the original deletion boundary.

### FP-12: Historical snapshots

- A caller can capture a document snapshot, serialize and restore that snapshot, and determine whether two snapshots record the same inserted history and deletions. Later document edits do not alter a previously captured snapshot. Serialized snapshots preserve their record independently of the process that captured them.

- With historical-content retention enabled before the relevant edits, a caller can restore a snapshot into a separate document. The restored document contains the text, child order, attributes, formatting, and nested shared content visible at that snapshot; the source document keeps its current content.

- Historical-content retention for snapshot restoration is disabled by default. Attempting restoration from a source with retention disabled is refused for missing history retention.

- With historical-content retention enabled before the relevant edits, a caller can read a node's attributes as of a snapshot, excluding subsequent assignments and reflecting attribute values and removals at the captured state.

- A caller can determine whether a snapshot includes an update. Inclusion requires all of the update's insertions and deletions to be represented in the snapshot.

### FP-13: Attributed views and version differences

- A caller can render selected content with supplied metadata that distinguishes insertions, deletions, and changes to individual formatting properties. Unselected live content renders normally. Deleted content whose history is retained can remain visible with its deletion attribution, including content inside deleted nested nodes. New content inserted at a live-content gap appears after content already deleted at that gap when both are displayed.

- When a caller supplies an explicit selection of normally visible content, selected content renders normally and other unattributed content is hidden. Attribution makes its selected content visible even outside that normal-content selection. Restoring deleted content in this view requires retained historical content.

- Given a base document and a later document sharing its history, the product can render their differences as attributed content. Content added since the base is distinguishable as inserted, content removed since the base remains visible as deleted, and changed formatting and attributes are distinguishable from unchanged values. Content both introduced and removed between the versions contributes no visible change.

- Version differences can carry caller-supplied attribution values, including multiple attribution values for the same change. Without supplied attribution values, changes identify their change kinds without carrying attribution values.

- A caller can obtain a deep document difference describing changes to its roots and nested content, either as ordinary edits that transform the earlier content into the later content or as attributed changes that preserve visible deletions. Returned edit ranges stay within the content they address. Roots with no changes contribute no edit.

- With retained historical content, a caller can render a captured snapshot or the differences between two successive snapshots. The view excludes content introduced after the later snapshot and distinguishes insertions and deletions between the snapshots.

### FP-14: Editing attributed views

- For a caller-selected attributed view, edit positions and change deltas account for deleted content still displayed in that view. Stable-position conversions account for the same displayed content, so anchors resolve to the corresponding position in either the attributed view or the ordinary live view.

- A caller can select an attributed view as a node's default for state reads, structured edits, change deltas, and deep-position conversions. An explicit per-operation view overrides that default, and explicitly selecting an ordinary view bypasses attribution for that operation.

- Switching the default view updates the exposed deep state and emits the corresponding reactive change without changing shared document content or delivering a direct shared-edit notification. Removing the attributed view restores ordinary live-content rendering.

- Refining ordinary structured editing, an edit directed into a deleted nested node that remains displayed is not applied to that node. The caller receives a corrective change that reverses the refused part in the caller's expected resulting view, restoring its prior content, formatting, and attribution. Valid edits to live nodes in the same request remain applied.

- An edit directed at an invisible deleted nested node leaves that node unchanged and produces no reactive edit. A request wholly reversed because its target is deleted but displayed also produces no reactive edit.

- With an attributed view against a fixed base version, the settled reactive changes reproduce the current deep view after text insertion, child-node insertion, range deletion, range formatting, and plain-data attribute edits to live nodes. During suggestion review, this consistency also holds when accepting inserted nested subtrees, rejecting root-level formatting suggestions, and accepting or rejecting text insertions within existing nested nodes.

### FP-15: Suggestion review

- A caller can review edits on a separate document fork against a base document. In suggestion mode, which is the default, fork edits remain suggestions without changing the base, while subsequent base edits reach the fork.

- Accepting all pending suggestions applies their insertions, deletions, formatting, and attribute changes to the base. Rejecting all pending suggestions preserves the base's content and removes the rejected differences from the review view.

- A caller can accept or reject a complete suggestion using an inclusive content-identity range covering it, when the suggestion is separated from other suggestions by unchanged content or the ends of its containing content and its formatting changes are fully contained in that range. Accepting a newly inserted shared node includes its nested children and attributes; other separated suggestions remain pending.

- With suggestion mode disabled, local fork edits are committed to the base. A caller can restrict this automatic commitment to edits with selected origins; edits from other origins remain uncommitted suggestions. Object-valued origins are matched by identity.

### FP-16: Selective undo and redo

- A caller can undo and redo changes within a whole document, one shared node and its descendants, or a caller-selected group of nodes in that document. Changes outside that scope remain unchanged, and the scope can be extended after creation.

- Undo tracking includes originless edits by default. Callers can instead select tracked origins by value or origin category, add or remove tracked origins, and exclude transactions with a caller-supplied condition. Untracked transactions create no undoable action.

- Consecutive tracked edits are grouped into one undoable action when the elapsed time between them is less than a configurable capture interval, measured in milliseconds between edits. The default interval is 500 milliseconds. Explicitly ending a capture group makes the next tracked edit a separate action.

- Undo removes tracked insertions and restores tracked deletions and formatting; redo reapplies those changes. By default, undo and redo preserve intervening remote attribute assignments. A caller can enable restoration of earlier attribute values despite such remote assignments.

- Callers can inspect whether an undo or redo is available and clear either history or both. Clearing without selecting histories clears both. An unavailable undo or redo leaves content unchanged. A new tracked edit after undo clears the redo history.

- Undo history notifications distinguish newly recorded actions, actions combined with an existing group, actions consumed by undo or redo, and cleared histories. Caller-attached action metadata remains available when that action is consumed. When undo or redo records an action in the opposite history, that recording notification precedes the notification that the original action was consumed. Clearing histories delivers a clearing notification only when at least one selected history was nonempty.

- A caller-supplied deletion condition can preserve selected content that undo would otherwise remove. Undo proceeds for other eligible content in the action.

- With historical-content retention enabled before the relevant edits, a caller can undo selected inserted and deleted content identities independently of an automatically recorded undo history, leaving unselected changes in place.

### FP-17: Subdocument lifecycle

- Shared content can additionally contain independent subdocuments as child values or attribute values. The containing document exposes its current subdocuments and their distinct document identities; multiple subdocument instances may share an identity without becoming one local instance.

- Parent-document updates reproduce subdocument references and their associated metadata and automatic-load preference. They do not transfer the subdocuments' edited content; each subdocument remains independently synchronizable.

- Notifications distinguish subdocuments added to the parent, removed from the parent, and requested for loading. A caller can request loading explicitly; repeating an already active load request produces no new load request.

- Remote subdocument references do not request loading by default. Enabling automatic loading makes the received reference request loading. Removing the containing child or attribute removes that subdocument from the parent's current subdocuments.

- Destroying a still-referenced subdocument releases that instance and replaces the parent's reference with an unloaded instance of the same document identity. The replacement can subsequently request loading.

### FP-18: Runtime value validation

- Callers can validate documents, shared nodes, renderers, content-identity selections, metadata maps, and paired insertion-and-deletion selections or metadata. Validation accepts values of the requested kind and reports nonmatching ordinary values as invalid without throwing.

- Validation distinguishes a document from a shared node, an identity selection from a metadata map, and paired plain selections from paired metadata maps. A paired selection requires both an insertion component and a deletion component of the requested kind; a missing or mismatched component is invalid. Unrelated additional fields do not invalidate an otherwise valid paired selection.

- A caller can restrict shared-node validation to a semantic name, a finite caller-supplied set of names, or a caller-supplied name condition. A nameless node fails a restriction to an explicit name or set of names; a supplied condition decides whether an absent name is accepted. An unrestricted node validation accepts both named and nameless shared nodes.

- A caller can constrain the values associated with content identities through a supplied value condition. A metadata map is valid only if every associated value satisfies that condition; an empty map satisfies it. Reusing a validator after a map is edited checks its current associations. Validation leaves the checked content and associations unchanged.
