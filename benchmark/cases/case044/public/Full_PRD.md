# Velnora Database — Full Product Requirements

Velnora Database is a persistent key value NoSQL database accessed by Redis clients, with namespace isolation, structured data, search, replication and externally managed clustering.

### FP-01: Configurable Redis-compatible service and secure connections

- Operators can start the database with a configuration file, command-line settings, or defaults. Command-line settings override corresponding file settings. Invalid setting values or an unavailable requested configuration file prevent successful startup with a configuration failure.

- An administrator can inspect effective settings and change the client count limit, idle timeout, administrator password, hash creation mode, hash length mode, slow-operation threshold and record limit, TLS client-certificate policy, and client-output limits while the server is running. Rewriting a configured writable configuration file preserves effective settings across restart. Unknown or invalid setting changes and runtime changes to listener addresses or ports are refused as configuration errors. Rewriting without a configuration file is refused as a missing persistence destination.

- Operators can rename or disable public commands through configuration. The configured replacement invokes the original operation, while the old or disabled name is refused as an unknown operation.

- Authorized clients can open simultaneous connections over configured TCP listeners or a configured Unix domain socket, send binary-safe requests, and receive the result of each request. Sequential and pipelined requests on a connection produce replies in request order.

- New connections use Redis protocol version 2. Clients can negotiate version 3, which is enabled by default, without changing the data operations performed. When version 3 is disabled, requesting it succeeds using version 2. Versions outside two and three are refused as unsupported.

- Connectivity checks succeed on an operational connection, echo requests return the supplied payload, and a requested connection close ends that client session without terminating other sessions.

- Unknown operations and incorrect argument counts are refused as invalid requests. Malformed request framing is refused as a protocol error and closes that connection; an HTTP request sent to the database listener is disconnected.

- With TLS support enabled and server credentials configured, clients can perform database operations over encrypted connections. Plaintext connections to a TLS listener fail. Client-certificate policies allow certificates to be required, optional, or not requested. Both required and optional policies request a certificate and reject an untrusted certificate if presented; only the required policy rejects a missing certificate. The unrequested policy does not request a client certificate. Certificates are required by default when a TLS listener is enabled; TLS listeners are disabled by default.

- A configured limit on simultaneous clients refuses additional connections once the permitted count is reached. A configured positive idle timeout disconnects idle clients after that many seconds; zero disables idle disconnection.

- Each string argument in a request is limited to 536,870,912 bytes by default. Operators can choose a maximum from 1,048,576 through 4,294,967,296 bytes; an argument larger than the configured maximum is refused as too large. A declared length above the effective maximum is a protocol error, refused when its length line is received without waiting for the payload. An out-of-range maximum is refused, but that failed update need not preserve the previous effective maximum; a subsequent valid update establishes the effective maximum.

- Idle disconnection is disabled by default. Client-output limits are disabled by default. Without configuration enabling cluster mode or numbered databases, the server uses standalone token-namespace mode.

### FP-02: Authentication and namespace isolation

- When an administrator password is configured, unauthenticated data requests are refused as authentication required. A valid administrator password grants the default namespace and administrative operations; invalid credentials are refused as authentication failure. Without a configured administrator password, clients can use the default namespace and administrative operations without authentication.

- In the default namespace mode, an administrator on an instance with locally managed namespace definitions can create, inspect, list, update credentials for, and remove named namespaces. A namespace token authenticates a client to that namespace. The same key name in distinct namespaces identifies independent data.

- Namespace credentials cannot perform administrator-only configuration, namespace management, backup, or replication reconfiguration. Such requests are refused as insufficient privilege.

- Creating an existing namespace with a different token, or assigning a token already belonging to another namespace, is refused as a conflict. Repeating creation with the same name and token succeeds without changing it. Changing a namespace token makes the old token fail new authentication and the new token succeed.

- Namespace definitions and tokens survive restart. Namespace mutation is refused when the server has neither a configuration file nor namespace replication enabled, because no supported persistence destination is available.

- As an alternative to token namespaces, a positive configured database count enables per-connection selection of isolated numbered databases. Selection accepts integer indices from zero through one less than that count; malformed or out-of-range indices are refused. Namespace administration is refused in this mode, and startup with both numbered databases and either cluster mode or preconfigured non-default namespaces is refused as incompatible configuration. With numbered databases disabled, database-selection requests succeed without changing the selected namespace.

- Creating or changing namespace credentials requires a configured administrator password and is refused in cluster mode. Nonempty namespace names containing printable ASCII characters are supported up to 255 bytes; longer names and the reserved default namespace name are refused. The administrator password and upstream authentication secret cannot be reused as namespace tokens. Removing the administrator password is refused while named namespace definitions loaded from the configuration file at startup remain configured. Setting credentials for a nonexistent namespace with a supported name creates it; deleting a nonexistent namespace is refused as missing data.

### FP-03: Persistent keyspace and key lifecycle

- Completed writes remain readable after a clean server shutdown and restart using the same database. Stored value types, collection contents, and unexpired key deadlines survive that restart.

- Clients can distinguish a missing key from each stored value type, test existence, and delete keys. Deletion counts existing keys removed, and deleting a missing key does not create data. Single-value operations requiring a particular stored type refuse an incompatible type, except operations that explicitly replace the whole value; batch string reads treat incompatible values as unavailable.

- Clients can assign relative or absolute key expiration in seconds or milliseconds, inspect remaining lifetime or absolute deadline. Relative expiration adds the supplied duration to the current time; absolute expiration uses time since the Unix epoch. Once a positive deadline passes the key behaves as missing. Negative relative durations are supported when their resulting millisecond deadline is positive and make the key missing once that deadline has passed. Zero relative duration assigns the current millisecond as the deadline, and the key behaves as missing after that millisecond has passed. Setting expiration on a missing key reports no change. Malformed time values are refused as invalid time. Time conversion and addition are supported when their millisecond results are positive and fit a signed 64-bit integer.

- Lifetime inspection distinguishes a missing key, a persistent key, and an expiring key. Removing expiration preserves the current value and makes it persistent.

- Clients can rename a live key with its value and expiration, replacing the destination or refusing to replace it according to the requested collision policy. Renaming or copying a missing source is refused as missing data. Copying a key produces an independent destination with the source contents and expiration; an existing destination is retained unless replacement was requested.

- Clients can enumerate keys by glob pattern and continue cursor-based enumeration until completion. For an unchanged keyspace, a complete enumeration includes every matching live key and excludes nonmatching keys; requested page size is a work hint rather than a promise of an exact number of results. A random-key request returns a live key or absence for an empty keyspace.

- Clients can clear their selected namespace. Administrators can clear all namespaces. After completion, affected keys are missing and unaffected namespaces retain their data.

- An administrator can retrieve recorded database changes in write order after a supplied change position, continue from the returned position without replaying already returned changes, and distinguish available changes from no newer changes or a position whose retained history is unavailable. A requested change-page limit must be an integer from one through 1,000; other limits are refused as out of range.

- An authenticated client can move a live key into a namespace selected by a valid destination token. A successful move makes the source key missing and preserves its contents and deadline at the destination. A missing source, an existing destination or a move within the same namespace leaves the data unchanged and reports no movement; an invalid destination token is refused as authentication failure. Moving between namespaces is refused when administrator authentication is not configured.

- Glob matching is case-sensitive over key bytes: a wildcard matches any sequence, a single-position wildcard matches one byte, character classes match a listed byte or an inclusive range, a negated class excludes those bytes, and escaping makes the following metacharacter literal.

- Renaming or copying a live key to itself leaves it unchanged. With replacement permitted this succeeds; with replacement forbidden it reports no change.

- Time-to-live inspection in seconds truncates remaining milliseconds to whole seconds; inspection in milliseconds uses the remaining millisecond duration. Absolute-deadline inspection in seconds truncates the millisecond deadline to whole seconds.

- Administrators can disable retained change history by setting both its age and size retention controls to zero. In that mode, synchronous data flushing makes the flushed changes unavailable through an earlier continuation, without removing current database contents. Before subsequent writes, requesting those changes is refused as unavailable history; a continuation already at the current end still reports no newer changes.

### FP-04: Strings, numeric values and bit operations

- Clients can store and retrieve binary strings, including empty strings, individually or in batches. Batch reads preserve requested key order and distinguish unavailable values. Unconditional assignment replaces the entire previous value and removes its old expiration unless retention of expiration was requested.

- Conditional assignment can require that a key exist or be absent; an unmet condition leaves the value unchanged and is distinguishable from a successful write. A batch assignment requiring absent keys is atomic and changes none of its destinations if any destination already exists. Clients can atomically retrieve the previous string while replacing or deleting it.

- Clients can append bytes, obtain byte length, read byte ranges, and overwrite bytes at a nonnegative offset. Writing beyond the current end fills the intervening gap with zero-valued bytes. An invalid negative write offset is refused as out of range.

- Clients can increment or decrement signed 64-bit integer values and increment floating-point values within the finite IEEE 754-2008 binary64 numeric domain. Missing numeric strings begin at zero. Non-numeric values, integer overflow, non-finite floating operands, or a floating result outside that finite domain are refused as invalid arithmetic without replacing the stored value.

- Clients can compare a stored string with an expected value and replace or delete it only on equality. A mismatch and a missing key are distinguishable from a successful conditional mutation. Assignment and deletion can also require inequality, or equality or inequality against a previously obtained content digest. Equality requires an existing matching value; inequality also accepts a missing key for assignment. Digest inspection returns absence for a missing key and a repeatable identity for equal string contents; digest-based conditions compare against that identity.

- Clients can read or write individual bits, count set bits in a whole value or selected byte or bit range, and find the first requested bit. Values created by individual bit writes can be combined using conjunction, disjunction, exclusive disjunction, or single-value negation. Values created by individual bit writes can also be retrieved as their binary string representation. Unwritten bits read as zero. Bit offsets must be integers from zero through 4,294,967,295 and assigned bits must be zero or one; other inputs are refused as out of range.

- Clients can read, assign and increment signed bit fields of 1–63 bits, nonnegative signed 64-bit fields, or unsigned fields of 1–63 bits. Fields on existing ordinary strings use most-significant-bit-first order within bytes and interoperate with byte and individual-bit access. Values created through field operations support logical field access, without a guarantee of byte interoperability. Overflow can wrap, saturate at the representable boundary, or leave the field unchanged with a failed-field result; wrapping is the default. Read-only field requests refuse mutations.

- For two stored strings, clients can obtain a longest common subsequence, its length, or matching position ranges. The returned subsequence preserves order in each source and has maximal length; a requested minimum match length filters reported position ranges. Position ranges describe maximal runs of consecutive matches that advance by one byte in both sources; the filter omits only runs shorter than the requested minimum.

- Clients can assign a string together with a relative or absolute expiration in seconds or milliseconds, and read a string while setting, retaining or removing its expiration. Nonpositive string-assignment time arguments are refused as invalid time; a positive past absolute deadline leaves no live value. Failed presence or comparison conditions retain both the old value and its expiration. Append, range overwrite and numeric increments preserve existing key expiration.

- Batch string assignment is unconditional by default and can instead require all destinations to be absent or all to be present, with no requested destination changed when that condition fails. A shared requested deadline or retention of existing deadlines applies to successful assignments.

- Individual bit positions count from the most significant bit of the first byte. Bitwise combinations treat missing inputs and bytes beyond shorter inputs as zero; their result has the longest input length, while negation has its single input length. Field reads beyond the stored end return zero-valued bits; field writes extend with zeros.

- Inclusive byte range reads count negative indices from the end, clip bounds to the value, and return no bytes if the key is missing or the resulting range is empty. Missing strings have length zero and supply empty input to append or range overwrite.

### FP-05: Hashes and expiring fields

- Clients can set, conditionally create, retrieve and remove named fields within a hash, including empty field names and values. Batch retrieval retains the requested field order and distinguishes missing fields. Enumeration returns field names, values, or pairs; cardinality reports the number of fields.

- Clients can increment signed 64-bit integer field values or floating-point field values within the finite IEEE 754-2008 binary64 numeric domain, creating a missing field from zero. Invalid numeric contents, non-finite floating operands, integer overflow, and floating results outside that finite domain are refused without replacing that field. Cursor-based field enumeration can restrict matches to a literal prefix followed by a wildcard matching any suffix and covers all such matches in an unchanged hash.

- New hashes default to the legacy mode, which has no per-field expiration. Selecting the field-expiration mode enables deadlines on subsequently created hashes; changing that selection does not convert existing hashes. Expiration requests against legacy hashes are refused as unsupported for that hash.

- For hashes created with field expiration, clients can assign relative or absolute field deadlines in seconds or milliseconds, inspect deadlines or remaining lifetimes, and remove deadlines. Expired fields behave as missing. Missing fields, persistent fields and fields with live deadlines are distinguishable.

- Field-deadline assignment can require no existing deadline, an existing deadline, a later deadline, or an earlier deadline. A persistent field is treated as having an infinite deadline for comparisons. A failed condition leaves that field unchanged; zero or past deadlines remove qualifying fields immediately. Time arguments must be nonnegative integers and the resulting absolute millisecond deadline must not exceed 70,368,744,177,663; other times are refused as invalid time.

- Replacing a field value clears that field’s old deadline, whereas numeric increments preserve a live field deadline. Conditional field creation regards expired fields as absent.

- Accurate hash length is the default and counts only live fields. The selectable approximate mode may include expired fields not yet removed but must include every live field and cannot exceed the number of stored, not explicitly deleted fields.

- Clients can set multiple fields with one expiration policy, either unconditionally or only when every named field is absent or every named field is present. A failed presence condition changes none of the requested values. The default assignment removes old field deadlines; clients can instead keep existing deadlines or assign a shared relative or absolute deadline. Clients can retrieve multiple fields in request order while retaining deadlines by default, replacing their deadlines, or making the fields persistent. Assigning a past deadline during retrieval returns each live value and removes that field. Missing fields remain missing. These operations preserve an existing whole-key deadline.

- Ordinary multi-field hash assignment reports how many distinct fields it creates; replacing an existing live field does not increase that count. Multi-field removal reports the number of distinct live fields actually removed, ignoring missing and repeated field names. Combined assignment with an expiration policy reports whether the operation applied. Removing the last field makes an ordinary hash key missing. Combined multi-field assignment uses the last supplied value for a repeated field, and evaluates its presence condition once for that distinct field.

- Field expiration does not extend a whole-key expiration. Whole-key expiration makes all fields unavailable even when their own deadlines are later. Field deadline inspection uses Unix time; relative field deadlines add the requested duration to current time. Field lifetime and deadline inspection in seconds rounds upward from milliseconds; millisecond inspection uses integral milliseconds. A successful change, an unmet deadline condition and a missing field are distinguishable per field.

### FP-06: Lists and blocking queues

- Clients can push and pop binary elements at either end of a list, query length, read inclusive ranges or indexed elements, replace indexed elements, insert relative to the first matching pivot from the head, trim to a range, and remove matching elements from the head, tail, or both according to the requested count. End-relative negative indices are supported.

- A push can require an existing list, leaving a missing key absent. Missing-list reads return absence or an empty collection as appropriate to the requested read. Replacing an element at an unavailable index is refused as out of range; inserting around a nonexistent pivot reports that no insertion occurred.

- Clients can locate matching elements by occurrence and limit the number of positions returned. List positions refer to the current order, beginning at zero. Positive occurrence ranks search from the head and negative ranks from the tail; zero rank is refused. The default rank is one. A zero result-count limit returns all qualifying matches.

- Clients can atomically move an element between selected ends of two lists, including within one list. The source loses the same element the destination receives, and no element is lost if the destination has an incompatible type.

- Blocking pops and moves wait when their sources are empty, complete when an eligible element becomes available, and return absence when a positive requested timeout expires. A zero timeout waits without a deadline. For an immediate pop across several nonempty source keys, the first source in request order is selected. Payload retrieval through blocking pops is supported for nonempty elements.

- Multiple pushed elements are applied in request order at the selected end. Scalar pops preserve binary elements, including empty elements. Counted pops and multi-element queue pops preserve nonempty elements in removal order and can request up to a supplied count, returning all available elements when fewer exist. Their payload fidelity for empty elements is not guaranteed. Removing the last element makes the list key missing.

- List ranges and trimming use inclusive bounds clipped to the list; an empty resulting range returns no elements or removes the entire list, respectively. Removal with a positive count removes up to that many matches from the head, a negative count from the tail, and zero removes all matches.

### FP-07: Sets and sorted integers

- Clients can add, test and remove unique binary members, inspect cardinality, enumerate members and continue member enumeration filtered by a literal prefix followed by a wildcard matching any suffix. Adding an existing member does not increase cardinality; a missing set has no members.

- Clients can obtain or store union, intersection and difference of sets, and obtain intersection cardinality with an optional positive stopping limit. Stored results replace the destination. Missing sources contribute empty sets.

- Clients can move a member from one set to another atomically. A missing source member leaves both sets unchanged; a type conflict is refused without losing the member.

- Clients can sample members without modifying a set or pop members while removing them. Without a count, sampling returns one member or absence for an empty set. Nonnegative sample counts select without replacement and return distinct existing members up to the lesser of that count and cardinality; negative sample counts select with replacement and return the magnitude of that count when the set is nonempty. Popping never returns the same removed member twice.

- Sorted integers store unique unsigned 64-bit integers and support insertion, membership, removal, cardinality, ascending or descending traversal, and value-bounded ranges with inclusive or exclusive ends. Batch insertion and removal support distinct member arguments and report the number of members actually added or removed; reinserting members already stored by an earlier request does not increase cardinality. Ordinal traversal can resume after a supplied member and apply an offset and a result count. Negative, non-integer, or overflowing members are refused as invalid integers.

- Complete cursor-based enumeration of an unchanged set includes every member matching the supported prefix filter. Sorted-integer ordinal traversal applies a nonnegative offset after its supplied resume member, excludes that member, and returns at most the requested positive count. Without an explicit resume member it omits member zero.

### FP-08: Sorted sets and geospatial queries

- Clients can add, remove or update unique members with floating-point scores, including positive and negative infinity, increment scores, retrieve scores and ranks, and enumerate in ascending or descending score order. Equal scores are ordered by binary member value. Conditional updates can require presence, absence, a greater score, or a smaller score; a failed condition leaves the member unchanged. Assignment reports newly added members by default, or added and score-changed members when change counting is requested. A score that is not a number is refused.

- Clients can count, return, remove or store sorted-set ranges selected by rank or by inclusive or exclusive score bounds. Lexicographic member ranges are supported for equal-scored members. Requested offsets and counts restrict the result; reverse requests reverse the selected ordering.

- Clients can combine sorted sets by union, intersection or difference and optionally store the result. Weighted unions and intersections multiply source scores by their supplied weights and combine coincident members using sum, minimum, or maximum, with sum as the default.

- Clients can pop the lowest- or highest-scored members, immediately or by waiting for a source to become nonempty. A positive blocking timeout yields absence if no member becomes available; zero waits without a deadline.

- Clients can associate geographic members with longitude and latitude, update their positions, and retrieve coordinates or distances between stored members. Longitude must be within −180 to 180 degrees and latitude within −85.05112878 to 85.05112878 degrees, inclusive; nonnumeric or out-of-range coordinates are refused.

- Distance results default to metres and can instead use kilometres, feet, or miles. Converted to metres, a result differs from the great-circle distance on a sphere of radius 6,371 kilometres by no more than 0.5 percent of that distance plus one metre. Retrieved coordinates differ from supplied coordinates by no more than 0.00001 degree per coordinate.

- Geographic searches with nonnegative dimensions select members inside a circle or a rectangle centred on supplied coordinates or a stored member, can order by increasing or decreasing distance and limit the result, and can store matching members with their geographic scores or distances. A circle uses the requested radius; a rectangle uses the requested full width east to west and full height north to south. A missing geographic source yields an empty search result, while a missing center member in an existing source is refused. Missing coordinate or distance data yields absence. Unsupported units are refused.

- Clients can sort lists, sets and sorted sets with at most 512 elements numerically or lexicographically in either direction, restrict the result by offset and count, select comparison values from related strings or hash fields, project source members or related values, and store the result as a list at a missing destination or in place of an existing list. Larger source collections are refused as too large; nonnumeric comparison values in numeric mode are refused as invalid numbers. A read-only sorting request refuses result storage.

- Ranks begin at zero. Sorted-set rank ranges are inclusive and accept negative ranks counted from the end. New members default to score zero before a requested increment. Score increments that produce a not-a-number result are refused without changing the member.

- Collection sorting defaults to increasing numeric order. Related-key lookup substitutes the current member into the requested key pattern; hash projection selects the requested field of that related key. A missing comparison value acts as zero in numeric sorting. Lexicographic sorting through related comparison values is supported when every comparison lookup exists, including explicitly empty values. A missing projected value is distinguishable as absent in returned results and becomes an empty list element when stored.

- Weighted sorted-set combination uses weight one for each source when no weights are supplied. Difference retains the scores from the first source. Missing sources contribute empty sets; stored results replace the destination.

### FP-09: Streams and consumer groups

- Clients can append ordered field-value entries under supplied or generated stream identifiers. An identifier contains a nonnegative millisecond time component and a nonnegative sequence component, each within the unsigned 64-bit range, ordered first by time and then by sequence. Dependable storage, traversal and generated advancement support millisecond components through 18,446,744,073,709,551,614; the larger representable millisecond component is outside these guarantees. The terminal supported identifier has that maximum supported millisecond component and the maximum unsigned 64-bit sequence component. Generated identifiers use the current Unix time in milliseconds with sequence zero when it exceeds the last time component; otherwise they advance to the next identifier, incrementing time and resetting sequence to zero if the sequence is exhausted. At the terminal supported identifier, further generation is refused. Explicit identifiers must be greater than the last identifier and cannot have both components zero; malformed, non-increasing or overflowing identifiers are refused.

- Clients can read inclusive or exclusive identifier ranges in either direction, inspect length and stream metadata, delete selected entries, and trim entries by maximum retained length or minimum retained identifier. Removing all entries retains the stream’s consumer-group state.

- Clients can read entries newer than a supplied identifier across multiple streams with a result limit. The limit applies separately to each requested stream. Blocking reads wait for eligible new entries and return absence on a positive timeout; zero waits without a deadline.

- Clients can create and destroy consumer groups, set a group’s delivery position, create or remove consumers, and inspect group activity. Per-group consumer listing is supported when the stream has one group. Creating a duplicate group is refused as a group conflict; creating a consumer in a missing group is refused as a missing prerequisite. Group reads are supported for existing groups.

- Group reads distribute newly delivered entries through the group position and, unless acknowledgment tracking is disabled, record them as pending for the receiving consumer. Clients can read their pending deliveries, inspect pending owners and delivery counts, and acknowledge entries to remove them from pending state. Rereading pending history increments the delivery counts of returned entries. Extended pending inspection with finite identifier bounds isolates the requested group even when other groups have pending entries. Unbounded pending inspection is supported when no other group has outstanding pending entries.

- Clients can claim pending entries for another consumer after the requested minimum idle duration, either by named identifiers or continued automatic claiming. Successful claims change pending ownership and subsequent pending inspection exposes the new owner; pending references to deleted entries can be removed by automatic claiming.

- Appending creates a missing stream unless creation was disabled. Entries preserve field-value order and repeated field names. Exact length trimming removes the oldest entries beyond the requested maximum; identifier trimming removes entries strictly older than the requested minimum.

- A new group starts at the supplied delivery identifier, or at the current end when requested. Each new entry is delivered to one requesting consumer. Reading a consumer’s pending history does not deliver another consumer’s pending entries. Acknowledging an entry not pending in the group reports no acknowledgment.

- A group can create its missing stream when explicitly requested; otherwise creation on a missing stream is refused. Removing a consumer removes its pending records and reports their count.

### FP-10: JSON documents and path mutations

- Clients can store JSON documents containing objects, arrays, strings, numbers, booleans and null, and retrieve an entire document or values selected by paths. A path can select the root, a named object member, a zero-based array position, all immediate members or elements, or matching descendants recursively. Selections can be composed to address nested data. Negative array positions count back from the end. Invalid JSON or malformed paths are refused as malformed input.

- Clients can replace selected values, set multiple document-path values together, retrieve across multiple documents, and delete selected values or an entire document. Creating a missing document requires a root assignment; a non-root assignment to a missing document is refused as missing data.

- Clients can inspect the type of selected values, object member names and counts, array lengths, and string lengths. Object-member, object-length, array-length and string-length inspections return per-selected-value absence for values incompatible with that inspection. Path reads distinguish a missing selection from a matching JSON null.

- Clients can append to strings; append, insert, pop, trim and search array elements; toggle booleans; and increment or multiply numbers. Each mutation affects selected compatible values and returns the resulting value or length. Incompatible selected JSON values remain unchanged and yield a distinguishable per-match absence result. A key holding a non-JSON value is refused as a type mismatch.

- Clients can clear selected objects and arrays to empty collections and selected numbers to zero, reporting the number of values changed. Already empty collections and zero-valued numbers do not increase that count.

- Clients can merge a supplied JSON patch at the document root according to JSON Merge Patch, RFC 7396, using the current document as the target and the supplied JSON value as the patch. At existing non-root selections, non-null patches apply the same standard independently to each selected value, while a null patch deletes the selected value from its containing object or array.

- Array insertion preserves the order of supplied elements and inserts before the selected index; insertion at the array length appends. An insertion index outside the range from negative array length through positive array length leaves that array unchanged and returns per-match absence. Array popping defaults to the last element, clips an out-of-range position to the nearest end, and returns absence for an empty array. Array trimming retains an inclusive index range clipped to the array.

- Array search on a nonempty array returns the first position equal to the supplied JSON value in a forward interval, or distinguishes no match. Positions start at zero; a negative position counts from the end. The start is inclusive and clipped to the first or last element; the end is exclusive and clipped between zero and the array length. An end of zero means the array length. Supported intervals have a normalized end not less than their normalized start. Without bounds, the entire array is searched.

- Assignment can create an object member under an existing parent object. Deleting a root selection removes the database key. Clearing leaves strings, booleans and null unchanged and does not count them as cleared.

- JSON input supports at most 1,024 nested object or array levels by default, counting the outermost container as one level. Operators can select a positive maximum nesting depth up to 1,024 for dependable storage and subsequent retrieval; an input exceeding the selected depth is refused as too deeply nested.

### FP-11: Probabilistic membership and statistical summaries

- Bloom filters support explicit creation with an integer initial capacity from one through 4,294,967,295 and a false-positive probability strictly between zero and one, insertion and membership queries, individually or in batches. Inserted items never become negative membership results. Missing filters answer negative; creation can be disabled for insertion into an absent filter, producing a missing-filter failure.

- For a Bloom filter with declared initial capacity from one through 10,000 and requested error probability from 0.001 through 0.1, populated with independently uniformly sampled 16-byte strings no further than that capacity, independent uniformly sampled 16-byte probes that were not inserted have false-positive probability no greater than three times the requested error probability, averaged over independently sampled populations. Filters can grow or be declared non-scaling. A non-scaling filter is full once its inserted-item count reaches its declared capacity. A full non-scaling filter refuses insertions not already reported present by membership queries as full. Recreating an existing filter is refused as a conflict.

- Cuckoo filters support reserving capacity, adding items including repeated occurrences, membership queries and deletion. When deletions are restricted to previously inserted occurrences, successfully inserted items remain positive until their occurrences are deleted. Capacity must be at least two; reserving an existing filter is refused as a conflict. Deletion from a missing filter is refused as missing data.

- HyperLogLog summaries accept byte strings, estimate distinct cardinality for one summary or the union of several, and merge summaries into a reusable destination. Repeated insertion of the same items does not change the estimate; empty or missing summaries count as zero. Merging the same input twice does not double its distinct count.

- For independent populations of uniformly distributed 16-byte strings with true distinct cardinalities from 1,000 through 10,000, HyperLogLog cardinality has absolute relative error at most five percent for at least 99 percent of populations, measured against their exact distinct counts.

- T-Digest summaries accept finite numeric observations, retain observation count and exact extrema, support reset and merge, and provide quantiles, forward and reverse ranks, values by rank, cumulative fractions and trimmed means. A merge normally includes existing destination observations; replacement excludes those observations unless the destination was also explicitly supplied as a source. Reset removes observations while retaining the chosen compression.

- For evenly spaced observations with a count from 100 through 10,000 and compression 100, a quantile is within two observation spacings of the point at the requested fraction of the span between the observed minimum and maximum. Endpoint fractions return the corresponding extrema. On the same populations, values retrieved by a valid zero-based forward or reverse rank, including rank zero, differ from the observation at that rank by at most five percent of the observed value span. Estimated ranks differ from empirical ranks by at most five percent of the observation count, cumulative fractions by at most 0.05, and trimmed means by at most five percent of the observed value span. An empirical forward rank counts observations strictly below the queried value; a reverse rank counts those strictly above it. Cumulative fractions count half the observations equal to the queried value.

- T-Digest compression is an integer from one through 1,000, defaulting to 100. On nonempty summaries, quantiles require fractions from zero through one. Trimmed means require a lower cut strictly smaller than the upper cut, both in that range. Invalid fractions on nonempty summaries, nonnumeric fraction arguments, nonnumeric observations and compression outside its range are refused. Empty summaries return undefined floating statistics, including for numeric quantile fractions outside the usual range, and a reserved undefined integer for estimated ranks; a missing summary is refused as missing data.

- Insertion into a missing Bloom filter creates it by default with capacity 100 and a requested false-positive probability of one percent; an explicitly supplied creation policy overrides those defaults. An insertion already reported present does not increase its inserted-item count. Clients can inspect that count and the current total capacity, which starts at the declared capacity, increases when a scaling filter expands, and remains unchanged for a non-scaling filter.

- Insertion into a missing Cuckoo filter creates it by default. Membership queries on missing filters return negative. Cuckoo filters can grow or use fixed capacity; a full fixed-capacity filter refuses further insertions, distinguishably from successful insertion.

- For a Cuckoo filter using default creation settings, populated with up to 1,024 independently uniformly sampled 16-byte strings, independent uniformly sampled probes not inserted have false-positive probability at most five percent. Deleting all occurrences of an item makes its membership subject to that same false-positive allowance.

- On a nonempty summary, a rank at or beyond the observation count returns positive infinity for forward lookup and negative infinity for reverse lookup.

### FP-12: Time series and label queries

- Clients can create and alter time series with labels in standalone mode, nonnegative retention duration in milliseconds and a duplicate-timestamp policy. A supplied label set replaces all labels previously assigned to that series. They can add timestamped numeric samples individually or across several series, request a current timestamp, retrieve the latest sample and inspect labels and sample metadata. Negative or malformed timestamps and nonnumeric sample values are refused.

- Duplicate-timestamp policies are rejection, keeping the first value, replacing with the last value, taking the minimum, taking the maximum, or summing values. Rejection is the default. A per-insertion policy can override the series policy. Rejected duplicate samples leave the existing value unchanged.

- Retention defaults to zero, retaining samples without an age limit. With positive retention, samples older than the latest timestamp minus that duration are excluded from range results and attempts to insert such old samples are refused as too old.

- Clients can retrieve timestamp ranges in ascending or descending order with inclusive time bounds, explicit timestamp filters and numeric value filters. Forward range retrieval also supports count limits. They can delete samples within an inclusive time range and increment or decrement the latest value at a requested or current timestamp.

- Range aggregation supports average, sum, minimum, maximum, range, count, first value, last value, population standard deviation, sample standard deviation, population variance and sample variance. Buckets use the requested positive duration in milliseconds and alignment origin; a sample belongs to the half-open bucket containing its timestamp. Alignment defaults to time zero. Returned bucket timestamps identify the beginning by default, or the requested midpoint or end of a bucket. Empty buckets are omitted by default.

- Clients can create a rule from a source series into a distinct destination series that writes the requested aggregate for completed time buckets. Both series must exist; a source already receiving a rule, a destination already receiving a rule, or a destination with its own downstream rule is refused as an incompatible rule relationship.

- In standalone mode, clients can find series by label equality, inequality, presence, absence, inclusion in a value set, or exclusion from a value set, then retrieve latest samples or ranges across those series. They can request all labels or selected labels, and group by a label with average, sum, minimum, maximum, range, count, population or sample standard deviation, or population or sample variance as the reduction. Label queries require at least one equality or inclusion condition; label-driven multi-series queries are refused in cluster mode. Assigning labels during series creation or alteration is also refused in cluster mode.

- Sample timestamps measure milliseconds since the Unix epoch. Latest-sample retrieval chooses the greatest timestamp rather than insertion order. Adding to a missing series creates it with the default retention and duplicate policy; explicit creation of an existing series is refused as a conflict. A missing series in range, latest-sample or metadata retrieval is refused as missing data.

- Numeric value filters are inclusive, and timestamp filters retain only the supplied timestamps. All supplied filters apply together before aggregation. A forward count limit restricts the returned raw samples. For forward aggregation with at most one selected sample per bucket, it restricts the returned aggregate buckets. Count-limited reverse selection and count-limited aggregation of multiple selected samples per bucket are outside these guarantees.

- Label conditions are conjunctive. Grouped results combine samples with the same timestamp among series carrying the same group-label value; a series lacking that label does not contribute to a group.

- An aggregation rule exposes a completed bucket when a later source sample enters a subsequent bucket; it does not expose the current partial bucket by default.

- Incrementing or decrementing uses the latest sample value as its starting value, or zero for an empty or missing series, creating a missing series. A requested timestamp earlier than the latest sample is refused as too old. At the latest timestamp, the adjusted value replaces that sample regardless of the series duplicate policy; a later timestamp adds the adjusted value as a new sample.

- For range aggregations and grouped reductions over nonempty groups of at most 100 integer-valued samples from -100 through 100, numeric results differ from their mathematical values by at most the larger of one trillionth in absolute value and one trillionth of the magnitude of the mathematical result. For variance and standard deviation, this accuracy guarantee applies when population variance is at least one; the sample-statistic accuracy guarantee applies to groups with at least two contributing samples.

### FP-13: Document and vector search

- Clients can create, list, inspect and remove named search indexes over hashes or JSON documents, restricting eligible document keys to those beginning with any supplied prefix. An index without a prefix restriction covers the chosen document type; hashes are the default document type. Simultaneous index maintenance covers nonoverlapping key-prefix populations, regardless of document type; an index without a prefix restriction covers keys outside prefixes claimed by other indexes. When vector indexes are used, all index definitions must be created before vector documents are inserted. Field categories are tags, numeric values and vectors. Duplicate index names and requests for a missing index are refused as index conflicts or missing indexes. Index definitions survive restart.

- Tag indexes split tag strings using a chosen single-character separator, defaulting to comma, and match without case sensitivity unless case-sensitive matching was selected. Clients can enumerate distinct indexed tags. A separator longer or shorter than one character is refused.

- For a key-prefix population consisting of live documents of the selected type, queries can select all indexed documents, match tags, apply inclusive or exclusive numeric bounds, combine predicates by conjunction, disjunction or negation, project selected fields, sort by a numeric field in ascending or descending order, and restrict results by offset and count. Matching document identifiers and requested field values are returned. Without an explicit projection, all indexed fields are returned; without a limit, all matches are returned. Both the supported SQL subset and RediSearch query language dialect 2 express these selections.

- Changes to indexed hash and JSON values update subsequent search results. Expired document keys are excluded by compound tag-and-numeric queries that require current document field values; exclusion by match-all or a single indexed predicate is outside this guarantee. Removing an index leaves the underlying documents available.

- Vector fields contain double-precision components of a declared dimension and support Euclidean, cosine or inner-product distance. Clients can request vector-only nearest neighbours with any of these metrics. Euclidean and cosine distance-threshold queries can be combined with tag or numeric predicates. Euclidean distance has its ordinary geometric meaning; cosine distance is one minus the cosine of the angle between nonzero stored and query vectors; inner-product distance is the negative of their dot product.

- For an index of at most ten vectors, a vector-only nearest-neighbour request returns the requested number of nearest documents, or all documents if fewer exist, in increasing selected distance; tied neighbours may be returned in either order. On such indexes, Euclidean and cosine threshold requests with a nonnegative integer threshold include all eligible documents strictly nearer than that threshold. Fractional thresholds are accepted within the supported metric range, but complete inclusion is not guaranteed. A caller-selected nonnegative relative boundary tolerance, defaulting to one percent, permits inclusion up to that fraction beyond the threshold; no result exceeds that extended bound. For larger indexes, nearest-neighbour and threshold selection may omit matches, but neighbours remain ordered by distance, threshold matches obey the extended bound and any requested result limit is respected.

- Invalid query syntax, unknown referenced fields, incompatible field comparisons, missing vector schema attributes, unsupported component types, and query vectors whose dimensions differ from their indexed field are refused as invalid searches. Euclidean range thresholds must be nonnegative; cosine range thresholds must be from zero through two; thresholds outside those ranges are refused.

### FP-14: Transactions and optimistic concurrency

- Clients can begin a transaction, queue operations, then execute them in request order as one unit with respect to other clients.

- Discarding a transaction executes none of its queued operations and restores ordinary request handling. Beginning a transaction inside an active transaction, or requesting execution or discard without an active transaction, is refused as invalid transaction state.

- An unknown operation, wrong argument count, or operation prohibited in transactions causes the queued transaction to be aborted at execution without applying its queued writes. An execution-time failure of one queued operation is returned for that operation while other executable operations retain their results; transactions do not promise rollback of successful operations after such an error.

- Clients can watch named keys before beginning a transaction. If any watched key is modified before execution, the transaction is not executed and reports a watch conflict. Removing watches permits subsequent execution without that condition; completion or discard clears watches.

- Inside a transaction, a blocking collection read that has no immediately available data returns absence instead of waiting.

- Watching keys, changing watch registration, changing subscriptions, starting command monitoring, shutting down the server, waiting for replica acknowledgments, creating or removing search indexes, and administering cluster replica-read mode are refused within queued transactions.

### FP-15: Lua scripts and persistent functions

- Clients can execute Lua 5.1 source with supplied declared keys and argument values, call permitted database operations on those keys, and receive the script’s returned scalar or collection result. With strict declared-key checking disabled, as it is by default, script execution excludes interleaved database operations from other clients.

- Clients can load scripts for later invocation by content identity, inspect whether identities are present, and remove loaded scripts. Script content identities use SHA-1 as specified in FIPS 180-4 over the supplied source bytes. Invoking an unknown identity is refused as a missing script. Loading invalid source is refused as a script compilation failure.

- Clients can load named Lua libraries containing registered functions, list libraries and functions, invoke functions with supplied keys and arguments, delete libraries, and clear all libraries. Libraries and registered functions survive server restart. Replacing an existing library requires an explicit replacement request; otherwise the duplicate is refused as a conflict.

- Read-only script and function invocation refuses database writes, and a function declared to prohibit writes also refuses writes during ordinary invocation. Malformed library declarations, unknown functions, negative declared-key counts, and database operations prohibited in scripts are refused as invalid execution requests.

- With strict declared-key checking enabled, a script or function that writes an undeclared key is refused as an undeclared-key access. Script runtime failures are returned as execution failures; writes completed before a runtime failure are not rolled back.

- Scripts cannot invoke another script or function, establish subscriptions, start monitoring, reconfigure replication, request backup creation or removal, request storage compaction, shut down the server, create or remove search indexes, administer cluster topology, or wait for replica acknowledgments. Such requests fail as prohibited script operations. An otherwise blocking collection read with no available element returns absence during script execution.

### FP-16: Publish/subscribe and keyspace notifications

- Clients can subscribe and unsubscribe to literal channels or glob channel patterns. A publication delivers its payload and channel identity to every currently matching subscription, and reports the number of deliveries. A publication without listeners reports none; publications are not retained for later subscribers.

- Repeating a literal subscription on the same connection does not duplicate that subscription. Literal and pattern subscriptions remain distinct, so a publication matching both can produce separate deliveries.

- Clients can inspect active channels, pattern subscription count and literal subscriber counts. Clients can subscribe and unsubscribe to shard channels and inspect shard subscriber counts and active shard channels separately from ordinary subscriptions.

- When keyspace or key-event notifications are enabled for string assignments and key deletion, an actual assignment or deletion publishes the corresponding key and event identity. An assignment skipped by a presence condition and a deletion of a missing key publish no mutation event. Disabled notification categories publish no event.

- Notifications for transaction writes become observable after the transaction completes.

### FP-17: Replication and promotion

- An administrator can configure an instance to follow another database instance. Once synchronization completes, preexisting source data and subsequent writes, deletions and expiration deadlines become readable on the replica. Replication is asynchronous; success of a source write does not by itself promise the replica has already received it.

- A replica that loses and regains its source connection resumes synchronization and converges to source contents. Recovery also succeeds when retained change history no longer covers its position, and subsequent source changes continue to become readable. Recovery also covers an outage spanning source writes, synchronous data flushing and a clean source restart before reconnection.

- An administrator can detach a replica and promote it to an independent writable primary without discarding its synchronized data. Role and replication-state inspection distinguish a primary, a connected replica, and a replica with an unavailable upstream. These operations support externally directed failover.

- Replication restricts otherwise available data mutations: replicas refuse direct writes by default as read-only. Administrators can explicitly permit replica-local writes, which are not guaranteed to survive resynchronization. Incorrect upstream authentication or mismatched database identity prevents synchronization and leaves the lack of an established replication link observable.

- A client can wait for a requested number of replicas to acknowledge the server’s latest write position when the wait begins, subject to a supplied timeout. The result counts replicas that actually acknowledged that position; insufficient acknowledgments at timeout return the smaller count.

- Namespace-definition replication is disabled by default. Enabling it makes the source’s namespace definitions authoritative on the replica without replacing the replica’s upstream authentication secret. While enabled, local replica namespace mutations are refused. Disabling namespace replication while namespace definitions remain stored in the database is refused as an unsupported reversal.

- An acknowledgment wait with timeout zero has no deadline. The requested replica count must be a positive integer; zero is refused as an invalid request.

### FP-18: Cluster topology, routing and slot migration

- In cluster mode, an administrator can assign node identity and a versioned topology describing primary nodes, replicas and ownership of the Redis cluster hash slots. Clients can inspect node roles, slot ownership and cluster readiness. Membership inspection before topology assignment is refused as unavailable. Topology changes are externally supplied rather than discovered by automatic peer membership.

- Keys map to slots according to the Redis Cluster Specification as published for Redis 3.0, using each key’s bytes as input. Ordinary requests to a node that does not own the key’s slot redirect clients to the owning primary; requests for an unassigned slot are refused as unavailable.

- In cluster mode, each multi-key data operation requires a single slot and is refused when keys span slots. A transaction may contain separate single-key operations in different slots owned by the same node; an operation targeting another node prevents that transaction from executing.

- A replica redirects ordinary reads and writes to its primary by default. After a client enables replica reading, read-only operations on that replica’s assigned slots can return replicated data; writes still redirect. Returning to ordinary mode restores read redirection.

- Administrators can transfer selected slots between local database nodes. Completed migration preserves the transferred values and unexpired deadlines at the destination, changes routing to the new owner, and leaves unrelated slots accessible. Failed or cancelled imports do not expose partially imported slot data as a completed ownership transfer. Administrators can initiate or fail a slot import; during an active import its initiating connection can read and write the importing slot at the destination before ownership changes, and import failure removes those imported values. Administrators can cap migration data throughput, including a cap of one MiB per second, so that a multi-megabyte transfer can remain in progress while concurrent data and topology commands are served.

- Topology persistence, enabled by default, restores the configured node and slot assignments after restart. Node identities must contain exactly 40 bytes; hexadecimal characters are not required. Invalid node identities, conflicting slot assignments and outdated non-forced topology versions are refused. Cluster-only operations on a standalone instance are refused as cluster mode required.

- Cluster reset is refused while the instance still contains data or has an active import or migration. A successful reset clears membership and replication association so that the node can be assigned a new topology.

- Keyless service inspection remains available without owning data slots. Topology assignment can explicitly force replacement of a non-increasing version.

### FP-19: Backups, data portability and Redis export

- An administrator can request a background database backup, distinguish its active and completed states, and inspect whether the last backup succeeded and, after completion, when that backup started. Successful completion leaves a persistent backup from which an operator can restore saved contents and unexpired deadlines, even after the live database has changed. Administrators can remove saved backups without deleting the live database.

- Clients can serialize and restore individual strings, hashes, lists, sets and sorted sets with their logical contents. Bitmap values serialize as binary strings, preserving their bits; sorted integers serialize as sets of their decimal member values. Missing-source serialization reports absence; malformed or corrupted input is refused as invalid serialized data and does not create an initially absent destination.

- Restoration can retain a supplied relative lifetime in milliseconds, use an absolute expiration timestamp, or create a persistent key with a zero lifetime. An existing destination is refused as a conflict unless replacement was requested, taking precedence over an already-past supplied deadline. After that collision check, a positive restored deadline already in the past leaves no live key. A negative lifetime is refused as invalid time.

- An administrator can import Redis RDB format versions one through ten whose records are all persistent strings, hashes, lists, sets or sorted sets into unused destination keys, retaining their logical data. The input database defaults to numbered database zero; selecting an input database number from zero through 4,294,967,295 imports only that database. Invalid database numbers are refused as invalid selections. A requested preserve-existing policy skips destination keys already present without modifying them. Unreadable, malformed or unsupported input is refused as an import failure.

- The export utility can export strings, hashes, lists, sets, sorted sets and sorted integers to an initially empty, reachable local Redis server, preserving binary contents. Bitmap export supports values containing at least one set bit and preserves their set-bit positions. Exported key deadlines are rounded down to whole seconds, losing less than one second of remaining lifetime. Sorted integers are exported as numerically scored sorted-set members. A configured namespace exports only its selected data.

- After initial export, the export utility can forward subsequent string, hash, list, set, sorted-set and bitmap changes and continue from recorded progress after interruption. Sorted integers are supported by initial export only. For hashes with field expiration, full and incremental export omit expired fields and retain live absolute field deadlines; the target Redis must support hash field expiration.

### FP-20: Operational control and diagnostics

- Clients can inspect server identity, current client population, command activity, keyspace statistics and storage usage. Command activity counters increase for the operations they record, and current connection counts distinguish connected clients from disconnected clients.

- Clients can assign a connection name, inspect active connection identities and names, and request disconnection of selected clients. Affected connections stop processing further requests while unselected connections remain usable. An administrator can pause writes or all client operations for a requested duration and resume them explicitly; read operations remain available during a writes-only pause.

- Clients can inspect the executed-command stream and recorded slow operations. Slow-operation records identify their operation and execution duration, and are eligible when execution duration reaches the configured threshold in microseconds. The default threshold is 200,000 microseconds; zero includes every recorded operation and a negative threshold disables recording. The configured maximum record count, defaulting to 128, bounds retained records, keeping the newest when full. Clearing those records removes the retained history. Slow-operation inspection returns the retained records from newest to oldest.

- With command-latency histograms configured, clients can inspect execution counts and cumulative latency distributions for commands that have run. Commands with no recorded executions are distinguishable from commands with recorded activity.

- Configured hard client-output limits disconnect a client when pending output reaches the limit. For a response ready to send, pending output includes its entire encoded remainder until those bytes have been handed to the socket, even when the response is transmitted in pieces. A configured soft output limit disconnects a client only after output stays above it for the specified continuous duration. Zero disables the corresponding limit; ordinary and publish/subscribe clients can have independent limits.

- An administrator can request storage maintenance and data flushing without changing logical live values. Disk-usage inspection distinguishes a missing key from an existing supported key and reports nonnegative usage. A shutdown request terminates the server so later connection attempts cannot use that stopped instance.

- Latency observations use operator-supplied increasing bucket boundaries in microseconds. Each recorded duration contributes to the cumulative counts of all boundaries at or above it, with a final count covering every recorded duration. Histogram recording is disabled by default.

- An administrator can reset a client session, discarding its queued transaction, removing its key watches, ending its literal and pattern subscriptions and command monitoring, and returning it to ordinary request handling without applying discarded writes.

- Clients can enumerate supported operations and inspect their accepted argument counts and key argument locations. Inspection distinguishes a known operation from an unknown operation name.
