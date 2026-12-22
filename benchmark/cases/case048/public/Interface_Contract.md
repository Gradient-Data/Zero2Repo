# Interface Contract

The Go package is imported as `github.com/velmora/velmora`.

## `Open`

`Open(dirname string, opts *Options) (*DB, error)` opens a database. The options pointer may be nil. A successful call returns a database handle and a nil error; a refused call returns a non-nil error.


`Options` accepts these fields:

```go
ErrorIfExists bool
ErrorIfNotExists bool
ReadOnly bool
FormatMajorVersion FormatMajorVersion
Comparer *Comparer
Merger *Merger
DisableAutomaticCompactions bool
```

`(*Options).EnsureDefaults()` returns no value. `FormatMajorVersion` is an unsigned integer type; `FormatNewest` names the newest supported database major version.

`DefaultComparer` is a `*Comparer` that can be copied. Its assignable fields used by callers are `Name string`, `Split func([]byte) int`, `Compare func([]byte, []byte) int`, `Equal func([]byte, []byte) bool`, `AbbreviatedKey func([]byte) uint64`, `ComparePointSuffixes func([]byte, []byte) int`, `CompareRangeSuffixes func([]byte, []byte) int`, and `ImmediateSuccessor func(dst, prefix []byte) []byte`. `Split` returns the prefix length in bytes; comparison callbacks return a negative, zero or positive integer. `ImmediateSuccessor` appends the next prefix to the supplied destination slice and returns the resulting slice. `Compare` and `Equal` accept nil when omitted.

`DefaultMerger` is a `*Merger` that can be copied. `Merger` has `Name string` and `Merge func(key, value []byte) (ValueMerger, error)`. `ValueMerger` exposes `MergeNewer(value []byte) error`, `MergeOlder(value []byte) error`, and `Finish(includesBase bool) ([]byte, io.Closer, error)`.

`Sync` and `NoSync` are `*WriteOptions` arguments selecting synchronized and unsynchronized writes. A nil write-options pointer is accepted.

## `DB`

`DB` provides these methods:

```go
Get(key []byte) ([]byte, io.Closer, error)
Set(key, value []byte, opts *WriteOptions) error
Delete(key []byte, opts *WriteOptions) error
SingleDelete(key []byte, opts *WriteOptions) error
Merge(key, value []byte, opts *WriteOptions) error
DeleteRange(start, end []byte, opts *WriteOptions) error
RangeKeySet(start, end, suffix, value []byte, opts *WriteOptions) error
RangeKeyUnset(start, end, suffix []byte, opts *WriteOptions) error
RangeKeyDelete(start, end []byte, opts *WriteOptions) error
NewIter(o *IterOptions) (*Iterator, error)
NewBatch() *Batch
NewIndexedBatch() *Batch
NewSnapshot() *Snapshot
NewEventuallyFileOnlySnapshot(keyRanges []KeyRange) *EventuallyFileOnlySnapshot
Flush() error
Compact(ctx context.Context, start, end []byte, parallelize bool) error
Ingest(ctx context.Context, paths []string) error
Excise(ctx context.Context, span KeyRange) error
IngestAndExcise(ctx context.Context, paths []string, shared []SharedSSTMeta, external []ExternalFile, exciseSpan KeyRange) (IngestOperationStats, error)
Checkpoint(destDir string, opts ...CheckpointOption) error
FormatMajorVersion() FormatMajorVersion
RatchetFormatMajorVersion(fmv FormatMajorVersion) error
Close() error
```

Successful operations return nil errors. `Get` returns the value and a closer; the caller closes the closer after consuming the value. For a missing key, `Get` returns `ErrNotFound` itself as its error. A rejected operation returns a non-nil error. Point reads and mutations refused because the database is closed panic.


`KeyRange` has `Start []byte` and `End []byte` fields for interval endpoints. `WithFlushedWAL() CheckpointOption` supplies the checkpoint-synchronization option to `Checkpoint`.

`Reader` is the interface containing `Get(key []byte) ([]byte, io.Closer, error)` and `NewIter(o *IterOptions) (*Iterator, error)`. `Snapshot` and `EventuallyFileOnlySnapshot` implement it and also expose `Close() error`. Snapshot reads use the same value, closer, iterator and error forms as database reads. A refused `NewEventuallyFileOnlySnapshot` call panics.

```go
NewExternalIter(o *Options, iterOpts *IterOptions, files [][]objstorage.ReadableFile) (*Iterator, error)
```

Each inner slice supplies a group of open table files. The iteration-options pointer may be nil. Successful construction returns an iterator and nil error; refusal returns a non-nil error.

## `Iterator`

`Iterator` provides:

```go
First() bool
Last() bool
Next() bool
Prev() bool
SeekGE(key []byte) bool
SeekLT(key []byte) bool
SeekPrefixGE(key []byte) bool
Valid() bool
Key() []byte
Value() []byte
HasPointAndRange() (bool, bool)
RangeBounds() (start, end []byte)
RangeKeys() []RangeKeyData
SetBounds(lower, upper []byte)
SetOptions(o *IterOptions)
Clone(opts CloneOptions) (*Iterator, error)
Error() error
Close() error
```

Positioning and movement return whether the position is valid. `Key` exposes the current iterator position and `Value` exposes its point value; `HasPointAndRange` reports point and range presence, respectively. `RangeBounds` returns the current range endpoints. Each element of `RangeKeys` has `Suffix` and `Value` byte slices. `Error` and `Close` return nil on success.


`DB.NewIter` and `Reader.NewIter` accept a nil iteration-options pointer.

`IterOptions` accepts these fields:

```go
LowerBound []byte
UpperBound []byte
SkipPoint func(userKey []byte) bool
KeyTypes IterKeyType
RangeKeyMasking RangeKeyMasking
OnlyReadGuaranteedDurable bool
PointKeyFilters []BlockPropertyFilter
RangeKeyFilters []BlockPropertyFilter
```

`KeyTypes` accepts `IterKeyTypePointsOnly`, `IterKeyTypeRangesOnly`, and `IterKeyTypePointsAndRanges`. `RangeKeyMasking` has `Suffix []byte`, the masking threshold; nil omits masking and a non-nil empty slice supplies an empty threshold. `SkipPoint` returns whether to exclude a point. `BlockPropertyFilter` is the element interface type for the filter slices, with methods `Name() string`, `Intersects(prop []byte) (bool, error)`, and `SyntheticSuffixIntersects(prop, suffix []byte) (bool, error)`. The name identifies the property, and each boolean reports whether that property intersects the caller's selection, with the latter method accepting a replacement suffix.

`SetBounds` supplies replacement bounds. `SetOptions` supplies replacement iteration options and is the refresh entry for indexed-batch iteration.

`CloneOptions` has `IterOptions *IterOptions`; nil omits replacement options. On normal exhaustion, positioning returns false and `Error()` returns nil. An iteration failure returns false from positioning or movement and reports a non-nil `Error()`. For `Reader.NewIter`, refusal of the durable-data option may return a construction error, report an iterator error after positioning, or panic. A refused masking configuration returns a construction error or panics. After an iteration failure, `Close()` may return nil or a non-nil error.

## `Batch`

`Batch` provides:

```go
Get(key []byte) ([]byte, io.Closer, error)
Set(key, value []byte, opts *WriteOptions) error
Delete(key []byte, opts *WriteOptions) error
SingleDelete(key []byte, opts *WriteOptions) error
Merge(key, value []byte, opts *WriteOptions) error
DeleteRange(start, end []byte, opts *WriteOptions) error
RangeKeySet(start, end, suffix, value []byte, opts *WriteOptions) error
RangeKeyUnset(start, end, suffix []byte, opts *WriteOptions) error
RangeKeyDelete(start, end []byte, opts *WriteOptions) error
NewIter(o *IterOptions) (*Iterator, error)
NewBatchOnlyIter(ctx context.Context, o *IterOptions) (*Iterator, error)
SetDeferred(keyLen, valueLen int) *DeferredBatchOp
Len() int
Commit(o *WriteOptions) error
Reset()
Close() error
```

`Get` returns value bytes, a closer and an error. The closer is closed after the value is consumed. Missing keys are identified by `errors.Is(err, ErrNotFound)`; a read rejected because the batch is not indexed is identified by `errors.Is(err, ErrNotIndexed)`. The same error identifies rejected iterator creation. `SetDeferred` returns an operation with writable `Key` and `Value` byte slices of the requested lengths and `Finish() error`; an oversized reservation panics with an error matching `ErrBatchTooLarge` through `errors.Is`. `Len` returns the batch size in bytes. Methods returning an error return nil on success.

## `Storage`

The storage adapters are imported from `github.com/velmora/velmora/vfs`, `github.com/velmora/velmora/vfs/atomicfs`, `github.com/velmora/velmora/objstorage`, and `github.com/velmora/velmora/objstorage/objstorageprovider`.

`vfs.Default` supplies the filesystem. `Create(path string, category vfs.DiskWriteCategory) (vfs.File, error)` accepts `vfs.WriteCategoryUnspecified`; `Open(path string, opts ...vfs.OpenOption) (vfs.File, error)` opens a file. Files expose `Sync() error` and `Close() error`.

`objstorageprovider.NewFileWritable(file vfs.File) objstorage.Writable` supplies the writable argument for table creation and takes ownership of the file; table completion closes that file. `objstorage.NewSimpleReadable(file objstorage.ReadableFile) (objstorage.Readable, error)` supplies the readable argument for table reading. `vfs.File` implements `objstorage.ReadableFile`.

The database directory has a major-version marker named `format-version`, accessible through:

```go
atomicfs.LocateMarker(fs vfs.FS, dir, markerName string) (*atomicfs.Marker, string, error)
```

The string result is the stored marker value; the version marker's value is a decimal unsigned integer string. The marker handle exposes `Move(newValue string) error` and `Close() error`. `Move` accepts the replacement marker value. Marker access and replacement occur while the database is closed. Successful filesystem and marker operations return nil errors; failures return non-nil errors.

Ingestion takes ordinary filesystem paths. Path existence is observable with standard filesystem operations; an absent path has the standard not-exist failure form.

## `SSTable`

Standalone table entries are imported from `github.com/velmora/velmora/sstable`.

```go
sstable.NewWriter(writable objstorage.Writable, o sstable.WriterOptions) *sstable.Writer
sstable.NewReader(ctx context.Context, readable objstorage.Readable, o sstable.ReaderOptions) (*sstable.Reader, error)
```

`WriterOptions` has `TableFormat sstable.TableFormat`, `Compression sstable.Compression`, `Comparer *Comparer`, and `MergerName string`. `ReaderOptions` has `Comparer *Comparer`. Zero-valued writer and reader options are accepted. Format identifiers are `TableFormatVelmorav1`, `TableFormatVelmorav2`, `TableFormatVelmorav3`, `TableFormatVelmorav4`, `TableFormatVelmorav5`, `TableFormatVelmorav6`, `TableFormatVelmorav7`, and `TableFormatVelmorav8`. `Compression` accepts the named selector `NoCompression`.

`Writer` exposes:

```go
Set(key, value []byte) error
Delete(key []byte) error
Merge(key, value []byte) error
DeleteRange(start, end []byte) error
RangeKeySet(start, end, suffix, value []byte) error
RangeKeyUnset(start, end, suffix []byte) error
RangeKeyDelete(start, end []byte) error
Close() error
```

`NewReader` returns a reader and nil error on success, or a non-nil error on refusal. Successful writes and completion return nil errors. A rejected table operation returns a non-nil error from a mutation method or `Close()`.

`Reader.TableFormat() (TableFormat, error)` returns the table-format identifier. `Reader.Close() error` closes the reader. `Reader.ValidateBlockChecksums() error` returns nil on success; `velmora.IsCorruptionError(err error) bool` identifies corruption errors. `Reader.Layout()` returns a layout pointer and an error. Its `Data` slice locates checksum-protected file regions containing stored point data; a table with point entries exposes at least one nonempty region. Descriptors have `Offset uint64` and `Length uint64`, measured in file bytes.

`Reader.NewIter(transforms, lower, upper, blobContext)` accepts `sstable.NoTransforms`, lower and upper `[]byte` bounds (including nil), and `sstable.AssertNoBlobHandles`, returning a table point iterator and an error. Its `First()`, `Last()`, `Next()`, and `Prev()` return an entry pointer or nil. Seeking is called as `SeekGE(key []byte, 0)` or `SeekLT(key []byte, 0)` and returns the same entry form. An entry has `K.UserKey []byte`, `Kind()` identifying the mutation type, and `Value(buf []byte) ([]byte, bool, error)`; the first result is the associated value and a nil buffer is accepted. `Error()` and `Close()` return errors. Nil entries with nil iterator error indicate exhaustion. Point mutation identifiers are `sstable.InternalKeyKindSet`, `sstable.InternalKeyKindDelete`, and `sstable.InternalKeyKindMerge`.

`Reader.NewRawRangeDelIter(ctx, sstable.NoFragmentTransforms, sstable.NoReadEnv)` and `Reader.NewRawRangeKeyIter(ctx, sstable.NoFragmentTransforms, sstable.NoReadEnv)` each return an interval iterator and an error. The iterator may be nil when no intervals of that kind are stored. `First()` and `Next()` return a span pointer and an error; a nil span with nil error indicates exhaustion. `Close()` has no return value. A span has `Start []byte`, `End []byte`, and `Keys`; each key has `Suffix []byte`, `Value []byte`, and `Kind()` for its mutation type. Interval mutation identifiers used by these entries are `sstable.InternalKeyKindRangeDelete`, `velmora.InternalKeyKindRangeKeySet`, `velmora.InternalKeyKindRangeKeyUnset`, and `velmora.InternalKeyKindRangeKeyDelete`.
