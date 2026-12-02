# Interface Contract

VelnDB is reached from the project root through the shared library `build/release/src/libvelndb.so` and executable `build/release/velndb`. C ABI `idx_t` is `uint64_t`; opaque C handles are pointer-sized. The library exports the VelnDB C ABI.

The initial schema is named `main`; an independently opened in-memory database is named `memory`, and connection-local temporary objects are catalogued under database `temp`, schema `main`.

SQL, C API text arguments, diagnostics, and text exchange files use UTF-8 (`utf-8`). C text arguments are NUL-terminated; binary data uses an explicit byte length.

## `.bail`

Shell command: `.bail on` or `.bail off`. The argument selects the batch error-continuation policy.

## `.velndb_extension`

An extension artifact uses the `.velndb_extension` suffix and contains a native shared-library image followed by a 512-byte footer. The footer's text fields are 32-byte, trailing-NUL-padded byte strings. The following offsets are measured backward from the end of the file:

| Offset | Size in bytes | Field |
|---|---:|---|
| -416 | 32 | C ABI marker `C_STRUCT` |
| -384 | 32 | Extension version text |
| -352 | 32 | Required C API version text, in `v<major>.<minor>.<patch>` form |
| -320 | 32 | Platform identifier text |
| -288 | 32 | Metadata marker `4` followed by NUL padding |
| -256 | 256 | Binary signature |

The native image exposes the extension's C initializer symbol. A `.velndb_extension.gz` artifact is the gzip-wrapped form of this file.

## `.once`

Shell command: `.once path`. The supplied path receives the next SQL command's query output in the selected output mode. In JSON Lines mode, this is UTF-8 with one JSON object per result row and column names as object keys.

## `.quit`

Shell command: `.quit`. A terminal session exits with status 0 after successful commands.

## `.read`

Shell command: `.read path`. The UTF-8 file at the supplied path contains SQL statements and shell dot commands. Query results use the shell's selected output mode.

## `&&`

SQL operator form: `geometry && geometry`.

Result: A nullable BOOLEAN SQL value.

## `abs`

SQL call form: `abs(number)`.

Result: A numeric SQL value.

## `acos`

SQL call form: `acos(number)`.

Result: A floating SQL value.

## `ALTER TABLE`

SQL forms (`[]` denotes an optional part):

```sql
ALTER TABLE table RENAME [COLUMN] old_name TO new_name
ALTER TABLE table RENAME TO new_name
ALTER TABLE table ADD COLUMN name type [DEFAULT expression]
ALTER TABLE table DROP COLUMN name
ALTER TABLE table ALTER [COLUMN] name TYPE type [USING expression]
ALTER TABLE table ALTER name SET DEFAULT expression
ALTER TABLE table ALTER name DROP DEFAULT
```

## `any_value`

SQL call form: `any_value(expression [ORDER BY ordering])`.

Result: A nullable scalar per group.

## `ArrowArray`

Arrow arrays use the Apache Arrow C Data Interface ABI, in this declaration order:

```c
struct ArrowArray {
    int64_t length;
    int64_t null_count;
    int64_t offset;
    int64_t n_buffers;
    int64_t n_children;
    const void **buffers;
    struct ArrowArray **children;
    struct ArrowArray *dictionary;
    void (*release)(struct ArrowArray *);
    void *private_data;
};
```

`length` is the row count; `null_count` is the null count; `offset` is the logical starting offset. `n_buffers` and `buffers` expose Arrow buffers, including validity, variable-length offsets, and values as specified by the schema. `n_children` and `children` expose nested arrays; `dictionary` exposes dictionary values. `release` releases the array; NULL marks an ended array stream. `private_data` is opaque producer data.

## `ArrowArrayStream`

The Apache Arrow C Stream Interface has these fields in order:

```c
struct ArrowArrayStream {
    int (*get_schema)(struct ArrowArrayStream *, struct ArrowSchema *);
    int (*get_next)(struct ArrowArrayStream *, struct ArrowArray *);
    const char *(*get_last_error)(struct ArrowArrayStream *);
    void (*release)(struct ArrowArrayStream *);
    void *private_data;
};
```

The callbacks expose the schema, the next Arrow array, diagnostic text, and stream-resource release. A callback status is 0 for success or a nonzero errno-compatible failure. A next array with NULL `release` marks completion.

## `ArrowSchema`

Arrow schemas use the Apache Arrow C Data Interface ABI, with this declaration order:

```c
struct ArrowSchema {
    const char *format;
    const char *name;
    const char *metadata;
    int64_t flags;
    int64_t n_children;
    struct ArrowSchema **children;
    struct ArrowSchema *dictionary;
    void (*release)(struct ArrowSchema *);
    void *private_data;
};
```

`format` is the Arrow type-format string; `name` is the field name; `metadata` is Arrow metadata; `flags` carries Arrow field flags. `n_children` and `children` describe nested fields; `dictionary` describes a dictionary type. `release` releases the schema, and `private_data` is opaque producer data.

## `asin`

SQL call form: `asin(number)`.

Result: A floating SQL value.

## `atan`

SQL call form: `atan(number)`.

Result: A floating SQL value.

## `ATTACH`

SQL forms (`[]` denotes an optional part):

```sql
ATTACH 'path' AS name [(READ_ONLY)]
```

## `avg`

SQL call form: `avg(expression)`.

Result: A nullable numeric scalar per group.

## `BEGIN`

SQL forms (`[]` denotes an optional part):

```sql
BEGIN [TRANSACTION READ ONLY]
```

## `cbrt`

SQL call form: `cbrt(number)`.

Result: A floating SQL value.

## `ceil`

SQL call form: `ceil(number)`.

Result: A numeric SQL value.

## `CHECKPOINT`

SQL forms (`[]` denotes an optional part):

```sql
CHECKPOINT
```

## `chr`

SQL call form: `chr(integer)`.

Result: A VARCHAR value.

## `CLASSIFIER`

SQL call form: `CLASSIFIER()`.

Result: In MATCH_RECOGNIZE measures, a nullable VARCHAR variable label.

## `coalesce`

SQL call form: `coalesce(expression, ...)`.

Result: One nullable SQL value.

## `COMMIT`

SQL forms (`[]` denotes an optional part):

```sql
COMMIT
```

## `COPY`

```sql
COPY table [TO|FROM] 'path' (options)
COPY (query) TO 'path' (options)
COPY FROM DATABASE source TO destination [(SCHEMA|DATA)]
```

File-copy options are comma-separated names with their value, or a standalone option where shown. `FORMAT CSV`, `FORMAT PARQUET`, and `FORMAT JSON` select exchange formats.

| Option | Value form |
|---|---|
| `HEADER` | optional BOOLEAN |
| `DELIMITER` | quoted text |
| `QUOTE` | quoted text |
| `ESCAPE` | quoted text |
| `SKIP` | integer |
| `NULL` | quoted null marker |
| `DATEFORMAT` | quoted temporal format text |
| `TIMESTAMPFORMAT` | quoted temporal format text |
| `COMPRESSION` | codec name, as identifier or quoted text |
| `COMPRESSION_LEVEL` | integer |
| `PARTITION_BY` | parenthesized column names |
| `APPEND` | BOOLEAN |
| `OVERWRITE` | BOOLEAN |
| `ARRAY` | BOOLEAN |

CSV output is UTF-8 records using the selected delimiter, quotation, escaping, null marker, headers, and temporal format strings. Temporal format directives include `%d`, `%m`, `%Y`, `%H`, `%M`, `%S`. Parquet output uses the Apache Parquet file format. JSON output is UTF-8 objects with selected column names as keys; array framing uses a top-level array and newline framing uses one object per line. Compression is a file wrapper for CSV and JSON and a column codec for Parquet.

Compression label forms are `none`, `gzip`, and `zstd` for CSV and JSON; Parquet uses `uncompressed`, `snappy`, `gzip`, `zstd`, `brotli`, and `lz4_raw`.

## `corr`

SQL call form: `corr(left, right)`.

Result: A nullable floating scalar per group.

## `cos`

SQL call form: `cos(number)`.

Result: A floating SQL value.

## `count`

SQL call form: `count(*), count(expression), or count(DISTINCT expression)`.

Result: A BIGINT scalar per group or window row.

## `covar_pop`

SQL call form: `covar_pop(left, right)`.

Result: A nullable floating scalar per group.

## `covar_samp`

SQL call form: `covar_samp(left, right)`.

Result: A nullable floating scalar per group.

## `CREATE EXTENSION REPOSITORY`

SQL forms (`[]` denotes an optional part):

```sql
CREATE EXTENSION REPOSITORY name WITH PREFIX 'path' USING PUBLIC KEY 'base64_key'
```

The public-key argument is the compact base64 body of a PEM public key, without the PEM header, footer, or whitespace.

## `CREATE INDEX`

SQL command: `CREATE INDEX`.

SQL forms (`[]` denotes an optional part):

```sql
CREATE [UNIQUE] INDEX [IF NOT EXISTS] index ON table (column_or_parenthesized_expression, ...)
```

## `CREATE MACRO`

SQL command: `CREATE MACRO`.

SQL forms (`[]` denotes an optional part):

```sql
CREATE [OR REPLACE] [TEMP] MACRO qualified_name(parameters) AS expression
CREATE [OR REPLACE] [TEMP] MACRO qualified_name(parameters) AS TABLE query
```

Parameters use `name` or `name := expression`; calls use positional or named `name := expression` arguments.

## `CREATE SCHEMA`

SQL forms (`[]` denotes an optional part):

```sql
CREATE SCHEMA [IF NOT EXISTS] schema
```

## `CREATE SEQUENCE`

SQL command: `CREATE SEQUENCE`.

SQL forms (`[]` denotes an optional part):

```sql
CREATE [TEMP] SEQUENCE qualified_name [START expression] [INCREMENT expression] [MINVALUE expression] [MAXVALUE expression] [CYCLE]
```

## `CREATE TABLE`

SQL command: `CREATE TABLE`.

SQL forms (`[]` denotes an optional part):

```sql
CREATE [OR REPLACE] [TEMP] TABLE [IF NOT EXISTS] table (column type [DEFAULT expression] [NOT NULL] [UNIQUE [IMMEDIATE|DEFERRED]] [PRIMARY KEY [DEFERRED]] [CHECK(predicate)] [REFERENCES table(columns)], ...)
CREATE [OR REPLACE] [TEMP] TABLE table AS query [WITH NO DATA]
```

Column declarations also accept `GENERATED ALWAYS AS (expression)`. Table constraints use `CHECK(predicate)`, `UNIQUE(columns) [DEFERRED]`, `PRIMARY KEY(columns) [DEFERRED]`, and `FOREIGN KEY(columns) REFERENCES table(columns)`.

## `CREATE TRIGGER`

SQL forms (`[]` denotes an optional part):

```sql
CREATE TRIGGER name BEFORE|AFTER INSERT|UPDATE|DELETE ON table
[REFERENCING OLD TABLE AS name] [NEW TABLE AS name]
[FOR EACH STATEMENT|FOR EACH ROW] modification_statement
```

Statement bodies use INSERT, UPDATE, or DELETE syntax. Row references in a row-trigger body use `NEW.column` and `OLD.column`.

## `CREATE TYPE`

SQL forms (`[]` denotes an optional part):

```sql
CREATE TYPE qualified_name AS type
CREATE TYPE qualified_name AS ENUM ('label', ...)
```

## `CREATE VIEW`

SQL command: `CREATE VIEW`.

SQL forms (`[]` denotes an optional part):

```sql
CREATE [OR REPLACE] [TEMP] VIEW qualified_name [(columns)] [WITH (DEFER_BINDING)] AS query
```

## `cume_dist`

SQL call form: `cume_dist() OVER window`.

Result: A floating SQL value per row.

## `current_database`

SQL call: `current_database()`. Returns VARCHAR database-name text.

## `current_setting`

SQL call form: `current_setting(name)`.

Result: A typed scalar SQL setting value; name is VARCHAR text.

For `default_order`, the VARCHAR direction labels are `ASC` or `ASCENDING` for ascending and `DESC` or `DESCENDING` for descending. For `default_null_order`, constant null-placement policies are returned as `NULLS_FIRST` or `NULLS_LAST`.

## `currval`

SQL call form: `currval(sequence_name)`.

Result: A BIGINT value; sequence_name is VARCHAR text containing a qualified SQL name.

## `date_diff`

SQL call form: `date_diff(unit, start, end)`.

Result: An integer SQL value; unit is VARCHAR text.

## `date_part`

SQL call form: `date_part(unit, temporal)`.

Result: A numeric SQL value; unit is VARCHAR text.

## `date_trunc`

SQL call form: `date_trunc(unit, temporal)`.

Result: A temporal SQL value; unit is VARCHAR text.

## `decode`

SQL call form: `decode(blob)`.

Result: A VARCHAR value.

## `DELETE`

SQL forms (`[]` denotes an optional part):

```sql
DELETE FROM table [USING relation] [WHERE predicate] [RETURNING projection]
```

## `dense_rank`

SQL call form: `dense_rank() OVER window`.

Result: An integer SQL value per row.

## `DESCRIBE`

SQL forms: `DESCRIBE table` and `DESCRIBE query`. The result has one metadata row per output column, in output-column order, with `column_name` (VARCHAR identifier), `column_type` (VARCHAR SQL type declaration), and `null` (VARCHAR `YES` or `NO` nullability indicator).

## `DETACH`

SQL forms (`[]` denotes an optional part):

```sql
DETACH name
```

## `DROP`

SQL forms (`[]` denotes an optional part):

```sql
DROP SCHEMA|TABLE|VIEW|TYPE|SEQUENCE|INDEX|MACRO [IF EXISTS] qualified_name [CASCADE]
DROP MACRO TABLE qualified_name
DROP TRIGGER name ON table
```

## `velndb`

Run `build/release/velndb` from the project root.

| Option | Argument | Form |
|---|---|---|
| `-batch` | none | Batch I/O selection |
| `-init` | path | SQL initialization file |
| `-jsonlines` | none | JSON Lines result mode |
| `-c` | SQL text | SQL supplied as a command argument |
| `-dark-mode` | none | Terminal color-scheme selection |

SQL can also be supplied on stdin or through an interactive terminal. In JSON Lines mode, stdout contains one JSON object per result row, one object per line, with column names as member names and JSON values as field values. Diagnostics are text on stderr. A successful batch exits 0; a batch with a failed SQL statement exits 1.

Environment inputs are `HOME` (home directory), `VELNDB_HISTORY` (history-file path), and `TERM` (terminal identification).

## `velndb_add_scalar_function_to_set`

```c
velndb_state velndb_add_scalar_function_to_set(velndb_scalar_function_set set, velndb_scalar_function function);
```

The arguments are a function-set handle and a scalar-function definition handle.

## `velndb_aggregate_function_add_parameter`

```c
void velndb_aggregate_function_add_parameter(velndb_aggregate_function aggregate_function, velndb_logical_type type);
```

`type` describes the next positional parameter.

## `velndb_aggregate_function_set_error`

```c
void velndb_aggregate_function_set_error(velndb_function_info info, const char *error);
```

`info` is the callback context; `error` is caller-supplied NUL-terminated UTF-8 diagnostic text exposed through the query's error carrier.

## `velndb_aggregate_function_set_functions`

```c
void velndb_aggregate_function_set_functions(velndb_aggregate_function aggregate_function, velndb_aggregate_state_size state_size, velndb_aggregate_init_t state_init, velndb_aggregate_update_t update, velndb_aggregate_combine_t combine, velndb_aggregate_finalize_t finalize);
```

C callbacks: `idx_t state_size(velndb_function_info info)`; `void state_init(velndb_function_info info, velndb_aggregate_state state)`; `void update(velndb_function_info info, velndb_data_chunk input, velndb_aggregate_state *states)`; `void combine(velndb_function_info info, velndb_aggregate_state *source, velndb_aggregate_state *target, idx_t count)`; `void finalize(velndb_function_info info, velndb_aggregate_state *source, velndb_vector result, idx_t count, idx_t offset)`. State contents are caller-defined opaque bytes.

## `velndb_aggregate_function_set_name`

```c
void velndb_aggregate_function_set_name(velndb_aggregate_function aggregate_function, const char *name);
```

`name` is the caller-selected NUL-terminated UTF-8 SQL function name.

## `velndb_aggregate_function_set_return_type`

```c
void velndb_aggregate_function_set_return_type(velndb_aggregate_function aggregate_function, velndb_logical_type type);
```

`type` describes the computation's scalar result.

## `velndb_append_data_chunk`

```c
velndb_state velndb_append_data_chunk(velndb_appender appender, velndb_data_chunk chunk);
```

Supplies a typed data-chunk handle to the appender.

## `velndb_append_default`

```c
velndb_state velndb_append_default(velndb_appender appender);
```

Supplies an explicit default-value request to the appender.

## `velndb_append_int32`

```c
velndb_state velndb_append_int32(velndb_appender appender, int32_t value);
```

Supplies a signed 32-bit C integer to the appender.

## `velndb_append_null`

```c
velndb_state velndb_append_null(velndb_appender appender);
```

Supplies a SQL-null value to the appender.

## `velndb_append_value`

```c
velndb_state velndb_append_value(velndb_appender appender, velndb_value value);
```

Supplies a value handle to the appender.

## `velndb_append_varchar`

```c
velndb_state velndb_append_varchar(velndb_appender appender, const char *val);
```

Supplies NUL-terminated UTF-8 text to the appender.

## `velndb_appender_add_column`

```c
velndb_state velndb_appender_add_column(velndb_appender appender, const char *name);
```

`name` is a UTF-8 destination-column name; calls list columns in the order supplied values use.

## `velndb_appender_close`

```c
velndb_state velndb_appender_close(velndb_appender appender);
```

The argument is an appender handle completing supplied appends. Its error accessor exposes diagnostic text.

## `velndb_appender_create`

```c
velndb_state velndb_appender_create(velndb_connection connection, const char *schema, const char *table, velndb_appender *out_appender);
```

`schema` is a UTF-8 name or NULL; `table` is a UTF-8 name. The output is an owning appender handle.

## `velndb_appender_destroy`

```c
velndb_state velndb_appender_destroy(velndb_appender *appender);
```

Takes the address of the owning appender handle and releases it.

## `velndb_appender_end_row`

```c
velndb_state velndb_appender_end_row(velndb_appender appender);
```

The argument is an appender handle delimiting the supplied row.

## `velndb_appender_error`

```c
const char *velndb_appender_error(velndb_appender appender);
```

Returns borrowed UTF-8 append diagnostic text.

## `velndb_array_type_array_size`

```c
idx_t velndb_array_type_array_size(velndb_logical_type type);
```

Returns the declared fixed array length.

## `velndb_array_type_child_type`

```c
velndb_logical_type velndb_array_type_child_type(velndb_logical_type type);
```

Returns an owning logical-type handle for the element.

## `velndb_array_vector_get_child`

```c
velndb_vector velndb_array_vector_get_child(velndb_vector vector);
```

Returns the borrowed element vector with consecutive groups of the declared array length.

## `velndb_arrow_scan`

```c
velndb_state velndb_arrow_scan(velndb_connection connection, const char *table_name, velndb_arrow_stream arrow);
```

`table_name` is a UTF-8 SQL relation name and `arrow` points to an Arrow C Stream.

## `velndb_bind_add_result_column`

```c
void velndb_bind_add_result_column(velndb_bind_info info, const char *name, velndb_logical_type type);
```

`name` is a UTF-8 output-column name; `type` describes it.

## `velndb_bind_get_parameter`

```c
velndb_value velndb_bind_get_parameter(velndb_bind_info info, idx_t index);
```

`index` is zero-based. Returns an owning value handle containing the supplied table-function argument.

## `velndb_bind_int32`

```c
velndb_state velndb_bind_int32(velndb_prepared_statement prepared_statement, idx_t param_idx, int32_t val);
```

`param_idx` is one-based; `val` is a signed 32-bit C integer.

## `velndb_bind_int64`

```c
velndb_state velndb_bind_int64(velndb_prepared_statement prepared_statement, idx_t param_idx, int64_t val);
```

`param_idx` is one-based; `val` is a signed 64-bit C integer.

## `velndb_bind_null`

```c
velndb_state velndb_bind_null(velndb_prepared_statement prepared_statement, idx_t param_idx);
```

`param_idx` is one-based; this call supplies a SQL-null binding.

## `velndb_bind_parameter_index`

```c
velndb_state velndb_bind_parameter_index(velndb_prepared_statement prepared_statement, idx_t *param_idx_out, const char *name);
```

`name` is a UTF-8 parameter name; `param_idx_out` receives its one-based index.

## `velndb_bind_set_bind_data`

```c
void velndb_bind_set_bind_data(velndb_bind_info info, void *bind_data, velndb_delete_callback_t destroy);
```

`bind_data` is caller-owned opaque data; `destroy` is a destructor callback or NULL.

## `velndb_bind_varchar`

```c
velndb_state velndb_bind_varchar(velndb_prepared_statement prepared_statement, idx_t param_idx, const char *val);
```

`param_idx` is one-based; `val` is NUL-terminated UTF-8 text.

## `velndb_clear_bindings`

```c
velndb_state velndb_clear_bindings(velndb_prepared_statement prepared_statement);
```

The argument is a prepared-statement handle.

## `velndb_close`

```c
void velndb_close(velndb_database *database);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_column_count`

```c
idx_t velndb_column_count(velndb_result *result);
```

Returns the number of result columns.

## `velndb_column_logical_type`

```c
velndb_logical_type velndb_column_logical_type(velndb_result *result, idx_t col);
```

`col` is zero-based. Returns an owning logical-type handle describing that result column.

## `velndb_column_name`

```c
const char *velndb_column_name(velndb_result *result, idx_t col);
```

`col` is zero-based. Returns a borrowed NUL-terminated UTF-8 column name, including an explicitly supplied SQL alias.

## `velndb_columns`

SQL table call: `velndb_columns()`.

A bound view contributes one row per output column.

| Column | Type and meaning |
|---|---|
| schema_name | VARCHAR owning schema |
| table_name | VARCHAR owning table or view |
| column_name | VARCHAR column identifier |
| column_index | INTEGER position in the column description |
| data_type | VARCHAR SQL type declaration |
| is_nullable | BOOLEAN column nullability |

## `velndb_connect`

```c
velndb_state velndb_connect(velndb_database database, velndb_connection *out_connection);
```

The output is an owning connection handle associated with the database.

## `velndb_constraints`

SQL table call: `velndb_constraints()`.

| Column | Type and meaning |
|---|---|
| schema_name | VARCHAR owning schema |
| table_name | VARCHAR owning table |
| constraint_type | VARCHAR kind label: PRIMARY KEY, UNIQUE, or NOT NULL |
| constraint_column_names | LIST of VARCHAR constrained-column names |
| constraint_check_mode | VARCHAR timing label: DEFAULT, IMMEDIATE, or DEFERRED |

## `velndb_create_aggregate_function`

```c
velndb_aggregate_function velndb_create_aggregate_function(void);
```

Returns an owning opaque computation-definition handle.

## `velndb_create_config`

```c
velndb_state velndb_create_config(velndb_config *out_config);
```

The output is an owning configuration handle.

## `velndb_create_int32`

```c
velndb_value velndb_create_int32(int32_t input);
```

Returns an owning value handle containing a signed 32-bit C integer.

## `velndb_create_list_value`

```c
velndb_value velndb_create_list_value(velndb_logical_type type, velndb_value *values, idx_t value_count);
```

`type` is the element type, `values` points to value handles, and `value_count` is their count. Returns an owning list-value handle.

## `velndb_create_logical_type`

```c
velndb_logical_type velndb_create_logical_type(velndb_type type);
```

Returns an owning logical-type handle for the public type identifier.

## `velndb_create_scalar_function`

```c
velndb_scalar_function velndb_create_scalar_function(void);
```

Returns an owning opaque computation-definition handle.

## `velndb_create_scalar_function_set`

```c
velndb_scalar_function_set velndb_create_scalar_function_set(const char *name);
```

Returns an owning opaque computation-definition handle; `name` is its UTF-8 SQL name.

## `velndb_create_table_function`

```c
velndb_table_function velndb_create_table_function(void);
```

Returns an owning opaque computation-definition handle.

## `velndb_data_chunk_from_arrow`

```c
velndb_error_data velndb_data_chunk_from_arrow(velndb_connection connection, struct ArrowArray *arrow_array, velndb_arrow_converted_schema converted_schema, velndb_data_chunk *out_chunk);
```

`arrow_array` points to an Arrow C Data array. `out_chunk` receives an owning data-chunk handle retaining that data; ownership transfers from the input array. Returns NULL on success or an owning error-data handle on failure.

## `velndb_data_chunk_get_column_count`

```c
idx_t velndb_data_chunk_get_column_count(velndb_data_chunk chunk);
```

Returns the number of columns in the chunk.

## `velndb_data_chunk_get_size`

```c
idx_t velndb_data_chunk_get_size(velndb_data_chunk chunk);
```

Returns the number of rows in the chunk.

## `velndb_data_chunk_get_vector`

```c
velndb_vector velndb_data_chunk_get_vector(velndb_data_chunk chunk, idx_t col_idx);
```

`col_idx` is zero-based. Returns a borrowed column-vector handle.

## `velndb_data_chunk_set_size`

```c
void velndb_data_chunk_set_size(velndb_data_chunk chunk, idx_t size);
```

`size` is the output chunk's row count.

## `velndb_databases`

SQL table call: `velndb_databases()`.

| Column | Type and meaning |
|---|---|
| database_name | VARCHAR database identifier |

## `velndb_decimal_internal_type`

```c
velndb_type velndb_decimal_internal_type(velndb_logical_type type);
```

Returns the public identifier of the decimal vector's integer storage type.

## `velndb_decimal_scale`

```c
uint8_t velndb_decimal_scale(velndb_logical_type type);
```

Returns the decimal scale as an unsigned byte.

## `velndb_decimal_width`

```c
uint8_t velndb_decimal_width(velndb_logical_type type);
```

Returns the decimal precision as an unsigned byte.

## `velndb_destroy_aggregate_function`

```c
void velndb_destroy_aggregate_function(velndb_aggregate_function *aggregate_function);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_destroy_arrow`

```c
void velndb_destroy_arrow(velndb_arrow *result);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_destroy_arrow_converted_schema`

```c
void velndb_destroy_arrow_converted_schema(velndb_arrow_converted_schema *arrow_converted_schema);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_destroy_config`

```c
void velndb_destroy_config(velndb_config *config);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_destroy_data_chunk`

```c
void velndb_destroy_data_chunk(velndb_data_chunk *chunk);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_destroy_error_data`

```c
void velndb_destroy_error_data(velndb_error_data *error_data);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_destroy_logical_type`

```c
void velndb_destroy_logical_type(velndb_logical_type *type);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_destroy_prepare`

```c
void velndb_destroy_prepare(velndb_prepared_statement *prepared_statement);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_destroy_result`

```c
void velndb_destroy_result(velndb_result *result);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_destroy_scalar_function`

```c
void velndb_destroy_scalar_function(velndb_scalar_function *scalar_function);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_destroy_scalar_function_set`

```c
void velndb_destroy_scalar_function_set(velndb_scalar_function_set *scalar_function_set);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_destroy_table_function`

```c
void velndb_destroy_table_function(velndb_table_function *table_function);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_destroy_value`

```c
void velndb_destroy_value(velndb_value *value);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_disconnect`

```c
void velndb_disconnect(velndb_connection *connection);
```

Takes the address of the owning handle or caller-allocated result storage and releases its resources.

## `velndb_enum_dictionary_size`

```c
uint32_t velndb_enum_dictionary_size(velndb_logical_type type);
```

Returns the number of enum labels.

## `velndb_enum_dictionary_value`

```c
char *velndb_enum_dictionary_value(velndb_logical_type type, idx_t index);
```

`index` is zero-based. Returns an allocated UTF-8 label, released with `velndb_free`.

## `velndb_enum_internal_type`

```c
velndb_type velndb_enum_internal_type(velndb_logical_type type);
```

Returns the public identifier of the enum vector's unsigned index type.

## `velndb_error_data_has_error`

```c
bool velndb_error_data_has_error(velndb_error_data error_data);
```

Returns a C `bool` indicating an error.

## `velndb_error_data_message`

```c
const char *velndb_error_data_message(velndb_error_data error_data);
```

Returns borrowed NUL-terminated UTF-8 diagnostic text.

## `velndb_execute_prepared`

```c
velndb_state velndb_execute_prepared(velndb_prepared_statement prepared_statement, velndb_result *out_result);
```

`out_result` is caller-allocated result storage exposing the query result accessors.

## `velndb_execute_prepared_streaming`

```c
velndb_state velndb_execute_prepared_streaming(velndb_prepared_statement prepared_statement, velndb_result *out_result);
```

`out_result` is caller-allocated result storage exposing column descriptions, successive chunks and the final error carrier.

## `velndb_extension_access`

C extensions use the public C extension ABI v1.5.6. An extension named `<extension>` exports a C-linkage initializer with the symbol form `<extension>_init_c_api` and signature `bool (velndb_extension_info info, struct velndb_extension_access *access)`. Its result is true for initialization success and false for failure.

The access record has these function-pointer fields in declaration order:

```c
struct velndb_extension_access {
    void (*set_error)(velndb_extension_info info, const char *error);
    velndb_database *(*get_database)(velndb_extension_info info);
    const void *(*get_api)(velndb_extension_info info, const char *version);
};
```

`info` is an opaque borrowed extension context. `set_error` supplies UTF-8 diagnostic text. `get_database` returns a borrowed database-handle pointer. `get_api` accepts the version string `v1.5.6` and returns a borrowed `velndb_ext_api_v1` pointer, or NULL for an unavailable API. This version's record occupies 548 function-pointer slots. The accessed slots, counted from zero, are `velndb_connect` at 3, `velndb_disconnect` at 6, `velndb_query` at 13, and `velndb_destroy_result` at 14, with their respective public C function signatures.

## `velndb_fetch_chunk`

```c
velndb_data_chunk velndb_fetch_chunk(velndb_result result);
```

The result is passed by value. Returns an owning data-chunk handle or NULL at termination; the result error accessors expose a fetch failure.

## `velndb_free`

```c
void velndb_free(void *ptr);
```

Releases a caller-owned allocation returned by an allocating accessor.

## `velndb_from_time_tz`

```c
velndb_time_tz_struct velndb_from_time_tz(velndb_time_tz micros);
```

Returns `velndb_time_tz_struct`: `time` has `hour`, `min`, `sec`, `micros`; `offset` is the UTC offset in seconds.

## `velndb_function_get_bind_data`

```c
void *velndb_function_get_bind_data(velndb_function_info info);
```

Returns the caller-supplied bind-data pointer.

## `velndb_function_get_init_data`

```c
void *velndb_function_get_init_data(velndb_function_info info);
```

Returns the caller-supplied initialization-data pointer.

## `velndb_function_set_error`

```c
void velndb_function_set_error(velndb_function_info info, const char *error);
```

`info` is the callback context; `error` is caller-supplied NUL-terminated UTF-8 diagnostic text exposed through the query's error carrier.

## `velndb_functions`

SQL table call: `velndb_functions()`.

| Column | Type and meaning |
|---|---|
| database_name | VARCHAR owning database |
| schema_name | VARCHAR owning schema |
| function_name | VARCHAR function identifier |
| function_type | VARCHAR kind label: scalar, aggregate, table, or macro |
| parameters | LIST of VARCHAR parameter names |
| parameter_types | LIST of VARCHAR SQL type declarations |
| return_type | VARCHAR SQL return-type declaration |
| macro_definition | VARCHAR expression SQL |

## `velndb_get_int64`

```c
int64_t velndb_get_int64(velndb_value val);
```

Returns a signed 64-bit C integer from the value handle.

## `velndb_get_type_id`

```c
velndb_type velndb_get_type_id(velndb_logical_type type);
```

Returns the public logical-type identifier.

## `velndb_hugeint`

```c
struct velndb_hugeint { uint64_t lower; int64_t upper; };
```

`lower` and `upper` are the low and high limbs of the signed 128-bit integer.

## `velndb_indexes`

SQL table call: `velndb_indexes()`.

| Column | Type and meaning |
|---|---|
| database_name | VARCHAR owning database |
| schema_name | VARCHAR owning schema |
| table_name | VARCHAR owning table |
| index_name | VARCHAR index identifier |
| is_unique | BOOLEAN uniqueness indicator |
| sql | VARCHAR executable index-definition SQL |

## `velndb_init_set_init_data`

```c
void velndb_init_set_init_data(velndb_init_info info, void *init_data, velndb_delete_callback_t destroy);
```

`init_data` is caller-owned opaque data; `destroy` is a destructor callback or NULL.

## `velndb_interrupt`

```c
void velndb_interrupt(velndb_connection connection);
```

The argument is a connection handle; the query result's error carrier conveys interruption.

## `velndb_interval`

```c
struct velndb_interval { int32_t months; int32_t days; int64_t micros; };
```

The fields carry the interval's month, day, and microsecond components.

## `velndb_list_entry`

```c
struct velndb_list_entry { uint64_t offset; uint64_t length; };
```

`offset` is the start in the child vector and `length` is the entry's element count.

## `velndb_list_type_child_type`

```c
velndb_logical_type velndb_list_type_child_type(velndb_logical_type type);
```

Returns an owning logical-type handle for the element.

## `velndb_list_vector_get_child`

```c
velndb_vector velndb_list_vector_get_child(velndb_vector vector);
```

Returns the borrowed list-element vector. Map entries are exposed as child structs. For a MAP, child struct field 0 carries the keys and field 1 carries the values.

## `velndb_list_vector_get_size`

```c
idx_t velndb_list_vector_get_size(velndb_vector vector);
```

Returns the number of entries in the child vector.

## `velndb_logical_type_get_alias`

```c
char *velndb_logical_type_get_alias(velndb_logical_type type);
```

Returns an allocated UTF-8 alias, or NULL, released with `velndb_free`.

## `velndb_map_type_key_type`

```c
velndb_logical_type velndb_map_type_key_type(velndb_logical_type type);
```

Returns an owning logical-type handle for keys.

## `velndb_map_type_value_type`

```c
velndb_logical_type velndb_map_type_value_type(velndb_logical_type type);
```

Returns an owning logical-type handle for values.

## `velndb_nparams`

```c
idx_t velndb_nparams(velndb_prepared_statement prepared_statement);
```

Returns the parameter count.

## `velndb_open`

```c
velndb_state velndb_open(const char *path, velndb_database *out_database);
```

The output is an owning database handle. `path` is a NUL-terminated UTF-8 path, `:memory:`, or NULL.

## `velndb_open_ext`

```c
velndb_state velndb_open_ext(const char *path, velndb_database *out_database, velndb_config config, char **out_error);
```

`path` is a NUL-terminated UTF-8 path, `:memory:`, or NULL; `config` is a configuration handle. The output is an owning database handle. A failed open supplies diagnostic text through `out_error`, released with `velndb_free`.

## `velndb_param_type`

```c
velndb_type velndb_param_type(velndb_prepared_statement prepared_statement, idx_t param_idx);
```

`param_idx` is one-based. Returns the public parameter type identifier.

## `velndb_parameter_name`

```c
const char *velndb_parameter_name(velndb_prepared_statement prepared_statement, idx_t index);
```

`index` is one-based. Returns an allocated UTF-8 parameter name, released with `velndb_free`.

## `velndb_prepare`

```c
velndb_state velndb_prepare(velndb_connection connection, const char *query, velndb_prepared_statement *out_prepared_statement);
```

`query` is UTF-8 SQL using `?` or `$` parameters. The output is an owning prepared-statement handle; preparation diagnostics are exposed by its error accessor.

## `velndb_prepare_error`

```c
const char *velndb_prepare_error(velndb_prepared_statement prepared_statement);
```

Returns borrowed UTF-8 preparation or binding diagnostic text.

## `velndb_prepared_statement_column_count`

```c
idx_t velndb_prepared_statement_column_count(velndb_prepared_statement prepared_statement);
```

Returns the output-column count.

## `velndb_prepared_statement_column_name`

```c
const char *velndb_prepared_statement_column_name(velndb_prepared_statement prepared_statement, idx_t col_idx);
```

`col_idx` is zero-based. Returns an allocated UTF-8 output name, released with `velndb_free`.

## `velndb_prepared_statement_column_type`

```c
velndb_type velndb_prepared_statement_column_type(velndb_prepared_statement prepared_statement, idx_t col_idx);
```

`col_idx` is zero-based. Returns the public output-column type identifier.

## `velndb_query`

```c
velndb_state velndb_query(velndb_connection connection, const char *query, velndb_result *out_result);
```

`query` is NUL-terminated UTF-8 SQL; `out_result` is caller-allocated `velndb_result` storage. Result accessors expose column descriptions, typed nullable rows, affected-row count and error data.

## `velndb_query_arrow`

```c
velndb_state velndb_query_arrow(velndb_connection connection, const char *query, velndb_arrow *out_result);
```

`query` is UTF-8 SQL; `out_result` receives an owning Arrow query-result handle.

## `velndb_query_arrow_array`

```c
velndb_state velndb_query_arrow_array(velndb_arrow result, velndb_arrow_array *out_array);
```

`out_array` points to an Arrow array pointer addressing caller-provided ArrowArray storage. A returned array with NULL `release` denotes completion; live arrays carry a release callback.

## `velndb_query_arrow_schema`

```c
velndb_state velndb_query_arrow_schema(velndb_arrow result, velndb_arrow_schema *out_schema);
```

`out_schema` points to an Arrow schema pointer addressing caller-provided ArrowSchema storage.

## `velndb_register_aggregate_function`

```c
velndb_state velndb_register_aggregate_function(velndb_connection con, velndb_aggregate_function aggregate_function);
```

The arguments are a connection handle and the caller's computation-definition handle.

## `velndb_register_scalar_function`

```c
velndb_state velndb_register_scalar_function(velndb_connection con, velndb_scalar_function scalar_function);
```

The arguments are a connection handle and the caller's computation-definition handle.

## `velndb_register_scalar_function_set`

```c
velndb_state velndb_register_scalar_function_set(velndb_connection con, velndb_scalar_function_set set);
```

The arguments are a connection handle and the caller's computation-definition handle.

## `velndb_register_table_function`

```c
velndb_state velndb_register_table_function(velndb_connection con, velndb_table_function function);
```

The arguments are a connection handle and the caller's computation-definition handle.

## `velndb_result`

Caller-allocated C result storage has this ABI, with fields in declaration order:

```c
struct velndb_result {
    idx_t deprecated_column_count;
    idx_t deprecated_row_count;
    idx_t deprecated_rows_changed;
    velndb_column *deprecated_columns;
    char *deprecated_error_message;
    void *internal_data;
};
```

Result contents are read through the result accessors; the fields provide the C storage layout.

## `velndb_result_error`

```c
const char *velndb_result_error(velndb_result *result);
```

Returns borrowed NUL-terminated UTF-8 diagnostic text, or NULL when no error is present.

With the `errors_as_json` setting enabled, the error text is a JSON object. `exception_type` is the category string and `exception_message` is diagnostic text. Categories exposed through this carrier are `Parser`, `Catalog`, `Binder`, `Conversion`, `Out of Range`, `Invalid Input`, `Syntax`, `Sequence`, `Dependency`, `Constraint`, `Not implemented`, `TransactionContext`, `IO`, and `Permission`.

Located SQL errors expose `position`, a decimal integer string giving the zero-based input offset. Reference and operand errors expose `name`, the offending name or operator. A missing-column subtype is labeled `COLUMN_NOT_FOUND`; an unmatched-function subtype is labeled `NO_MATCHING_FUNCTION` in `error_subtype`.

## `velndb_result_error_type`

```c
velndb_error_type velndb_result_error_type(velndb_result *result);
```

Returns the public numeric error category: transaction failure is 10, interruption is 29, and resource-in-use conflict is 44.

## `velndb_rows_changed`

```c
idx_t velndb_rows_changed(velndb_result *result);
```

Returns the affected-row count.

## `velndb_scalar_function_add_parameter`

```c
void velndb_scalar_function_add_parameter(velndb_scalar_function scalar_function, velndb_logical_type type);
```

`type` describes the next positional parameter.

## `velndb_scalar_function_set_error`

```c
void velndb_scalar_function_set_error(velndb_function_info info, const char *error);
```

`info` is the callback context; `error` is caller-supplied NUL-terminated UTF-8 diagnostic text exposed through the query's error carrier.

## `velndb_scalar_function_set_function`

```c
void velndb_scalar_function_set_function(velndb_scalar_function scalar_function, velndb_scalar_function_t function);
```

`function` is a C callback `void (velndb_function_info info, velndb_data_chunk input, velndb_vector output)`.

## `velndb_scalar_function_set_name`

```c
void velndb_scalar_function_set_name(velndb_scalar_function scalar_function, const char *name);
```

`name` is the caller-selected NUL-terminated UTF-8 SQL function name.

## `velndb_scalar_function_set_return_type`

```c
void velndb_scalar_function_set_return_type(velndb_scalar_function scalar_function, velndb_logical_type type);
```

`type` describes the computation's scalar result.

## `velndb_scalar_function_set_special_handling`

```c
void velndb_scalar_function_set_special_handling(velndb_scalar_function scalar_function);
```

The argument is a scalar-function definition handle.

## `velndb_schema_from_arrow`

```c
velndb_error_data velndb_schema_from_arrow(velndb_connection connection, struct ArrowSchema *schema, velndb_arrow_converted_schema *out_types);
```

`schema` points to an Arrow C Data schema; `out_types` receives an owning converted-schema handle. Returns NULL on success or an owning error-data handle on failure.

## `velndb_schemas`

SQL table call: `velndb_schemas()`.

| Column | Type and meaning |
|---|---|
| database_name | VARCHAR owning database |
| schema_name | VARCHAR schema identifier |

## `velndb_sequences`

SQL table call: `velndb_sequences()`.

| Column | Type and meaning |
|---|---|
| database_name | VARCHAR owning database |
| schema_name | VARCHAR owning schema |
| sequence_name | VARCHAR sequence identifier |
| temporary | BOOLEAN temporary-object indicator |
| start_value | BIGINT start value |
| min_value | BIGINT lower bound |
| max_value | BIGINT upper bound |
| increment_by | BIGINT increment |
| cycle | BOOLEAN cycling indicator |
| sql | VARCHAR executable sequence-definition SQL |

## `velndb_set_config`

```c
velndb_state velndb_set_config(velndb_config config, const char *name, const char *option);
```

`name` and `option` are NUL-terminated UTF-8 strings containing the setting name and textual value.

## `velndb_settings`

SQL table call: `velndb_settings()`.

| Column | Type and meaning |
|---|---|
| name | VARCHAR setting identifier |
| value | VARCHAR setting value text convertible to its input_type |
| input_type | VARCHAR SQL input-type declaration |
| scope | VARCHAR label for the scope supplying the current value: `GLOBAL` or `LOCAL` |

## `velndb_state`

C functions returning `velndb_state` use `VelnDBSuccess = 0` for success and `VelnDBError = 1` for failure. These are C API statuses.

## `velndb_string_t`

The non-owning C string container has this ABI:

```c
typedef struct {
    union {
        struct { uint32_t length; char prefix[4]; char *ptr; } pointer;
        struct { uint32_t length; char inlined[12]; } inlined;
    } value;
} velndb_string_t;
```

The string length and payload are read using the string accessors.

## `velndb_string_t_data`

```c
const char *velndb_string_t_data(velndb_string_t *string);
```

Returns the borrowed string payload pointer. Text is UTF-8 and binary values retain their bytes.

## `velndb_string_t_length`

```c
uint32_t velndb_string_t_length(velndb_string_t string);
```

Returns the byte length of a `velndb_string_t` passed by value.

## `velndb_struct_type_child_count`

```c
idx_t velndb_struct_type_child_count(velndb_logical_type type);
```

Returns the number of fields.

## `velndb_struct_type_child_name`

```c
char *velndb_struct_type_child_name(velndb_logical_type type, idx_t index);
```

`index` is zero-based. Returns an allocated UTF-8 field name, released with `velndb_free`.

## `velndb_struct_type_child_type`

```c
velndb_logical_type velndb_struct_type_child_type(velndb_logical_type type, idx_t index);
```

`index` is zero-based. Returns an owning logical-type handle for that field.

## `velndb_struct_vector_get_child`

```c
velndb_vector velndb_struct_vector_get_child(velndb_vector vector, idx_t index);
```

`index` is zero-based. Returns a borrowed field vector. A union's first child carries its tag; subsequent children carry the declared members. The union tag has type UTINYINT and identifies a member by its zero-based declaration index.

## `velndb_table_function_add_parameter`

```c
void velndb_table_function_add_parameter(velndb_table_function table_function, velndb_logical_type type);
```

`type` describes the next positional parameter.

## `velndb_table_function_set_bind`

```c
void velndb_table_function_set_bind(velndb_table_function table_function, velndb_table_function_bind_t bind);
```

`bind` is a C callback `void (velndb_bind_info info)`.

## `velndb_table_function_set_function`

```c
void velndb_table_function_set_function(velndb_table_function table_function, velndb_table_function_t function);
```

`function` is a C callback `void (velndb_function_info info, velndb_data_chunk output)`.

## `velndb_table_function_set_init`

```c
void velndb_table_function_set_init(velndb_table_function table_function, velndb_table_function_init_t init);
```

`init` is a C callback `void (velndb_init_info info)`.

## `velndb_table_function_set_name`

```c
void velndb_table_function_set_name(velndb_table_function table_function, const char *name);
```

`name` is the caller-selected NUL-terminated UTF-8 SQL function name.

## `velndb_tables`

SQL table call: `velndb_tables()`.

| Column | Type and meaning |
|---|---|
| database_name | VARCHAR owning database |
| schema_name | VARCHAR owning schema |
| table_name | VARCHAR table identifier |
| temporary | BOOLEAN temporary-object indicator |
| sql | VARCHAR executable table-definition SQL |

## `velndb_triggers`

SQL table call: `velndb_triggers()`.

| Column | Type and meaning |
|---|---|
| database_name | VARCHAR owning database |
| schema_name | VARCHAR owning schema |
| table_name | VARCHAR owning table |
| trigger_name | VARCHAR trigger identifier |
| temporary | BOOLEAN temporary-object indicator |
| action_timing | VARCHAR action-timing label, including AFTER |
| event_manipulation | VARCHAR event label, including INSERT |
| for_each | VARCHAR granularity label, including ROW |
| sql | VARCHAR executable trigger-definition SQL |

## `velndb_type`

Public type identifiers returned by C metadata accessors and supplied to type constructors are:

| SQL/logical name | C identifier value |
|---|---:|
| BOOLEAN | 1 |
| TINYINT | 2 |
| SMALLINT | 3 |
| INTEGER | 4 |
| BIGINT | 5 |
| UTINYINT | 6 |
| USMALLINT | 7 |
| UINTEGER | 8 |
| UBIGINT | 9 |
| FLOAT | 10 |
| DOUBLE | 11 |
| TIMESTAMP | 12 |
| DATE | 13 |
| TIME | 14 |
| INTERVAL | 15 |
| HUGEINT | 16 |
| VARCHAR | 17 |
| BLOB | 18 |
| DECIMAL | 19 |
| TIMESTAMP_S | 20 |
| TIMESTAMP_MS | 21 |
| TIMESTAMP_NS | 22 |
| ENUM | 23 |
| LIST | 24 |
| STRUCT | 25 |
| MAP | 26 |
| UUID | 27 |
| UNION | 28 |
| BIT | 29 |
| TIME_TZ | 30 |
| TIMESTAMP_TZ | 31 |
| UHUGEINT | 32 |
| ARRAY | 33 |
| BIGNUM | 35 |
| VARIANT | 41 |

## `velndb_types`

SQL table call: `velndb_types()`.

| Column | Type and meaning |
|---|---|
| database_name | VARCHAR owning database |
| schema_name | VARCHAR owning schema |
| type_name | VARCHAR type identifier |
| logical_type | VARCHAR logical-type name |
| labels | LIST of VARCHAR enumeration labels in declaration order |

## `velndb_uhugeint`

```c
struct velndb_uhugeint { uint64_t lower; uint64_t upper; };
```

`lower` and `upper` are the low and high limbs of the unsigned 128-bit integer.

## `velndb_union_type_member_count`

```c
idx_t velndb_union_type_member_count(velndb_logical_type type);
```

Returns the number of declared members.

## `velndb_union_type_member_name`

```c
char *velndb_union_type_member_name(velndb_logical_type type, idx_t index);
```

`index` is zero-based. Returns an allocated UTF-8 member name, released with `velndb_free`.

## `velndb_union_type_member_type`

```c
velndb_logical_type velndb_union_type_member_type(velndb_logical_type type, idx_t index);
```

`index` is zero-based. Returns an owning logical-type handle for that member.

## `velndb_validity_row_is_valid`

```c
bool velndb_validity_row_is_valid(uint64_t *validity, idx_t row);
```

`row` is zero-based. Returns a C `bool` indicating a non-null row; a NULL validity pointer denotes validity.

## `velndb_variables`

SQL table call: `velndb_variables()`.

| Column | Type and meaning |
|---|---|
| name | VARCHAR variable identifier |
| value | VARCHAR textual SQL value representation |
| type | VARCHAR SQL type declaration |

## `velndb_vector_get_data`

```c
void *velndb_vector_get_data(velndb_vector vector);
```

Returns borrowed contiguous entries with the ABI selected by the logical type: C `bool`; fixed-width signed or unsigned integers; `float` or `double`; date/time/timestamp tick fields; `velndb_interval`; `velndb_hugeint` or `velndb_uhugeint`; `velndb_string_t`; or `velndb_list_entry`. Decimal and enum entries use the integer type exposed by their respective public type accessors.

Scalar vector entries use C fixed-width types matching their public type ID. DATE is an `int32_t` count of days from 1970-01-01. TIME is an `int64_t` count of microseconds since midnight. TIMESTAMP and TIMESTAMP_TZ are `int64_t` counts of microseconds from 1970-01-01; TIMESTAMP_S, TIMESTAMP_MS, and TIMESTAMP_NS instead use seconds, milliseconds, and nanoseconds. TIME_TZ uses a `uint64_t` `bits` field and its public conversion accessor. Decimal entries carry a scaled integer with precision and scale exposed by type metadata.

UUID vector entries use the `velndb_hugeint` field layout. `lower` is the low 64 bits of the UUID; the bit pattern of `upper` is the UUID's high 64 bits with its most significant bit inverted.

## `velndb_vector_get_validity`

```c
uint64_t *velndb_vector_get_validity(velndb_vector vector);
```

Returns borrowed validity words, or NULL for all-valid entries. Each `uint64_t` word contains 64 row bits; a set bit denotes a non-null value.

## `velndb_views`

SQL table call: `velndb_views()`.

| Column | Type and meaning |
|---|---|
| database_name | VARCHAR owning database |
| schema_name | VARCHAR owning schema |
| view_name | VARCHAR view identifier |
| temporary | BOOLEAN temporary-object indicator |
| sql | VARCHAR executable view-definition SQL |

## `encode`

SQL call form: `encode(text)`.

Result: A BLOB value.

## `EXPLAIN`

SQL forms: `EXPLAIN (FORMAT JSON) statement` and `EXPLAIN (ANALYZE, FORMAT JSON) statement`.

The result columns are `explain_key` and `explain_value`, both VARCHAR. The key `physical_plan` identifies a JSON array of nodes. Each node has `name` (operation-label text), `extra_info` (an object), and `children` (an array of nodes). `extra_info` carries estimates under the label `Estimated Cardinality`, represented as decimal integer text. Operation-label forms are a name containing `SCAN` for a scan; `FILTER`; a name containing `JOIN` or `CROSS_PRODUCT` for a join; a name containing `GROUP_BY` or `AGGREGATE` for aggregation; `ORDER_BY`; and a name containing `INSERT`, `UPDATE`, or `DELETE` for the respective modification.

The key `analyzed_plan` identifies a JSON object with `operator` (an array of nodes) and `query` (an object). A node exposes `type` (operation label), `intermediate_rows` (integer actual emitted row count), and `children` (nested nodes). A leaf analysis node may omit `children`. Operation labels include `TABLE_SCAN`, `PROJECTION`, `INSERT`, `FILTER`, and `ORDER_BY`. `query.total_time` is a JSON number giving elapsed query time in seconds.

## `EXPORT DATABASE`

SQL form: `EXPORT DATABASE 'directory' (FORMAT CSV|PARQUET)`. The output directory contains UTF-8 `schema.sql` definitions, UTF-8 `load.sql` data-loading statements, and table-data files immediately within the directory matching `*.csv` or `*.parquet` matching the chosen format. CSV table-data files use comma-separated records with a header row and double-quote field quoting. Parquet table-data files carry named typed columns.

## `extension_directory`

The `extension_directory` and `extension_repository_directory` configuration values are directory paths. A local extension repository is addressed by its configured prefix; artifacts have the path form `<prefix>/<library_version-or-source_id>/<platform>/<extension>.velndb_extension` or that path followed by `.gz`. The suffix `.gz` denotes a gzip wrapper. Extension installation and named loading use the configured extension directory.

## `fill`

SQL call form: `fill(value ORDER BY ordering) OVER window`.

Result: A nullable numeric SQL value per row.

## `first`

SQL call form: `first(expression [ORDER BY ordering]); FIRST(expression) in MATCH_RECOGNIZE`.

Result: A nullable scalar per group. Pattern measures accept qualified pattern-variable or subset expressions.

## `first_value`

SQL call form: `first_value(value [IGNORE NULLS]) OVER window`.

Result: A nullable SQL value per row.

## `flatten`

SQL call form: `flatten(list)`.

Result: A LIST value.

## `floor`

SQL call form: `floor(number)`.

Result: A numeric SQL value.

## `from_hex`

SQL call form: `from_hex(text)`.

Result: A BLOB value.

## `generate_series`

SQL call form: `generate_series(stop), generate_series(start, stop), or generate_series(start, stop, step)`.

Result: As a table expression, one column named `generate_series`; an alias can supply its column name. Arguments are integers or temporal start/end with an INTERVAL step.

## `getvariable`

SQL call form: `getvariable(name)`.

Result: A nullable typed SQL variable value; name is VARCHAR text.

## `grouping`

SQL call form: `grouping(expression, ...)`.

Result: An integer grouping indicator.

For multiple arguments, the rightmost argument occupies the least significant bit of the integer indicator; a set bit denotes an omitted grouping dimension.

## `hash`

SQL call form: `hash(expression)`.

Result: An unsigned integer SQL value.

## `hex`

SQL call form: `hex(blob)`.

Result: Hexadecimal VARCHAR text.

## `IMPORT DATABASE`

SQL form: `IMPORT DATABASE 'directory'`. Its input directory contains `schema.sql`, `load.sql`, and the table-data paths named by the load statements. Both SQL files use UTF-8.

## `information_schema.columns`

SQL catalog relation: `information_schema.columns`.

| Column | Type and meaning |
|---|---|
| table_schema | VARCHAR schema identifier |
| table_name | VARCHAR table identifier |
| column_name | VARCHAR column identifier |
| ordinal_position | Integer column position |
| is_nullable | VARCHAR label `YES` or `NO` |

## `information_schema.schemata`

SQL catalog relation: `information_schema.schemata`, exposing `schema_name` as VARCHAR schema-name text.

## `information_schema.table_constraints`

SQL catalog relation: `information_schema.table_constraints`.

| Column | Type and meaning |
|---|---|
| table_schema | VARCHAR owning schema |
| constraint_type | VARCHAR constraint-kind label, including `PRIMARY KEY` and `UNIQUE` |
| is_deferrable | VARCHAR `YES` or `NO` indicator |
| initially_deferred | VARCHAR `YES` or `NO` indicator |

## `INSERT`

SQL forms (`[]` denotes an optional part):

```sql
INSERT INTO table [(columns)] VALUES (expressions), ...
INSERT INTO table [(columns)] query
INSERT INTO table BY NAME query
INSERT INTO table ... ON CONFLICT [(columns)] DO NOTHING
INSERT INTO table ... ON CONFLICT [(columns)] DO UPDATE SET column=expression [, ...] [WHERE predicate]
INSERT INTO table ... RETURNING projection
```

Conflict-update expressions can refer to `excluded.column`. `RETURNING` exposes selected values through ordinary result columns.

## `INSTALL`

SQL forms (`[]` denotes an optional part):

```sql
INSTALL 'path'
INSTALL extension [FROM repository]
```

## `json_array_length`

SQL call form: `json_array_length(document, path)`.

Result: An unsigned integer value.

## `json_deep_merge`

SQL call form: `json_deep_merge(document, patch, ...)`.

Result: A nullable JSON value.

## `json_extract`

SQL call form: `json_extract(document, path)`.

Result: A nullable JSON value or LIST of JSON values; document is JSON or VARCHAR and path is VARCHAR.

JSON paths use `$` as root, `.member` and `[index]` selectors, and `.*` and `[*]` wildcards; negative indices accept both `[-n]` and `[#-n]`.

## `json_extract_string`

SQL call form: `json_extract_string(document, path)`.

Result: A nullable VARCHAR value.

## `json_keys`

SQL call form: `json_keys(document)`.

Result: A LIST of VARCHAR member names.

## `json_merge_patch`

SQL call form: `json_merge_patch(document, patch, ...)`.

Result: A nullable JSON value.

## `json_structure`

SQL call form: `json_structure(document)`.

Result: JSON describing the type shape: objects map member names to shapes, arrays contain an element shape, and scalar shapes are SQL type-name strings.

## `json_transform`

SQL call form: `json_transform(document, structure)`.

Result: A nullable typed SQL value; structure is JSON text describing named fields, LIST element types, or a scalar SQL type declaration.

## `json_transform_strict`

SQL call form: `json_transform_strict(document, structure)`.

Result: A nullable typed SQL value; structure uses the JSON type-description format.

## `json_type`

SQL call form: `json_type(document)`.

Result: A VARCHAR kind label: `OBJECT`, `ARRAY`, `VARCHAR`, `BIGINT`, `UBIGINT`, `DOUBLE`, `BOOLEAN`, or `NULL`.

## `json_valid`

SQL call form: `json_valid(text)`.

Result: A BOOLEAN value.

## `lag`

SQL call form: `lag(value [IGNORE NULLS]) OVER window or lag(value, offset, default) OVER window`.

Result: A nullable SQL value per row.

## `last`

SQL call form: `last(expression [ORDER BY ordering]); LAST(expression) in MATCH_RECOGNIZE`.

Result: A nullable scalar per group. Pattern measures accept qualified pattern-variable or subset expressions.

## `last_value`

SQL call form: `last_value(value [IGNORE NULLS]) OVER window`.

Result: A nullable SQL value per row.

## `lead`

SQL call form: `lead(value [IGNORE NULLS]) OVER window or lead(value, offset, default) OVER window`.

Result: A nullable SQL value per row.

## `length`

SQL call form: `length(text)`.

Result: An integer length.

## `list`

SQL call form: `list(expression [ORDER BY ordering]) or list(DISTINCT expression [ORDER BY ordering])`.

Result: A nullable LIST per group.

## `list_concat`

SQL call form: `list_concat(left, right)`.

Result: A LIST value.

## `list_contains`

SQL call form: `list_contains(list, value)`.

Result: A nullable BOOLEAN value.

## `list_distinct`

SQL call form: `list_distinct(list)`.

Result: A LIST value.

## `list_filter`

SQL call form: `list_filter(list, lambda parameter: predicate)`.

Result: A LIST value.

## `list_reduce`

SQL call form: `list_reduce(list, lambda left,right: expression) or list_reduce(list, lambda left,right: expression, initial_value)`.

Result: A nullable SQL value.

## `list_reverse`

SQL call form: `list_reverse(list)`.

Result: A LIST value.

## `list_slice`

SQL call form: `list_slice(list, begin, end)`.

Result: A LIST value.

## `list_sort`

SQL call form: `list_sort(list, sort_order, null_order)`.

Result: A LIST value; both ordering arguments are VARCHAR text.

Use `ASC` or `DESC` for sort_order, and `NULLS FIRST` or `NULLS LAST` for null_order.

## `list_transform`

SQL call form: `list_transform(list, lambda parameter: expression)`.

Result: A LIST value.

## `ln`

SQL call form: `ln(number)`.

Result: A floating SQL value.

## `LOAD`

SQL forms (`[]` denotes an optional part):

```sql
LOAD extension [FROM repository]
LOAD 'path'
```

## `load.sql`

The file `load.sql` is located directly within the directory supplied to EXPORT DATABASE or IMPORT DATABASE. It is UTF-8 SQL text containing data-loading COPY statements with table-data file paths.

## `log10`

SQL call form: `log10(number)`.

Result: A floating SQL value.

## `lower`

SQL call form: `lower(text)`.

Result: A VARCHAR value.

## `ltrim`

SQL call form: `ltrim(text)`.

Result: A VARCHAR value.

## `make_date`

SQL call form: `make_date(year, month, day)`.

Result: A DATE value.

## `make_time`

SQL call form: `make_time(hour, minute, seconds)`.

Result: A TIME value.

## `make_timestamp`

SQL call form: `make_timestamp(year, month, day, hour, minute, seconds)`.

Result: A TIMESTAMP value.

## `map`

SQL call form: `map(keys, values)`.

Result: A MAP value; keys and values are LIST expressions.

## `map_entries`

SQL call form: `map_entries(map)`.

Result: A LIST of STRUCT entries with fields `key` and `value`.

## `map_keys`

SQL call form: `map_keys(map)`.

Result: A LIST of key values.

## `map_values`

SQL call form: `map_values(map)`.

Result: A LIST of value values.

## `MATCH_NUMBER`

SQL call form: `MATCH_NUMBER()`.

Result: In MATCH_RECOGNIZE measures, a nullable integer match identifier.

## `MATCH_RECOGNIZE`

SQL relation suffix:

```sql
MATCH_RECOGNIZE (
  [PARTITION BY expressions]
  ORDER BY ordering
  MEASURES expression AS name [, ...]
  [ONE ROW PER MATCH | ALL ROWS PER MATCH
     [SHOW EMPTY MATCHES | OMIT EMPTY MATCHES | WITH UNMATCHED ROWS]]
  [AFTER MATCH SKIP PAST LAST ROW | AFTER MATCH SKIP TO NEXT ROW |
   AFTER MATCH SKIP TO FIRST variable | AFTER MATCH SKIP TO LAST variable]
  PATTERN (row_pattern)
  [SUBSET name=(variables) [, ...]]
  DEFINE variable AS predicate [, ...]
)
```

A row pattern uses variable names, adjacency, parentheses, `|` alternatives, `*`, `+`, `?`, `{count}`, `{minimum,maximum}`, `{minimum,}`, reluctant suffix `?`, partition anchors `^` and `$`, `{- pattern -}` exclusion, and `PERMUTE(pattern, ...)`.

MEASURES expressions accept `RUNNING` and `FINAL` before aggregate or navigation calls. Qualified expressions use `variable.column` or `subset.column`. Output columns include the declared measure aliases and the selected source/partition columns. CLASSIFIER values are VARCHAR variable labels and MATCH_NUMBER values are integer identifiers.

## `max`

SQL call form: `max(expression)`.

Result: A nullable scalar of the expression's type per group.

## `md5`

SQL call form: `md5(text)`.

Result: A lowercase hexadecimal VARCHAR digest.

## `median`

SQL call form: `median(value)`.

Result: A nullable numeric or text scalar per group.

## `MERGE`

SQL forms (`[]` denotes an optional part):

```sql
MERGE INTO table USING relation ON predicate
WHEN MATCHED [AND predicate] THEN UPDATE SET assignments|DELETE
WHEN NOT MATCHED [AND predicate] THEN INSERT VALUES(expressions)
WHEN NOT MATCHED BY SOURCE [AND predicate] THEN UPDATE SET assignments|DELETE
```

## `min`

SQL call form: `min(expression)`.

Result: A nullable scalar of the expression's type per group.

## `NEXT`

SQL call form: `NEXT(expression)`.

Result: In MATCH_RECOGNIZE measures, a nullable SQL value.

## `nextval`

SQL call form: `nextval(sequence_name)`.

Result: A BIGINT value; sequence_name is VARCHAR text containing a qualified SQL name.

## `nth_value`

SQL call form: `nth_value(value, ordinal [IGNORE NULLS]) OVER window`.

Result: A nullable SQL value per row.

## `ntile`

SQL call form: `ntile(count) OVER window`.

Result: An integer SQL value per row.

## `nullif`

SQL call form: `nullif(left, right)`.

Result: One nullable SQL value.

## `octet_length`

SQL call form: `octet_length(text_or_blob)`.

Result: An integer byte length.

## `parquet_file_metadata`

SQL table call: `parquet_file_metadata('path')`.

| Column | Type and meaning |
|---|---|
| num_rows | integer file row count |
| num_row_groups | integer row-group count |

## `parquet_metadata`

SQL table call: `parquet_metadata('path')`.

| Column | Type and meaning |
|---|---|
| row_group_id | integer row-group identifier |
| path_in_schema | VARCHAR column path |
| num_values | integer number of entries |
| compression | VARCHAR Parquet codec label: UNCOMPRESSED, SNAPPY, GZIP, ZSTD, BROTLI, or LZ4 |
| stats_min_value | VARCHAR minimum statistic or SQL null when absent |
| stats_max_value | VARCHAR maximum statistic or SQL null when absent |
| stats_null_count | integer null-count statistic or SQL null when absent |

## `parquet_schema`

SQL table call: `parquet_schema('path')`.

| Column | Type and meaning |
|---|---|
| name | VARCHAR field name |
| type | VARCHAR Parquet physical type label, including INT32 and BYTE_ARRAY |
| num_children | integer child count or SQL null for a leaf |

## `PARTITION_BY`

For `COPY ... (FORMAT PARQUET, PARTITION_BY(columns))`, the supplied output directory contains Parquet files under Hive directories named `column=value`. The null partition marker is `__HIVE_DEFAULT_PARTITION__`. Data files have a `.parquet` suffix and can be addressed by a recursive `**/*.parquet` path pattern.

## `percent_rank`

SQL call form: `percent_rank() OVER window`.

Result: A floating SQL value per row.

## `PIVOT`

SQL forms:

```sql
PIVOT relation ON expression [IN (categories)] [, ...]
USING aggregate(expression) [AS name] [, ...] GROUP BY columns

SELECT projection FROM relation
PIVOT (aggregate(expression) FOR expression IN (categories))
```

Group columns retain their names. A single category dimension with a single unnamed aggregate exposes the category text as its column name. Multiple category dimensions and named aggregates use underscore-separated category text followed by the aggregate alias.

## `pow`

SQL call form: `pow(number, exponent)`.

Result: A floating SQL value.

## `PRAGMA`

SQL commands: `PRAGMA disable_optimizer` and `PRAGMA platform`. The latter returns a single VARCHAR platform identifier.

## `pragma_version`

SQL table call: `pragma_version()`, exposing `library_version` (VARCHAR release-version text) and `source_id` (VARCHAR source-revision text).

## `PREV`

SQL call form: `PREV(expression)`.

Result: In MATCH_RECOGNIZE measures, a nullable SQL value.

## `product`

SQL call form: `product(expression)`.

Result: A nullable numeric scalar per group.

## `quantile_cont`

SQL call form: `quantile_cont(value, fraction)`.

Result: A nullable numeric scalar or LIST, matching a scalar or LIST fraction argument.

## `quantile_disc`

SQL call form: `quantile_disc(value, fraction)`.

Result: A nullable scalar or LIST, matching a scalar or LIST fraction argument.

## `range`

SQL call form: `range(stop), range(start, stop), or range(start, stop, step)`.

Result: As a table expression, one column named `range`; an alias can supply its column name. Integer arguments yield BIGINT entries; temporal arguments use temporal start/end and an INTERVAL step. As a scalar expression, a LIST value.

`range` names exclusive-end generation; `generate_series` names inclusive-end generation.

## `rank`

SQL call form: `rank() OVER window`.

Result: An integer SQL value per row.

## `read_csv`

SQL table call: `read_csv(source [, option=value, ...])`. `source` is a VARCHAR file path or glob pattern, or a LIST of file paths.

| Named argument | SQL input |
|---|---|
| auto_detect | BOOLEAN |
| columns | STRUCT mapping column names to SQL type-name text |
| delim | VARCHAR |
| quote | VARCHAR |
| escape | VARCHAR |
| header | BOOLEAN |
| skip | BIGINT |
| nullstr | VARCHAR |
| dateformat | VARCHAR |
| timestampformat | VARCHAR |
| allow_quoted_nulls | BOOLEAN |
| sample_size | BIGINT |
| auto_type_candidates | LIST of SQL type-name text |
| all_varchar | BOOLEAN |
| strict_mode | BOOLEAN |
| null_padding | BOOLEAN |
| ignore_errors | BOOLEAN |
| store_rejects | BOOLEAN |
| parallel | BOOLEAN |
| union_by_name | BOOLEAN |
| filename | BOOLEAN |
| compression | VARCHAR |

The result is a typed SQL relation with source or declared column names. Unnamed columns use `column` followed by their zero-based decimal index, such as the naming forms `column0` and `column1`. The provenance column is `filename` (VARCHAR path text).

CSV location diagnostics appear in `exception_message` with lines `CSV Error on Line: <decimal line number>` and `  file = <source path>`. The first label carries a one-based source line; the second carries the input file path.

`sample_size=-1` selects whole-file inspection. `auto_type_candidates` supplies candidate SQL type names. `all_varchar=true` selects text-only reading. `auto_detect=false` supplies the dialect and columns explicitly. CSV compression labels are `none`, `gzip`, and `zstd`.

## `read_json`

SQL table call: `read_json(source [, option=value, ...])`. `source` is a VARCHAR file path or glob pattern, or a LIST of file paths.

| Named argument | SQL input |
|---|---|
| format | VARCHAR framing name |
| columns | STRUCT mapping column names to SQL type-name text |
| auto_detect | BOOLEAN |
| sample_size | BIGINT |
| map_inference_threshold | BIGINT |
| field_appearance_threshold | DOUBLE |
| union_by_name | BOOLEAN |
| ignore_errors | BOOLEAN |

The result is a typed relation exposing record members as named columns. The framing names are `newline_delimited` for one document per line, `array` for a top-level record array, `unstructured` for consecutive documents, and `auto` for detected framing.

`sample_size=-1` selects whole-file inspection. `map_inference_threshold=-1` disables the object-size map-inference threshold; `field_appearance_threshold=0` disables the sparse-field map-inference threshold.

## `read_parquet`

SQL table call: `read_parquet(source [, option=value, ...])`. `source` is a VARCHAR file path or glob pattern, or a LIST of paths.

| Named argument | SQL input |
|---|---|
| union_by_name | BOOLEAN |
| filename | BOOLEAN |
| file_row_number | BOOLEAN |
| hive_partitioning | BOOLEAN |

The result is a typed SQL relation with the file field names. Provenance columns are `filename` (VARCHAR path text) and `file_row_number` (integer zero-based row position within the file). Hive directory keys appear as relation column names.

## `regexp_extract`

SQL call form: `regexp_extract(text, pattern) or regexp_extract(text, pattern, group)`.

Result: A VARCHAR value; group is an integer.

## `regexp_full_match`

SQL call form: `regexp_full_match(text, pattern)`.

Result: A BOOLEAN value.

## `regexp_matches`

SQL call form: `regexp_matches(text, pattern) or regexp_matches(text, pattern, options)`.

Result: A BOOLEAN value; options is VARCHAR text.

The option string `i` selects case-insensitive matching.

## `regexp_replace`

SQL call form: `regexp_replace(text, pattern, replacement) or regexp_replace(text, pattern, replacement, options)`.

Result: A VARCHAR value.

The option string `g` selects global replacement.

## `regexp_split_to_array`

SQL call form: `regexp_split_to_array(text, pattern)`.

Result: A LIST of VARCHAR values.

## `reject_errors`

SQL relation `reject_errors` exposes `scan_id` and `file_id` join identifiers, `line` as the one-based source-record line number, and `error_type` as a category label. The labels are `CAST`, `TOO MANY COLUMNS`, and `MISSING COLUMNS`.

## `reject_scans`

SQL relation `reject_scans` exposes `scan_id` and `file_id` join identifiers and `file_path` as source-path text.

## `replace`

SQL call form: `replace(text, search, replacement)`.

Result: A VARCHAR value.

## `RESET`

```sql
RESET [GLOBAL|SESSION] setting
RESET VARIABLE name
```

## `ROLLBACK`

SQL forms (`[]` denotes an optional part):

```sql
ROLLBACK
```

## `round`

SQL call form: `round(number, precision)`.

Result: A numeric SQL value; precision is an integer.

## `round_even`

SQL call form: `round_even(number, precision)`.

Result: A numeric SQL value; precision is an integer.

## `row_number`

SQL call form: `row_number() OVER window`.

Result: An integer SQL value per row.

## `rtrim`

SQL call form: `rtrim(text)`.

Result: A VARCHAR value.

## `schema.sql`

The file `schema.sql` is located directly within the directory supplied to EXPORT DATABASE or IMPORT DATABASE. It is UTF-8 SQL text containing object-definition statements.

## `SELECT`

```sql
SELECT [DISTINCT] projection [, ...]
[FROM relation [, ...]]
[WHERE predicate]
[GROUP BY grouping]
[HAVING predicate]
[WINDOW name AS (window_specification) [, ...]]
[QUALIFY predicate]
[ORDER BY expression [ASC|DESC] [NULLS FIRST|NULLS LAST] [, ...] | ORDER BY ALL]
[LIMIT expression] [OFFSET expression]
```

Projections accept `expression AS name`, `*`, `alias.*`, `* EXCLUDE(names) REPLACE(expression AS name, ...) RENAME(name AS name, ...)`, and `COLUMNS('pattern')`. Sources include named relations, `(query) alias(columns)`, `(VALUES (expression, ...), ...) alias(columns)`, and table-function calls with positional arguments or `name := expression` / `name=expression`. Result descriptions expose the projected column names in projection order.

Join syntax includes `INNER JOIN`, `LEFT JOIN`, `RIGHT JOIN`, `FULL JOIN`, `SEMI JOIN`, `ANTI JOIN`, `ASOF JOIN`, `ASOF LEFT JOIN`, `CROSS JOIN`, `NATURAL JOIN`, `POSITIONAL JOIN`, `ON predicate`, `USING(names)`, and `LATERAL` sources.

Queries combine with `UNION`, `UNION ALL`, `UNION BY NAME`, `UNION ALL BY NAME`, `INTERSECT`, `INTERSECT ALL`, `EXCEPT`, and `EXCEPT ALL`. Common-table syntax is `WITH [RECURSIVE] name(columns) [USING KEY(key_or_aggregate, ...)] AS (query) [, ...] query`. A keyed recursive query can refer to its accumulated relation as `recurring.name`; key aggregate entries use `aggregate(column)` with optional `AS name`.

Grouping forms include expression lists, `GROUPING SETS ((expressions), ..., ())`, `ROLLUP(expressions)`, `CUBE(expressions)`, and `GROUP BY ALL`. Aggregate calls accept `DISTINCT`, an argument-local `ORDER BY`, and a trailing `FILTER (WHERE predicate)`.

Window calls use `OVER name` or `OVER ([PARTITION BY expressions] [ORDER BY ordering] [frame])`. Frames use `ROWS`, `RANGE`, or `GROUPS`, followed by `BETWEEN bound AND bound`; a bound is `UNBOUNDED PRECEDING`, `UNBOUNDED FOLLOWING`, `CURRENT ROW`, or `expression PRECEDING|FOLLOWING`. Exclusion syntax is `EXCLUDE CURRENT ROW`, `EXCLUDE GROUP`, or `EXCLUDE TIES`. Navigation call arguments accept `IGNORE NULLS`.

Sampling syntax is `USING SAMPLE reservoir(count ROWS)` or `USING SAMPLE bernoulli(percentage PERCENT)`. Table-function calls accept `WITH ORDINALITY` before a relation alias and its column aliases.

## `SET`

```sql
SET [GLOBAL|SESSION] setting=expression
SET VARIABLE name=expression
```

Setting names and SQL input types:

| Name | Input type |
|---|---|
| TimeZone | VARCHAR |
| default_order | VARCHAR |
| default_null_order | VARCHAR |
| enable_view_dependencies | BOOLEAN |
| integer_division | BOOLEAN |
| error_on_division_by_zero | BOOLEAN |
| ieee_floating_point_ops | BOOLEAN |
| max_execution_time | BIGINT |
| enable_external_access | BOOLEAN |
| allowed_paths | VARCHAR[] |
| allowed_directories | VARCHAR[] |
| lock_configuration | BOOLEAN |
| allowed_configs | VARCHAR[] |
| allow_unsigned_extensions | BOOLEAN |
| schema | VARCHAR |
| search_path | VARCHAR |
| errors_as_json | BOOLEAN |
| immediate_transaction_mode | BOOLEAN |
| threads | BIGINT |
| extension_directory | VARCHAR |
| extension_repository_directory | VARCHAR |
| allow_extension_repositories | VARCHAR |

The C configuration interface supplies setting names and values as strings. `access_mode` is a C configuration name with textual modes `READ_ONLY` and `READ_WRITE`. Directory-valued settings carry filesystem path text. SQL variable references use `$name`, `$"quoted_name"`, or a quoted identifier in an assignment. Prepared SQL also accepts `$number` and `?` parameters.

Text setting forms:

| Setting | Text labels |
|---|---|
| `default_order` | `ASC` or `ASCENDING`; `DESC` or `DESCENDING` |
| `default_null_order` | `NULLS_FIRST`, `NULLS_LAST`, `SQLITE` (first ascending, last descending), `POSTGRES` (last ascending, first descending) |
| `allow_extension_repositories` | `allowed` names the repository-enabled mode |

`immediate_transaction_mode=true` selects begin-time snapshots. Configuration allowance lists contain setting-name strings or path strings as appropriate.

## `setval`

SQL call form: `setval(sequence_name, value) or setval(sequence_name, value, is_called)`.

Result: A BIGINT value; sequence_name is VARCHAR, value is BIGINT, and is_called is BOOLEAN.

## `sha1`

SQL call form: `sha1(text)`.

Result: A lowercase hexadecimal VARCHAR digest.

## `sha256`

SQL call form: `sha256(text)`.

Result: A lowercase hexadecimal VARCHAR digest.

## `sign`

SQL call form: `sign(number)`.

Result: A numeric SQL value.

## `sin`

SQL call form: `sin(number)`.

Result: A floating SQL value.

## `SQL`

SQL statements are UTF-8 text, separated by `;`. Object names use unqualified identifiers or dot-qualified schema and database identifiers. Double quotes enclose an identifier; single quotes enclose a text literal, with a doubled single quote representing a quote within the literal.

Expression syntax includes numeric, text, `true`, `false`, and `NULL` literals; typed literals `type 'text'`; `CAST(expression AS type)`, `TRY_CAST(expression AS type)`, and `expression::type`; `+`, `-`, `*`, `/`, `//`, `%`, `||`; `=`, `<>`, `<`, `>`, `<=`, `>=`; `AND`, `OR`, `NOT`; `IS NULL`, `IS NOT NULL`, `IS DISTINCT FROM`, `IS NOT DISTINCT FROM`; `CASE [expression] WHEN expression THEN expression ... [ELSE expression] END`; `LIKE` and `ILIKE` with optional `ESCAPE`; `IN`, `NOT IN`, `EXISTS`, and parenthesized subqueries. Text collation is written `expression COLLATE collation`, using the names `nocase`, `noaccent`, `nocase.noaccent`, and `nfc`.

Type syntax includes `BOOLEAN`, `TINYINT`, `SMALLINT`, `INTEGER`, `BIGINT`, `HUGEINT`, `UTINYINT`, `USMALLINT`, `UINTEGER`, `UBIGINT`, `UHUGEINT`, `BIGNUM`, `FLOAT`, `DOUBLE`, `DECIMAL`, `DECIMAL(precision)`, `DECIMAL(precision,scale)`, `VARCHAR`, `BLOB`, `BIT`, `DATE`, `TIME`, `TIME WITH TIME ZONE`, `TIMESTAMP`, `TIMESTAMP_S`, `TIMESTAMP_MS`, `TIMESTAMP_NS`, `TIMESTAMP WITH TIME ZONE`, `TIMESTAMPTZ`, `INTERVAL`, `UUID`, `VARIANT`, `GEOMETRY`, and `GEOMETRY('crs')`, as well as user-declared qualified type names.

Nested syntax includes `[expression, ...]`, `type[]`, `type[length]`, `STRUCT(field type, ...)`, `MAP(key_type,value_type)`, `UNION(member type, ...)`, and `{'field':expression, ...}`. Element access is `expression[index]`; named field access is `expression.field`. GEOMETRY ordinates are exposed as `.x`, `.y`, `.z`, `.m`, each a nullable DOUBLE. SQL VARIANT-to-VARCHAR results for nested integer lists and structs use literal text with brackets for lists, braces for named fields, quoted field names, and decimal integer atoms, readable as Python literal syntax.

SQL JSON values are carried as UTF-8 JSON text. Lists and arrays expose element types and ordered entries; structs expose named fields; maps expose key/value entries; unions expose a tag and named members. SQL nullness is carried separately by validity, including for a null of any of these logical types.

Wildcard tokens are `%` for a character sequence and `_` for one character. A literal `ESCAPE 'character'` supplies the escape token.

## `sqrt`

SQL call form: `sqrt(number)`.

Result: A floating SQL value.

## `ST_AsText`

SQL call form: `ST_AsText(geometry)`.

Result: VARCHAR in Well-Known Text (WKT) geometry syntax.

## `ST_AsWKB`

SQL call form: `ST_AsWKB(geometry)`.

Result: BLOB containing Well-Known Binary (WKB): a byte-order marker, geometry type, and coordinate payload, including dimensional type information.

## `ST_CRS`

SQL call form: `ST_CRS(geometry)`.

Result: A nullable VARCHAR coordinate-reference-system identifier.

## `ST_GeomFromWKB`

SQL call form: `ST_GeomFromWKB(blob)`.

Result: A GEOMETRY value; the input is Well-Known Binary (WKB).

## `ST_SetCRS`

SQL call form: `ST_SetCRS(geometry, crs)`.

Result: A GEOMETRY value; crs is VARCHAR text.

## `stddev_pop`

SQL call form: `stddev_pop(number)`.

Result: A nullable floating scalar per group.

## `stddev_samp`

SQL call form: `stddev_samp(number)`.

Result: A nullable floating scalar per group.

## `string_agg`

SQL call form: `string_agg(expression, separator [ORDER BY ordering])`.

Result: A nullable VARCHAR scalar per group.

## `string_split`

SQL call form: `string_split(text, separator)`.

Result: A LIST of VARCHAR values.

## `struct_update`

SQL call form: `struct_update(struct, field := expression, ...)`.

Result: A STRUCT value whose field names are described by the result's logical type.

## `substring`

SQL call form: `substring(text, start) or substring(text, start, length)`.

Result: A VARCHAR value; positions and length are integer arguments.

## `sum`

SQL call form: `sum(expression)`.

Result: A nullable numeric scalar per group or window row.

## `SUMMARIZE`

SQL forms: `SUMMARIZE table` and `SUMMARIZE query`. The result has one metadata row per selected column. Fields are `column_name` (VARCHAR identifier), `count` (integer row population), `min` and `max` (VARCHAR value text or SQL null), and `null_percentage` (numeric percentage).

## `tan`

SQL call form: `tan(number)`.

Result: A floating SQL value.

## `timezone`

SQL call form: `timezone(zone, temporal)`.

Result: A TIMESTAMP or TIMESTAMP WITH TIME ZONE value; zone is a VARCHAR zone identifier.

## `to_json`

SQL call form: `to_json(value)`.

Result: A nullable JSON value.

## `trim`

SQL call form: `trim(text)`.

Result: A VARCHAR value.

## `trunc`

SQL call form: `trunc(number)`.

Result: A numeric SQL value.

## `TRUNCATE`

SQL forms (`[]` denotes an optional part):

```sql
TRUNCATE table
```

## `typeof`

SQL call form: `typeof(expression)`.

Result: VARCHAR containing the SQL type declaration.

## `unhex`

SQL call form: `unhex(text)`.

Result: A BLOB value.

## `union_extract`

SQL call form: `union_extract(union, member)`.

Result: A nullable SQL value; member is VARCHAR text.

## `union_tag`

SQL call form: `union_tag(union)`.

Result: An ENUM value naming the active member.

## `union_value`

SQL call form: `union_value(member := expression)`.

Result: A UNION value with a named member.

## `unnest`

SQL forms: `unnest(expression)`, `unnest(expression, recursive := boolean)`, and `unnest(expression, max_depth := integer)`. The call appears in a SELECT projection or as a table source. LIST expansion exposes element values; STRUCT expansion exposes named fields as columns. `WITH ORDINALITY` and table/column aliases can follow a table-source call.

## `UNPIVOT`

SQL forms:

```sql
SELECT projection FROM relation
UNPIVOT [INCLUDE NULLS] (value_name FOR source_name IN (columns))

SELECT projection FROM relation
UNPIVOT [INCLUDE NULLS]
((value_names) FOR source_name IN ((column_group) AS label, ...))
```

The declared source-name column carries VARCHAR labels; the declared value-name columns carry typed SQL values. Columns outside the selected input groups retain their original names.

## `UPDATE`

SQL forms (`[]` denotes an optional part):

```sql
UPDATE table SET column=expression [, ...] [FROM relation] [WHERE predicate] [RETURNING projection]
```

## `upper`

SQL call form: `upper(text)`.

Result: A VARCHAR value.

## `USE`

SQL forms (`[]` denotes an optional part):

```sql
USE database[.schema]
```

## `var_pop`

SQL call form: `var_pop(number)`.

Result: A nullable floating scalar per group.

## `var_samp`

SQL call form: `var_samp(number)`.

Result: A nullable floating scalar per group.

## `velndb_time_struct`

C field order and types:

```c
struct velndb_time_struct {
    int8_t hour;
    int8_t min;
    int8_t sec;
    int32_t micros;
};
```

The fields carry hours, minutes, seconds, and fractional microseconds.

## `velndb_time_tz`

C field order and types:

```c
struct velndb_time_tz {
    uint64_t bits;
};
```

This is the by-value TIME_TZ vector entry supplied to velndb_from_time_tz.

## `velndb_time_tz_struct`

C field order and types:

```c
struct velndb_time_tz_struct {
    velndb_time_struct time;
    int32_t offset;
};
```

The fields carry the decomposed civil time and its UTC offset in seconds.

## `_failure_forms`

SQL failure forms use failure status `VelnDBError` and nonempty diagnostic text. With `errors_as_json=true`, `exception_type` carries these labels:

| Failure form | Category label |
|---|---|
| Malformed SQL | `Parser` |
| Missing relation, schema, named type, sequence, view, macro, function, or qualified database reference; existing schema/table/index name | `Catalog` |
| Missing or ambiguous column; incompatible operand or function signature; unresolved struct field or union member | `Binder` |
| Malformed or out-of-range value conversion, incompatible fixed-array length, invalid enum value | `Conversion` |
| Fixed-width arithmetic overflow or unrepresentable integer quotient; decimal arithmetic range or scale overflow; disabled exceptional square root or logarithm | `Out of Range` |
| Invalid decimal declaration | `Binder` |
| Disabled zero-divisor arithmetic, malformed regular expression, invalid map, variant text nesting refusal, malformed or too-deep geometry | `Invalid Input` |
| Trailing wildcard escape | `Syntax` |
| Invalid collation name | `Catalog` |
| Collation on a non-text column; zero sequence increment, inverted sequence bounds, or invalid sequence start | `Parser` |
| Exhausted, uninitialized, or out-of-bounds assigned sequence | `Sequence` |
| Nonempty noncascading schema drop; protected view dependency conflict | `Dependency` |
| Negative limit/offset; zero range step; invalid aggregate projection; invalid quantile fraction | `Binder` |
| Missing recursive source | `Catalog` |
| Incompatible recursive value or incompatible positional set-combination value | `Conversion` |
| Incompatible set-combination column count | `Binder` |
| Multiple-row scalar subquery or variable assignment | `Invalid Input` |
| Invalid window frame boundary or unknown named window | `Parser` |
| Incompatible window distance/type, nested window, or window in a preceding row filter; invalid fill arguments | `Binder` |
| Nonpositive window bucket count | `Invalid Input` |
| Invalid sampling bounds | `Parser` |
| Reversed row-pattern repetition bounds | `Parser` |
| Invalid row-pattern definitions, measure names, subsets or predicates; incompatible exclusion/output choice | `Binder` |
| Row-pattern resumption that cannot advance or has no target occurrence | `Invalid Input` |
| Invalid macro argument binding | `Binder` |
| Insertion into a view | `Catalog` |
| Update or deletion targeting a view; invalid write column or width; direct generated-column write | `Binder` |
| Failed column-type conversion | `Conversion` |
| Removal of an indexed or constrained column | `Catalog` |
| Invalid check-constraint references or aggregates | `Binder` |
| Subquery in a check constraint | `Parser` |
| Immediate non-null, check, primary-key, unique-key, index or foreign-key integrity violation | `Constraint` |
| Ineligible foreign-key target or mismatched logical key types | `Binder` |
| Mismatched foreign-key column counts | `Parser` |
| Ineligible conflict target, absent eligible key, or invalid omitted conflict target | `Binder` |
| Repeated modifying merge action on a target row | `Invalid Input` |
| Before trigger with transition relation, row trigger with transition relation, or row body without a corresponding row reference | `Binder` |
| Unsupported trigger event/timing/body, generated-column combination, mixed granularity, returning combination, recursion or cascading | `Not implemented` |
| Conflict-update insertion with inserted-row transition relation | `Not implemented` |
| Invalid transaction boundary, write conflict, aborted-transaction operation, read-only transaction persistent write, deferred-key commit refusal, or multi-database persistent write conflict | `TransactionContext` |
| Invalid checkpoint transaction | `TransactionContext` |
| Read-only database persistent write | `Invalid Input` |
| Duplicate attachment name or detaching the selected default database | `Binder` |
| Missing read-only attachment | `IO` |
| Missing or identical database-copy endpoint | `Binder` |
| Conflicting destination object in database copying | `Catalog` |
| Read-only database-copy destination | `Invalid Input` |
| Invalid CSV option, malformed CSV quoting, or inconsistent CSV row width | `Invalid Input` |
| CSV field conversion | `Conversion` |
| Missing/inaccessible file input or unwritable export destination | `IO` |
| Invalid Parquet codec or compression-level option | `Binder` |
| Incompatible Parquet fields or imported table-data values | `Conversion` |
| Malformed Parquet input | `Invalid Input` |
| Malformed JSON conversion | `Conversion` |
| Malformed constant JSON path | `Binder` |
| Unsupported varying wildcard path, strict JSON transformation failure, inconsistent JSON framing or malformed JSON records | `Invalid Input` |
| Missing declared JSON schema with inference disabled | `Binder` |
| Missing extension binary or extension authentication failure | `IO` |
| Incompatible extension version or platform | `Invalid Input` |
| Caller-reported scalar, aggregate or table-computation error | `Invalid Input` |
| External data permission violation | `Permission` |
| Forbidden re-enabling of external access | `Invalid Input` |

Configuration, pivot, unpivot, prepared-binding, append and opening failures expose their respective operation's failure status and diagnostic text. An Arrow conversion failure returns a non-NULL owning error-data handle; its error flag is true and its message is nonempty. Cancellation and execution-allowance interruption use numeric error type 29; live-stream connection conflicts use numeric error type 44. Autocommit deferred-key finalization failures expose numeric error type 10 through the result-type accessor.

## `velndb_vector_ensure_validity_writable`

```c
void velndb_vector_ensure_validity_writable(velndb_vector vector);
```

The argument is an output vector; afterward its validity accessor returns writable validity words.

## `velndb_validity_set_row_validity`

```c
void velndb_validity_set_row_validity(uint64_t *validity, idx_t row, bool valid);
```

`validity` points to writable validity words, `row` is zero-based, and `valid` supplies that row's non-null indicator.

## `velndb_vector_size`

```c
idx_t velndb_vector_size(void);
```

Returns the capacity in rows of data-chunk vectors.
