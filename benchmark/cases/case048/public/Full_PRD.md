# Velmora Full PRD

Velmora is an embedded, persistent ordered key-value store.

### FP-01: Database lifecycle and durability

- A caller can create a database in a directory, close it, and reopen it. Opening an existing database with the create-only option, or a missing database with the existing-only option, is refused.
- A database opened read-only permits reads and refuses mutations, explicit flushes, compactions, and format upgrades. Opening a missing database read-only is refused.
- Writes synchronize by default. A successful synchronized write survives process interruption and reopening, provided the underlying storage honors synchronization. A successful explicit flush makes all preceding writes durable under the same condition; an unsynchronized write has no such guarantee before synchronization or a flush.
- A caller may supply a total key ordering satisfying the prefix and suffix compatibility conditions; otherwise keys are ordered lexicographically by their bytes. Keys that compare equal address the same point entry. Reopening with a different named ordering or a different named merge operation is refused.
- A caller can upgrade the database format to a supported newer major version and reopen the upgraded database with its data intact. Supported major versions are the integers 13 through 30 inclusive; a new database defaults to version 13. Reopening without a requested version preserves the stored version, while a higher requested version upgrades it. Reopening with a lower supported requested version keeps the stored version. A runtime request to reduce the format version or upgrade to an unknown version is refused. For a writable database, requesting the current version succeeds without changing it. A database stored in an unsupported major version cannot be opened.

- While a database directory is open, another independent opening of the same directory is refused as already in use. Closing releases that exclusion. Point reads and mutations through a closed database are refused as closed.

- A caller may divide keys into a prefix and a suffix. For supported caller-defined orderings, prefixes compare lexicographically by their bytes, equal prefixes are ordered by the caller's point-suffix ordering, and an empty suffix precedes every nonempty suffix. Without a supplied division the full key is its prefix; without a supplied point-suffix ordering suffixes compare lexicographically by their bytes.

### FP-02: Point operations and merges

- A caller can associate a byte-string key with a byte-string value, replacing its previous value, and retrieve the current value. Empty keys and empty values are supported. Reading an absent key returns a not-found result, distinct from finding an empty value.
- Deleting a key removes its current value; deleting an absent key succeeds. A single deletion removes a key when it has been set once since its last deletion and has not been merged or overwritten in that interval.
- A caller can merge a value into a key using the configured associative merge operation; reads combine the latest preceding ordinary value, if any, with later merged values in write order. A point deletion or covering point-range deletion discards earlier values for this purpose. By default, the operation concatenates values in write order.
- A point-range deletion with its start less than its end removes point keys from its inclusive start up to its exclusive end, without removing range keys. Subsequent writes to keys in that interval remain visible.

### FP-03: Ordered iteration

- A caller can iterate over visible point keys and values in key order in either direction, position at the first or last key, seek to the first key greater than or equal to a target or the last key strictly less than a target, and move to adjacent keys. A new iterator is unpositioned. A position beyond the available keys is invalid, and exhaustion is distinguishable from an iteration failure.
- Optional iteration bounds restrict returned keys to an inclusive lower bound and an exclusive upper bound. A caller can replace the bounds or iteration options and reposition the iterator; either replacement invalidates its current position.
- For a seek target within the iteration bounds, prefix iteration returns only keys with the same caller-defined prefix as that target and no smaller than it. Reverse movement in prefix iteration is refused. Ordinary seeking or positioning at the first or last key leaves prefix mode.
- An iterator presents a stable view of the database at its creation, so later writes, ingestion, and interval excision are not reflected in that view.

- A caller can create another independently positionable iterator over an existing database iterator's view, inheriting its iteration options unless replacements are supplied.
- A caller can supply a deterministic rule that excludes point keys from iteration. Excluded points are not delivered by seeking or traversal, and their stored values remain unchanged.
- A caller can restrict database iteration to durable data. With only ordinary writes since the last completed explicit flush, this view must represent one consistent state in the database's history, no older than the flushed state and must exclude subsequent unsynchronized changes not covered by a later synchronization or flush. This restriction is refused for batch and snapshot iteration.

### FP-04: Range keys

- A caller can set a byte-string value for a range from an inclusive start to an exclusive end with an optional byte-string suffix. For range-key mutations, the caller supplies endpoints without key suffixes, with the start less than the end. A later set with the same suffix replaces the earlier value only on the overlap; different suffixes coexist.
- A caller can unset a suffix over an interval, removing only the matching range-key mappings within that interval, or delete all range-key mappings within an interval regardless of suffix. Neither operation removes point keys.
- Iteration can select point keys, range keys, or both; the default is point keys only. Range-key results expose their bounds and the suffixes and values covering the current position; combined iteration distinguishes a point, a range, or both at a position.
- When range keys are selected, traversal visits the beginning of each visible range-key interval as well as any selected point keys. The reported inclusive start and exclusive end enclose the current position, and all reported suffix and value pairs cover that entire interval. Overlapping mappings are presented over intervals with the same visible suffix and value pairs. Iteration bounds truncate the reported intervals.
- A forward seek to a target within the iteration bounds and a covered interval positions at that target, exposing the covering range keys even if no point exists there. Prefix seeking truncates reported range-key intervals to the seek target's prefix, inclusive, and the next representable prefix, exclusive, as supplied by the caller's key ordering.
- In combined iteration a caller can enable masking with a suffix threshold and a caller-defined division of point keys into prefix and suffix. The masking guarantee applies where all covering range-key mappings have nonempty suffixes. A point without a suffix remains visible. A point with a nonempty suffix is hidden when a covering range-key suffix is at least as large as the threshold and smaller than the point suffix, according to the configured range-suffix ordering. This ordering defaults to lexicographic byte order and places the empty suffix before every nonempty suffix. It must agree with the point-suffix ordering whenever that ordering distinguishes two suffixes; it may distinguish suffixes that the point-suffix ordering treats as equal. Masking changes only iterator visibility. Masking with point-only or range-only iteration is refused.

### FP-05: Atomic and indexed batches

- A caller can collect point writes, point deletions, single deletions, merges, point-range deletions, and range-key mutations in a batch and apply them atomically: readers observe the state before or after the batch, not a partial application. Overlapping operations take effect in batch order.
- An indexed batch supports point reads and iteration over its pending operations together with the underlying database, with pending operations taking precedence. Reading a non-indexed batch is refused as not indexed.
- An iterator created from an indexed batch observes its pending operations at iterator creation; later batch mutations do not change that iterator's view until the caller refreshes it. Refresh includes all current pending batch operations and preserves the iterator's database view.

- A caller can iterate only an indexed batch's pending mutations, excluding the underlying database.
- Discarding an uncommitted batch leaves the database unchanged. A caller can clear a batch for reuse; its old pending operations do not appear in subsequent reads or commits.
- A batch's size limit is 4,294,967,294 bytes, measured by its externally reported byte size including the supplied key and value bytes and any representation overhead. An addition that would exceed this size is refused as too large without changing the batch's reported byte size. Additions whose resulting reported size would lie within the final eight bytes at or below the limit may also be refused as too large. A single ordinary write to an otherwise empty batch supports key and value payloads totaling up to 99% of this limit.

### FP-06: SSTable creation and reading

- A caller can create an SSTable containing point writes, point deletions, and merge operands, supplying point mutations in strictly increasing key order. After finishing the table, a caller can read the stored point keys, mutation types, and associated values using ordered seeking and forward or reverse iteration with the same key ordering. A point key smaller than the preceding point key, or a repeated ordinary write to the same point key, is refused as out of order.
- A caller can validate an SSTable's block checksums; a checksum mismatch is reported as corruption.

- A caller can also include point-range deletions in an SSTable, supplying non-overlapping intervals in increasing start order. Range-key sets, suffix unsets, and range-key deletions may be included in nondecreasing start order with overlaps, provided that no suffix is set or unset more than once over the same position and range-key deletions do not overlap each other. Point mutations, point-range deletions, and range-key mutations form three independently ordered input sequences. Each interval has an inclusive start less than its exclusive end; range-key endpoints have no key suffixes.
- Finishing and reading the table preserves its interval mutations, including their types, covered intervals, and applicable suffixes and values. An interval whose start is not less than its end is refused. Point-range deletions supplied in decreasing start order or overlapping with different endpoints, and range-key mutations supplied in decreasing start order, are refused.

- Standalone table creation and reading support the product's table-format generations 1 through 8 inclusive. A new table defaults to generation 1. A table containing range-key mutations in a generation older than 2 is refused.

### FP-07: SSTable ingestion and excision

- A caller can ingest finished standalone SSTables created for the database's key ordering and a compatible table-format generation on the database's filesystem as one atomic update. The input paths may be supplied in any order. The tables must not refer to external value files. The caller synchronizes each input file after writing and before closing it. Their mutations take effect as one update newer than existing data. When their parent directories permit deletion, successful ingestion removes the supplied input paths of nonempty tables. The mutations of a successful ingestion remain after the database is closed and reopened.
- Ingesting local SSTables whose covered key intervals overlap in the same operation is refused, even when their actual point keys are distinct. Coverage extends from the smallest point key or interval start to the largest point key or interval end in each table; a point at a table endpoint is included, while an interval end is excluded.
- A caller can excise an interval with its start less than its end, inclusive at the start and exclusive at the end, from the existing database, or combine that excision with ingestion. Existing point data and range-key mappings inside the interval are removed while data outside it is preserved. In the combined operation, the ingested mutations are applied to the state after excision. The effects of a successful excision or combined operation remain after the database is closed and reopened.
- Excision requires database format major version 16 or newer and interval endpoints without key suffixes; an older format or a suffixed endpoint is refused.

- Within a standalone table contributing to a merged view, point mutations take precedence over covering point-range deletions, while range-key sets take precedence over covering range-key deletions.

- For database major versions 13 through 14 the maximum accepted table generation is 3; for versions 15 through 18 it is 4; for versions 19 through 20 it is 5; for versions 21 through 22 it is 6; and for versions 23 through 30 it is 7. Ingesting a table above the applicable maximum is refused. The table's named ordering and merge operation must be known to the database; an unknown identity is refused.

### FP-08: Snapshots

- A caller can obtain a read-only point-in-time view and use it for point reads and iteration over point data and range-key mappings. Ordinary writes after the view is created do not change its results.
- After an interval excision following ordinary snapshot creation and a subsequent database flush have both completed, iterators newly created from that snapshot exclude the excised data. A caller can instead request a point-in-time view protected over caller-supplied sorted, non-overlapping intervals, each with its start less than its end, inclusive at its start and exclusive at its end. This view retains its data within those intervals across later excisions. Protection intervals supplied out of order or overlapping are refused.

### FP-09: Checkpoints

- A caller can create a checkpoint in a new destination directory and open it as a database. It contains all writes committed before checkpoint creation when those writes were synchronized, or when the caller requests synchronization as part of checkpoint creation. A destination that already exists is refused. Subsequent writes to the source and to the checkpoint database do not change each other's contents.

### FP-10: Manual compaction

- A caller can request compaction of a key interval while preserving its visible point data and range-key mappings, including views held by open snapshots. A compaction whose start is not less than its end is refused.

- Consider point-only databases with identical keys, mutation order, settings, and no retained iterators, snapshots, or checkpoints. After nonempty point values have been flushed, every point deleted, the deletions flushed, the full key interval compacted, and each database reopened, increasing the input value bytes tenfold must leave the total filesystem-allocated bytes within the database directory at no more than twice the smaller workload's total. No other writes occur during these sequences.

### FP-11: External SSTable iteration

- A caller can iterate a collection of external SSTables as a merged ordered view without importing them into a database. The caller supplies groups in newest-to-oldest order; all point and range mutations in an earlier group are newer than mutations in later groups, using the same deletion, merging, range-key, and masking rules as database iteration. Within each group, files are ordered by key and their coverage of point mutations and point-range deletions does not overlap. Range-key intervals may overlap within a group; for conflicting range mutations, an earlier file takes precedence over a later file. The inputs are finished standalone tables containing no external value references.
- External SSTable iteration supports bounds, seeking, forward and reverse traversal, prefix iteration, and selection of point keys, range keys, or both. Options requesting block-property filtering or restriction to guaranteed-durable database data are refused.
