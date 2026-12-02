# Quorvella Full Product Requirements

Quorvella supports local-first applications with collaboratively editable documents, retained history, durable storage, and peer synchronization. Its JavaScript, Rust, C, and command-line interfaces expose these capabilities for local use.

### FP-01: Structured documents and typed values

- Callers can create an empty document or initialize one from a nested map. The document root is a map with string keys; nested collections support maps, ordered lists, and editable text.

- Stored scalar values support null, booleans, immutable strings, byte sequences, signed 64-bit integers, unsigned 64-bit integers, 64-bit floating-point numbers, counters, and timestamps measured in milliseconds since the Unix epoch. Reading preserves the supplied scalar value and its meaningful type; an absent location remains distinguishable from a stored null.

- Callers can read nested values, enumerate present map entries and list elements, and obtain map and list lengths. List enumeration follows current element order. Native object identity and ancestry queries distinguish nested objects and identify their containing path.

- Native callers can read selected map-key or list-index ranges. Map ranges support inclusive, exclusive, or unbounded endpoints and compare keys lexicographically by Unicode code point and return entries in that order. List ranges use current element positions, support inclusive or unbounded lower endpoints, and support inclusive, exclusive, or unbounded upper endpoints. A range includes entries between its bounds, including a bounded endpoint exactly when it is inclusive.

- The JavaScript interface accepts exact integers from minus 9,223,372,036,854,775,808 through 18,446,744,073,709,551,615 when supplied through its arbitrary-precision integer representation; integers outside that range are refused as out of range. Floating-point storage preserves finite values, positive and negative infinity, and the distinction of a not-a-number value.

- JavaScript assignments of missing-value markers, functions, symbols, or object types other than the supported document values are refused as unsupported data. A missing-value marker nested inside a supplied collection is also refused. Assigning an existing collection from the same document to another location is refused as an attempt to reuse a document object.

- Ordinary JavaScript strings initialize editable text, while explicitly immutable strings initialize scalar strings. Ordinary JavaScript whole numbers within the signed 64-bit range use signed integer storage; nonintegral numbers, infinities, and not-a-number values use floating-point storage. On assignment, callers can explicitly choose signed integer, unsigned integer, or floating-point storage instead of this automatic numeric choice.

- Explicit JavaScript signed-integer choices accept whole numbers from minus 9,007,199,254,740,991 through 9,007,199,254,740,991; explicit unsigned-integer choices accept whole numbers from zero through 9,007,199,254,740,991. Other inputs to these choices are refused as invalid numeric values. Explicit floating-point choices preserve finite numeric values and infinities as floating-point values, including integral values.

- Callers can obtain the visible document as detached nested data. Changing its maps or lists does not edit the collaborative document. JavaScript detached data remains mutable even when the source snapshot is frozen.

- The JavaScript interface refuses map keys naming the legacy accessor for an object's prototype as unsupported keys, both in direct assignments and anywhere within supplied nested collections.

### FP-02: Local changes and authorship

- Callers can group map assignments, map deletions, list insertions, list replacements, and list deletions into one local change. Reads within a change include its preceding edits; successful completion makes the grouped edits visible together. Replacing a collection with a new collection replaces its contents rather than combining the old and new collections.

- Deleting an absent map entry is accepted as an operation with no effect.

- Deleting a list element closes its position so subsequent elements move down by one. Nested objects retain their identity when surrounding list positions change. JavaScript assignment at an existing list index replaces that element, and assignment at the current list length appends an element; assignment beyond the current length is refused as an invalid list position.

- An explicitly rolled-back native transaction, or a JavaScript change whose editing callback raises an error, leaves the document contents and committed history unchanged. The original JavaScript editing error is propagated to the caller.

- A local edit that performs no operations leaves the committed history unchanged. Reassigning an unchanged, unconflicted scalar does not create a change. Callers can explicitly record an empty change, which adds a historical event without changing document contents.

- Each local writer has an actor identity. Callers can supply a writer identity or obtain a newly generated one, retrieve the active identity, and associate an optional author with a writer. Committed history exposes the authors present and the associations between authors and actors; unassociated actors remain distinguishable from associated actors.

- Changing the active author through the native interface gives subsequent edits a new actor identity when the author differs, while retaining the authorship of existing changes. Setting the same author again preserves the active actor identity.

- A change can carry a caller-supplied message and a timestamp measured in whole seconds since the Unix epoch. In JavaScript the default timestamp is the current whole Unix second; explicitly suppressing it records zero seconds. Native changes without a supplied timestamp record zero seconds.

- JavaScript editing requires the current writable document root. Editing a nested object as a document, nesting an editing operation on the same document, or editing an earlier snapshot after a successful change is refused as invalid editing use. Explicitly frozen JavaScript snapshots prevent direct changes to their exposed maps and lists.

- A successful JavaScript change returns the updated document while preceding snapshots remain readable with their preceding contents.

- Native mutations directed at a nonexistent object, using a map key on a sequence, or requesting sequence insertion into a map are refused as invalid collection operations.

### FP-03: Historical revisions and writable branches

- Every committed change has a stable identity. A document revision is identified by its causally latest changes, retaining multiple latest identities when concurrent changes have not been superseded by a later change. An empty history has no latest change identities.

- Given a revision present in the document, callers can read the document as it existed at that revision, including nested collection contents and values subsequently replaced or deleted. Later edits do not change that historical state. The empty revision reads as an empty document.

- Callers can create an independently writable branch of the current document or a known historical revision. A branch starts with the selected contents and history, receives a new actor identity unless the caller supplies one, and can be edited without altering the original document.

- JavaScript historical views are read-only; callers must create a writable branch to edit them. Creating a native historical branch with a change identity absent from the document is refused as an unknown revision.

- Callers can enumerate committed history in an order that places each change after its dependencies, inspect a stored change by its identity, and recover the document state at successive historical changes. Inspection exposes the change's authoring metadata, dependencies, and document edits. Historical snapshots returned alongside enumeration entries include all changes up to and including their entry in that enumeration. Looking up an unknown change reports its absence.

### FP-04: Concurrent document merge and conflict resolution

- Replicas edited independently under distinct actor identities can combine their histories without a server. Merging retains nonconflicting changes from both replicas. Replicas containing the same changes expose the same contents and conflicts regardless of merge order, and receiving already incorporated changes does not repeat their effects.

- Concurrent assignments to the same map key or existing list element retain all competing values. Ordinary reads select a consistent winner from those values, and conflict inspection exposes the alternatives with identities that distinguish their assignments. Change timestamps do not determine the winner.

- An assignment made after observing all conflicting assignments resolves that location to the new value, including when the new value equals its previously visible winner.

- Independently assigned collections at the same location remain distinct conflicting collections rather than having their members combined. Callers can inspect the alternative collections and edit a selected alternative through the JavaScript conflict interface.

- Concurrent list insertions retain all inserted elements. Runs inserted consecutively into the same existing gap retain each run's internal order without interleaving the runs. Deleting the same existing element on multiple replicas removes that element once; insertions after an element remain present when that element is concurrently deleted.

- A concurrent assignment to an existing map entry or list element survives a deletion of that entry or element. Editing descendants of a concurrently deleted containing object does not restore the deleted containment.

- Different changes claiming the same sequence position for one actor are refused as inconsistent writer history.

### FP-05: Editing against a historical revision

- Historical editing extends local editing by using the caller's selected known revision as the read and edit scope instead of the latest state. The returned document combines the new change with the document's existing history, treating changes outside the selected revision as concurrent with the new edit.

- A historical edit reports the resulting revision of its own branch separately from the combined document revision.

- A historical edit with no operations leaves the document's revision unchanged and reports that it created no branch revision.

### FP-06: Collaborative counters

- Callers can store integer counters in maps and lists, supply an initial value, and increase or decrease them. A JavaScript counter created without an initial value starts at zero; an omitted increase or decrease amount means one.

- For counter totals within the signed 64-bit range, merging concurrent increments and decrements of the same observed counter produces its starting value plus every distinct applied adjustment.

- An adjustment applies only to counter assignments the adjusting change observed. A concurrently assigned replacement counter does not inherit an adjustment made against an older counter.

- Native adjustment of a location with no counter alternative is refused as a missing counter, including a missing location or a location holding only another type. A location with a counter among its conflicting alternatives can still receive an adjustment to that observed counter.

- JavaScript counter adjustments outside a local editing callback are refused as invalid editing use.

### FP-07: Collaborative text editing

- Callers can create editable Unicode text in maps and lists, read its current string content, and insert, delete, or replace a portion of it within a local change. A positive deletion amount removes text after the supplied position; a negative amount removes text before it.

- Text positions and lengths in JavaScript count UTF-16 code units. Native Rust permits counting UTF-8 bytes, UTF-16 code units, or Unicode code points; its default counts Unicode code points. C supports UTF-8 byte and Unicode code-point indexing; the supplied native library counts Unicode code points. Counts apply to the sequence text for both editing positions and reported lengths. UTF-8 and UTF-16 units follow the Unicode Standard, version 17.0.

- Concurrent insertions into the same existing text gap preserve both inserted runs, keep each run's character order, and converge without interleaving the runs. Deleting observed text does not remove characters inserted concurrently into that text by another replica.

- Callers can update an existing text object by supplying its desired complete string. The local result contains that string and retains the identity of the text object.

- Text editing directed at a missing path or a value that is not editable text is refused as an invalid text target. JavaScript text-editing operations outside a local editing callback are refused as invalid editing use.

- Native Rust additionally supports extended grapheme-cluster positions and lengths for text inserted in that counting mode, when edits do not split or combine retained clusters or join separately inserted runs into one cluster. Counts follow Unicode Standard Annex 29, revision 47, default extended grapheme-cluster boundaries over the sequence text.

### FP-08: Stable sequence cursors

- Callers can retain a cursor identifying the position of an element in a sequence and resolve it against a later or historical version of that same sequence. Insertions and deletions before a surviving referenced element change its numeric position without detaching the cursor from that element. Text cursors can be shared with a replica containing the referenced history.

- A cursor can be saved and restored without changing the sequence position it identifies.

- When the referenced element is deleted, forward-moving cursors resolve to the next surviving element that was visible when the cursor was created, or the sequence end if none survives. Backward-moving cursors resolve to the preceding surviving element that was visible when the cursor was created, or the start if none survives. The default movement is forward.

- Start and end cursors continue to resolve to the sequence start and current length respectively. In JavaScript, a negative position creates a start cursor and a position at or beyond the text length creates an end cursor.

- JavaScript text operations accepting a position also accept a text cursor.

- Malformed cursor representations are refused as invalid cursors on restoration or resolution. Native string restoration supports nonempty ASCII inputs; malformed byte representations and JavaScript malformed strings are also refused. Nonempty ASCII strings consisting only of whitespace, empty byte sequences, and byte sequences beginning with byte 255 are malformed cursor representations. Resolving an element cursor against a different sequence is refused as an invalid cursor.

### FP-09: Rich-text marks

- Callers can attach named scalar-valued marks to editable text ranges, read the marked ranges, and read the effective marks at a text position. A marked range includes its starting position and excludes its ending position. Marks with different names can overlap without removing each other.

- Removing a named mark from a subrange clears that name there while retaining its coverage outside the removed subrange. Assigning a null mark value clears the named formatting for its range.

- A mark can inherit insertions at its beginning only, its end only, both boundaries, or neither boundary. Insertions inside an existing marked range inherit its formatting. Without an explicit boundary choice, new marks inherit at the end only.

- Editing text before a marked range moves its reported positions with the marked content. Concurrent assignments of different values to the same mark name in overlapping ranges yield one consistent effective value at each affected position on replicas with the same history.

- Native historical mark reads expose formatting at the selected revision. Mark operations directed at a target other than editable text, or with an unrecognized boundary-expansion choice, are refused as invalid mark requests.

- Assigning a mark after observing an earlier mark with the same name replaces that name's effective value in the newly assigned range and retains the earlier value outside that range.

### FP-10: Rich-text blocks and span reconciliation

- Callers can insert block markers among text, read their map-valued attributes, replace a marker's attributes, and remove markers without deleting adjacent text. A marker remains distinguishable from ordinary text in rich-text span reads. Plain-string reads represent each marker by the Unicode object replacement character, code point 65,532.

- Rich-text span reads return the ordered text and block content together with effective text marks. A historical span read returns the blocks, text, and marks of that selected revision.

- Callers can replace a text object's desired rich-text spans, including text, block attributes, and marks. The resulting rich-text content matches the supplied spans.

- New marks created by span reconciliation inherit at the end boundary by default. Callers can choose a default boundary-inheritance policy and override it by mark name; a policy for a particular mark takes precedence over the supplied default.

- Block mutations directed at a target other than editable text are refused as an invalid block target. Removing or replacing a block beyond the text's last position is refused as an invalid position. JavaScript block or span mutations outside a local editing callback are refused as invalid editing use.

### FP-11: Incremental change exchange

- Callers can obtain the last local change, all committed changes, or the changes absent from a supplied known revision, and apply those changes to another document. A document with no local change reports that there is no last local change.

- A change received before its dependencies remains unapplied until those dependencies arrive, after which its effects become visible without the caller resending it.

- Callers can discover missing prerequisite change identities for received changes, distinguishing a document with unresolved prerequisites from one whose prerequisites are all available.

- Changes whose encoded content is malformed are refused as invalid changes. When an incoming group is refused for inconsistent writer history, none of the other new changes in that group is incorporated.

### FP-12: Durable document storage and incremental saves

- Callers can save a complete Quorvella document and load it again with its visible values, supported scalar types, object identities, conflicts, authorship associations, revision identities, and committed history intact. The loaded document can receive further local and remote changes. Saving and loading an empty document succeeds.

- A document that refused a merge for inconsistent writer history can still be saved and loaded with the same retained contents.

- Callers can save only changes since the preceding full or incremental save, or since a supplied known revision. Incremental output can be appended to the corresponding saved history or imported into a document containing that starting history. Incremental output can also be loaded on its own, enabling missing-change loading when prerequisites are absent.

- Incremental loading accepts complete saved documents and complete encoded changes into an existing document, retaining its existing history and combining new changes.

- Ordinary loading refuses malformed or truncated document content and document data whose integrity checks fail as invalid saved data. Standalone change data with absent dependencies is refused as incomplete history unless the caller explicitly enables loading with missing changes.

- Native callers can load a document while converting its currently visible immutable string values in maps and lists into editable text with the same content. The conversion leaves the preceding history available; loading without this option preserves immutable string values.

### FP-13: Snapshot rescue for invalid historical marks

- Native callers can explicitly request snapshot rescue for an otherwise readable saved document rejected by normal loading because its history closes a zero-length mark before the corresponding opening. Rescue returns the current map, list, scalar, and text values recorded by that document's non-formatting edits as ordinary nested data. Snapshot rescue also accepts valid saved documents.

- The rescued result contains a snapshot of current values rather than a writable continuation of the original collaborative history. Rescue still refuses saved data with invalid checksums or an incomplete initial document as malformed data.

### FP-14: Document patches and revision differences

- Callers can request a difference between two known revisions as document edits that transform the first selected contents into the second selected contents, in either historical direction.

- Native callers can request the changes since their preceding difference checkpoint. Each incremental difference advances the checkpoint to the current revision; callers can also explicitly advance or reset it. Resetting the checkpoint returns it to the empty revision. Explicit revision comparisons do not consume the outstanding incremental differences.

- Callers can restrict a revision difference to a selected nested object. By default the result includes changes within its descendants; a shallow comparison includes direct changes to the selected object and excludes edits inside retained descendants.

- JavaScript subscribers can receive the edits caused by local changes, merges, and imported history together with the document states before and after the operation. Notifications identify which kind of operation caused the transition. A callback supplied for an operation takes precedence over the document's callback.

- Applying assignment, sequence insertion and deletion, counter adjustment, and text insertion patches to matching ordinary nested data updates maps, lists, scalar values, counters, and text to the represented visible state. Applying rich-text patches within a JavaScript editing callback also updates marks and embedded block attributes. Plain nested data receives the plain-text projection of embedded blocks and formatting.

- Malformed revision selections are refused as invalid revision requests. Applying a patch whose target has the wrong collection type is refused as an invalid patch target.

### FP-15: Peer synchronization

- Two peers can synchronize Quorvella documents through caller-delivered messages over a reliable, ordered bidirectional connection, maintaining independent synchronization state for each peer. Continued delivery until neither peer has another message to send gives both peers the combined history and document state, including when they begin empty, with shared history, or with concurrent changes. For an exchange starting with at most 100 committed changes at each peer, with no new edits or policy changes during the exchange, the peers reach a state with no further outgoing messages within 1,000 bidirectional rounds. One round requests an outgoing message once from each peer and delivers each available message to the other peer before the next round. This bound applies independently to each connection, including connections among up to three peers and connections with a fixed read-only policy.

- A synchronized connection can be reused after further edits to exchange the newly available changes. Message generation can report that no message is currently available while awaiting a response as well as when synchronization is settled. For a peer holding at most 100 committed changes, if responses are withheld and no edits or policy changes occur, repeated outgoing-message requests report no available message within 1,000 requests.

- Callers can persist and restore the corresponding peer's acknowledged history as synchronization state and continue synchronization with that peer. Restoration retains acknowledgement of the history known at persistence time. A peer that loses its document contents can synchronize again with a peer retaining the history.

- Callers can determine whether the remote peer has acknowledged all changes currently present locally. The result distinguishes an unacknowledged local edit from a document whose current changes the remote peer has acknowledged.

- A connection configured as read-only refuses to incorporate incoming peer changes while still sending its own changes. The other peer can observe that policy. Switching the connection back to read-write permits incorporation of the previously withheld remote history.

- Incoming synchronization changes can produce document patch notifications describing their visible effects and identifying synchronization as the cause. Malformed encoded messages or persisted synchronization states are refused as invalid synchronization data.

- Callers can inspect a valid synchronization message without applying it. Inspection exposes the sender's advertised revision, requested prerequisite changes, and carried encoded document history.

### FP-16: Author-based visibility boundaries

- Author visibility refines current and historical document reads: callers can hide an author's changes outside the causal history of a chosen inclusive revision boundary. Among contributions present in the selected document revision, the view applies that author's contributions contained in the boundary and omits their later or concurrent contributions outside it. An empty boundary hides all contributions by that author.

- Setting or removing an author visibility boundary changes the visible document without adding or removing committed changes or changing its revision identities. Removing a boundary restores that author's retained contributions, and callers can distinguish an author with a configured boundary from an author without one.

- Boundaries apply to contributions made through any actor associated with the selected author. When some boundary identities are unknown, that author's visible contributions are limited to the available history of the known boundary identities. Receipt of missing boundary history reveals that author's contributions contained in the expanded boundary.

- Changes by a masked local author are still recorded, saved, and exchanged, but do not become visible outside that author's boundary. Sequence edits target positions in the visible sequence.

- Visibility boundaries are local viewing policy. Saved and exchanged document history retains the hidden changes; another document without the policy can expose them. A newly loaded document does not inherit a policy merely from the saved document bytes.

- Patch notifications and revision differences reflect the selected visibility policy, including restored values after a boundary is revealed or becomes available. Reapplying an unchanged policy produces no visible-transition callback. JavaScript attempts to mutate visibility on a historical or outdated snapshot, or inside an editing callback, are refused as invalid visibility mutation.

### FP-17: Change bundles and history fragments

- Callers can export a selected set of known changes as a Quorvella bundle, inspect its changes and dependencies outside the selection, and import it into a document. Once its external dependencies are available, importing preserves the selected changes' identities, metadata, and effects. Selecting an unknown change for a bundle is refused as unavailable history.

- Callers can obtain history fragments covering the document's committed changes, query an available fragment by its head identity, and select fragments by a single reported level or a range that includes its lower bound and excludes its upper bound. Fragment enumeration is ordered from older history toward newer history; an unavailable fragment lookup reports absence.

- Fragment metadata distinguishes member changes, prerequisites outside the fragment, and interior checkpoints. Each fragment contains its own head among its members; checkpoints are member changes other than the head.

- Callers can export fragment content and loose commits and import them to reconstruct the complete document and its revision identities. Loose commits are level zero; the default bundled-fragment export excludes loose commits, while unfiltered metadata includes them. Bundled fragments have positive integer levels.

- Commit-shaped imports whose supplied identity or parent history disagrees with the encoded change are refused as inconsistent commit data. Fragment imports use their encoded content for document effects; importing valid fragments and commits can notify subscribers of their visible edits and distinguish those two import operations. Accompanying fragment metadata need not agree with the encoded history.

- Reading a malformed encoded bundle is refused as invalid bundled history.

### FP-18: History-preserving document anonymization

- For documents whose map keys and mark names contain neither characters below code point 32 nor code point 127, callers can obtain a separate anonymized Quorvella document without changing the source document. The result remains loadable and retains the change-dependency relationships, numbers of changes and edits, collection shapes, object and scalar types, and relative sequence positions of the original history. Public change inspection retains each change's per-writer sequence number, starting edit coordinate, and ordered edit kinds.

- Anonymization replaces actor identities, nonempty map keys, nonempty mark names, numeric scalar content, counter adjustments, timestamp scalar values, and nonempty binary values throughout committed history, including replaced or deleted data.

- Repeated structural names remain consistent and distinct structural names remain distinct within the result. Strings retain their UTF-8 byte lengths and UTF-16 code-unit lengths, measured under the Unicode Standard, version 17.0. Content strings and change messages retain characters with the Unicode Standard, version 16.0, White Space property and ASCII control characters at code points zero through 31 and 127 in their original positions, replacing other characters. Strings also retain their Unicode code-point counts, and retained character positions are counted in code points. Binary values retain their lengths.

- Recorded change timestamps and nonempty application metadata bytes are replaced.

- Anonymizing a JavaScript historical view includes only the history selected by that view. The command-line operation refuses an output file that resolves to the input file and leaves an existing output file intact if reading or anonymizing its input fails.

### FP-19: JSON document interchange

- Callers can import a JSON object containing nested objects, arrays, strings, numbers, booleans, and null into a Quorvella document and export its current visible contents back to JSON. For finite numbers representable by the supported scalar numeric types, the exported values preserve the imported data and list order.

- JSON import requires an object at the root. Malformed JSON and nonobject roots are refused as invalid document input.

- Editable text exports as string content; scalar strings remain strings, counters and timestamps export as their numeric values, and byte sequences export as ordered numeric byte values.
