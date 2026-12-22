# Interface Contract

Run the executables from the product root: `build/velnora` and `build/velnora2redis`. The database is addressed using the configured TCP host and port, Unix-domain socket path, or TLS host and port. Command results travel on that connection. Process startup diagnostics travel on stderr; operational logs can be directed to stdout with the logging setting.

Requests use RESP arrays of bulk strings: `*<argument-count>\r\n`, then `$<byte-length>\r\n<argument-bytes>\r\n` for each argument, including the command name. Command syntax below lists those arguments in sequence; angle brackets denote caller-supplied values, square brackets optional syntax, and an ellipsis repetition. Numeric request arguments are ASCII decimal text, ordinary text is UTF-8, and data arguments can be arbitrary bytes.

Reply framing is `+<status>\r\n` for simple strings, `$<byte-length>\r\n<bytes>\r\n` for bulk strings, `:<integer>\r\n` for integers, and `*<element-count>\r\n` followed by nested replies for arrays. Nulls use `$-1\r\n` or `*-1\r\n`. A numeric double frame is `,<number>\r\n`. A RESP3 map is `%<pair-count>\r\n` followed by key/value replies. Numeric bulk strings carry ASCII numbers, including non-finite numeric spellings where a numeric result requires them. Array and record notation on these pages describes RESP elements, not a JSON envelope.

An integer indicator uses `1` for true and `0` for false. Command-specific outcome codes are described with their replies.

A failure reply is `-<code> <diagnostic>\r\n`. The fixed first token is the error code; the remaining text is a diagnostic. `ERR` denotes a request or execution failure, `NOAUTH` authentication required, `NOPROTO` unsupported protocol, `NOSCRIPT` an unavailable script identity, `BUSYGROUP` an existing consumer group, `NOGROUP` an unavailable consumer group, `EXECABORT` an aborted queued transaction, `READONLY` a replica write refusal, `CROSSSLOT` a request spanning slots, and `CLUSTERDOWN` unavailable cluster service. A routing reply has the distinct form `-MOVED <decimal-slot> <host>:<decimal-port>\r\n`.

Connection closure is observable as EOF or a reset. TLS refusals are observable as an SSL alert, EOF, reset, or broken connection during handshake or application I/O. The TLS client-certificate request carrier is handshake message type `13` within TLS record content type `22`. Session termination and process termination have distinct carriers: closing one connection ends that connection; foreground process completion supplies an exit status. Both foreground executables handle SIGTERM by completing a clean shutdown and returning process exit status `0`. A requested server shutdown also returns process exit status `0`. Server configuration startup failure returns exit status `1` and a nonempty stderr diagnostic.

## `APPEND`

### Request

```text
APPEND <key> <bytes>
```

### Reply

Integer resulting byte length.

## `ARGV`

`ARGV` is the one-based Lua array of argument strings supplied after the declared keys in a script invocation.

## `AUTH`

### Request

```text
AUTH <credential>
```

### Reply

Simple string `OK`; authentication failure uses error code `ERR`.

## `BF.ADD`

### Request

```text
BF.ADD <key> <item>
```

### Reply

Integer admitted indicator (`1` or `0`), or error `ERR`.

## `BF.EXISTS`

### Request

```text
BF.EXISTS <key> <item>
```

### Reply

Integer membership indicator (`1` or `0`).

## `BF.INFO`

### Request

```text
BF.INFO <key>
```

### Reply

Alternating field/value array. Read fields are `Capacity` (integer capacity) and `Number of items inserted` (integer admitted-item count).

## `BF.INSERT`

### Request

```text
BF.INSERT <key> [CAPACITY <capacity>] [ERROR <probability>] [NOCREATE] ITEMS <item> [<item> ...]
```

### Reply

Array of integer admitted indicators in argument order, or error `ERR`.

## `BF.MADD`

### Request

```text
BF.MADD <key> <item> [<item> ...]
```

### Reply

Array of integer admitted indicators in argument order.

## `BF.MEXISTS`

### Request

```text
BF.MEXISTS <key> <item> [<item> ...]
```

### Reply

Array of integer membership indicators in argument order.

## `BF.RESERVE`

### Request

```text
BF.RESERVE <key> <error-probability> <capacity> [EXPANSION <factor>|NONSCALING]
```

### Reply

Simple string `OK`, or error `ERR`.

## `BGSAVE`

### Request

```text
BGSAVE
```

### Reply

Simple string `OK`; refusal uses `ERR`.

## `BITCOUNT`

### Request

```text
BITCOUNT <key> [<start> <end> [BIT]]
```

### Reply

Integer set-bit count.

## `BITFIELD`

### Request

```text
BITFIELD <key> [GET <encoding> <offset>|SET <encoding> <offset> <value>|INCRBY <encoding> <offset> <increment>|OVERFLOW SAT|FAIL ...]
```

### Reply

An encoding is `i<width>` or `u<width>`. Reply is an array of integers or null for failed fields, one element per field operation. Refusal uses `ERR`.

Overflow selectors: `SAT` names saturation and `FAIL` names an unchanged field with a null result.

## `BITFIELD_RO`

### Request

```text
BITFIELD_RO <key> GET <encoding> <offset> [GET <encoding> <offset> ...]
```

### Reply

An encoding is `i<width>` or `u<width>`. Reply is an integer array, or error `ERR`.

## `BITOP`

### Request

```text
BITOP AND|OR|XOR|NOT <destination> <source> [<source> ...]
```

### Reply

Integer result length in bytes.

## `BITPOS`

### Request

```text
BITPOS <key> <bit> [<start> [<end>]]
```

### Reply

Integer bit position; `-1` denotes no matching position.

## `BLMOVE`

### Request

```text
BLMOVE <source> <destination> LEFT|RIGHT LEFT|RIGHT <timeout-seconds>
```

### Reply

Bulk-string moved element or null.

## `BLMPOP`

### Request

```text
BLMPOP <timeout-seconds> <numkeys> <key> [<key> ...] LEFT|RIGHT [COUNT <count>]
```

### Reply

`[<source-key>, [<element>, ...]]` with bulk strings, or null.

## `BLPOP`

### Request

```text
BLPOP <key> [<key> ...] <timeout-seconds>
```

### Reply

`[<source-key>, <element>]` with bulk strings, or null. The timeout argument is numeric text.

## `BRPOP`

### Request

```text
BRPOP <key> [<key> ...] <timeout-seconds>
```

### Reply

`[<source-key>, <element>]` with bulk strings, or null. The timeout argument is numeric text.

## `BZPOPMAX`

### Request

```text
BZPOPMAX <key> [<key> ...] <timeout-seconds>
```

### Reply

`[<source-key>, <member>, <score>]`: bulk-string key and member, numeric bulk-string score; or null.

## `BZPOPMIN`

### Request

```text
BZPOPMIN <key> [<key> ...] <timeout-seconds>
```

### Reply

`[<source-key>, <member>, <score>]`: bulk-string key and member, numeric bulk-string score; or null.

## `CAD`

### Request

```text
CAD <key> <expected-value>
```

### Reply

Integer outcome code: `1` applied, `0` comparison mismatch, `-1` missing key.

## `CAS`

### Request

```text
CAS <key> <expected-value> <replacement> [PX <milliseconds>]
```

### Reply

Integer outcome code: `1` applied, `0` comparison mismatch, `-1` missing key.

## `CF.ADD`

### Request

```text
CF.ADD <key> <item>
```

### Reply

Integer success indicator, or error `ERR`.

## `CF.DEL`

### Request

```text
CF.DEL <key> <item>
```

### Reply

Integer deletion indicator, or error `ERR`.

## `CF.EXISTS`

### Request

```text
CF.EXISTS <key> <item>
```

### Reply

Integer membership indicator (`1` or `0`).

## `CF.MEXISTS`

### Request

```text
CF.MEXISTS <key> <item> [<item> ...]
```

### Reply

Array of integer membership indicators in argument order.

## `CF.RESERVE`

### Request

```text
CF.RESERVE <key> <capacity> [EXPANSION <factor>]
```

### Reply

Simple string `OK`, or error `ERR`.

## `CLIENT`

### Request

```text
CLIENT ID
CLIENT GETNAME
CLIENT SETNAME <name>
CLIENT LIST
CLIENT KILL ID <identity>
CLIENT PAUSE <milliseconds> WRITE|ALL
CLIENT UNPAUSE
```

### Reply

`ID` returns an integer identity, `GETNAME` a bulk-string name. `SETNAME`, `PAUSE`, and `UNPAUSE` return simple string `OK`. `KILL` returns an integer affected-client count. `LIST` returns bulk text of newline-separated records with whitespace-separated `<name>=<value>` fields. Fields read are `id` (decimal identity), `name` (client name), `cmd` (last-command token), and `obuf` (decimal pending-output bytes).

## `CLUSTER`

### Request

```text
CLUSTER INFO
CLUSTER NODES
CLUSTER SLOTS
CLUSTER KEYSLOT <key>
CLUSTER IMPORT <slot> <state-number>
CLUSTER RESET HARD
```

### Reply

`INFO` returns bulk text of `<field>:<value>` lines. Fields read are `cluster_state` (status label `ok`), `cluster_slots_assigned` and `cluster_known_nodes` (decimal counts), `migrating_state` (labels `start` or `success`), and `import_state` (labels `start` or `error`). `NODES` returns bulk text of newline-separated records whose first four whitespace-separated fields are node ID, endpoint, comma-separated role flags, and primary node ID; role flags include `master` and `slave`. `SLOTS` returns rows `[<integer-first-slot>, <integer-last-slot>, [<host>, <integer-port>, <node-id>], ...]`, with a primary endpoint followed by replica endpoints. Hosts and IDs are bulk strings. `KEYSLOT` returns an integer slot. `IMPORT` and `RESET` return simple string `OK`. Refusal uses `ERR` or `CLUSTERDOWN`.

The `IMPORT` state selectors are `0` for beginning an import and `2` for reporting import failure.

## `CLUSTERX`

### Request

```text
CLUSTERX SETNODEID <node-id>
CLUSTERX SETNODES <topology> <version> [FORCE]
CLUSTERX VERSION
CLUSTERX SETSLOT <slot> NODE <node-id> <version>
CLUSTERX MIGRATE <slot> <destination-id> [SYNC <timeout-seconds>]
```

### Reply

Topology text consists of newline-separated `<id> <host> <port> master - <slot-or-range> ...` or `<id> <host> <port> slave <primary-id>` records. A slot range is `<first>-<last>`. `VERSION` returns decimal bulk-string version text. Mutation requests return simple string `OK`; refusal uses `ERR`.

## `COMMAND`

### Request

```text
COMMAND
COMMAND COUNT
COMMAND INFO <name> [<name> ...]
COMMAND GETKEYS <operation> <argument> ...
```

### Reply

Enumeration returns an array of command records; `INFO` returns records or nulls in argument order. Each record is `[<lowercase-name>, <integer-arity>, <flags>, <integer-first-key>, <integer-last-key>, <integer-key-step>]`. The arity counts the command name: a positive value is the exact count and a negative value denotes the minimum count by its magnitude. First and last key positions are indexed from the first argument after the command name; a negative last position counts back from the argument end. The step gives the spacing between key arguments. The no-key locations are `[0, 0, 0]`. `COUNT` returns the integer record count. `GETKEYS` returns a bulk-string key array; refusal uses `ERR`.

## `COMPACT`

### Request

```text
COMPACT
```

### Reply

Simple string `OK`.

## `CONFIG`

### Request

```text
CONFIG GET <name>
CONFIG SET <name> <value>
CONFIG REWRITE
```

### Reply

`GET` returns `[<name>, <effective-value>]`, both bulk strings. `SET` and `REWRITE` return simple string `OK`; failures use `ERR`. The output-limit value consists of whitespace-separated `<class> <hard-bytes> <soft-bytes> <soft-seconds>` records with the names `normal`, `slave`, and `pubsub`.

## `COPY`

### Request

```text
COPY <source> <destination> [REPLACE]
```

### Reply

Integer applied indicator (`1` or `0`); refusal uses `ERR`.

## `DBSIZE`

### Request

```text
DBSIZE SCAN
```

### Reply

Simple string `OK`.

## `DECR`

### Request

```text
DECR <key>
```

### Reply

Integer numeric result, or error `ERR`.

## `DECRBY`

### Request

```text
DECRBY <key> <amount>
```

### Reply

Integer numeric result, or error `ERR`.

## `DEL`

### Request

```text
DEL <key> [<key> ...]
```

### Reply

Integer count of removed keys.

## `DELEX`

### Request

```text
DELEX <key> IFEQ|IFNE|IFDEQ|IFDNE <comparison>
```

### Reply

Integer deletion indicator (`1` or `0`).

## `DIGEST`

### Request

```text
DIGEST <key>
```

### Reply

Bulk-string content identity or null. The identity is passed as bytes to digest comparison arguments.

## `DISCARD`

### Request

```text
DISCARD
```

### Reply

Simple string `OK`, or error `ERR`.

## `DISK`

### Request

```text
DISK USAGE <key>
```

### Reply

Integer byte usage or null.

## `DUMP`

### Request

```text
DUMP <key>
```

### Reply

Opaque serialized payload as a bulk string, or null.

## `ECHO`

### Request

```text
ECHO <payload>
```

### Reply

Bulk string containing the payload bytes.

## `EVAL`

### Request

```text
EVAL <source> <numkeys> [<key> ...] [<argument> ...]
```

### Reply

Reply carries the Lua result as an integer, bulk string, null, or nested array. Lua true is integer `1`, false is null. A returned database status retains its status string. Execution refusal uses `ERR`.

## `EVALSHA`

### Request

```text
EVALSHA <digest> <numkeys> [<key> ...] [<argument> ...]
```

### Reply

Reply carries the Lua result as an integer, bulk string, null, or nested array. Lua true is integer `1`, false is null. A returned database status retains its status string. Execution refusal uses `ERR`; unavailable script identity uses `NOSCRIPT`.

## `EVALSHA_RO`

### Request

```text
EVALSHA_RO <digest> <numkeys> [<key> ...] [<argument> ...]
```

### Reply

Reply carries the Lua result as an integer, bulk string, null, or nested array. Lua true is integer `1`, false is null. A returned database status retains its status string. Execution refusal uses `ERR`; unavailable script identity uses `NOSCRIPT`.

## `EVAL_RO`

### Request

```text
EVAL_RO <source> <numkeys> [<key> ...] [<argument> ...]
```

### Reply

Reply carries the Lua result as an integer, bulk string, null, or nested array. Lua true is integer `1`, false is null. A returned database status retains its status string. Execution refusal uses `ERR`.

## `EXEC`

### Request

```text
EXEC
```

### Reply

Array of operation replies, including nested error frames where an operation fails; null is the watch-conflict carrier. Transaction-abort failures use `EXECABORT`, and invalid transaction state uses `ERR`. A successfully queued operation is acknowledged before execution with simple string `QUEUED`.

## `EXISTS`

### Request

```text
EXISTS <key> [<key> ...]
```

### Reply

Integer count of existing requested keys.

## `EXPIRE`

### Request

```text
EXPIRE <key> <time>
```

### Reply

The time argument is decimal seconds. Reply: integer change indicator, `1` for applied and `0` for no change; refusal uses `ERR`.

## `EXPIREAT`

### Request

```text
EXPIREAT <key> <time>
```

### Reply

The time argument is decimal seconds. Reply: integer change indicator, `1` for applied and `0` for no change; refusal uses `ERR`.

## `EXPIRETIME`

### Request

```text
EXPIRETIME <key>
```

### Reply

Integer absolute Unix deadline in seconds, or sentinel `-1` for a persistent key and `-2` for a missing key.

## `FCALL`

### Request

```text
FCALL <function-name> <numkeys> [<key> ...] [<argument> ...]
```

### Reply

Reply carries the Lua result as an integer, bulk string, null, or nested array. Lua true is integer `1`, false is null. A returned database status retains its status string. Execution refusal uses `ERR`.

## `FCALL_RO`

### Request

```text
FCALL_RO <function-name> <numkeys> [<key> ...] [<argument> ...]
```

### Reply

Reply carries the Lua result as an integer, bulk string, null, or nested array. Lua true is integer `1`, false is null. A returned database status retains its status string. Execution refusal uses `ERR`.

## `FLUSHALL`

### Request

```text
FLUSHALL
```

### Reply

Simple string `OK`.

## `FLUSHBACKUP`

### Request

```text
FLUSHBACKUP
```

### Reply

Simple string `OK`; refusal uses `ERR`.

## `FLUSHBLOCKCACHE`

### Request

```text
FLUSHBLOCKCACHE
```

### Reply

Simple string `OK`.

## `FLUSHDB`

### Request

```text
FLUSHDB
```

### Reply

Simple string `OK`.

## `FLUSHMEMTABLE`

### Request

```text
FLUSHMEMTABLE
```

### Reply

Simple string `OK`.

## `FT.CREATE`

### Request

```text
FT.CREATE <index> [ON HASH|JSON] [PREFIX <count> <prefix> ...] SCHEMA <field> <definition> [<field> <definition> ...]
```

### Reply

Simple string `OK`, or error `ERR`. Field definitions use `TAG [SEPARATOR <character>] [CASESENSITIVE]`, `NUMERIC`, or `VECTOR HNSW <attribute-token-count> TYPE <type> DIM <dimension> DISTANCE_METRIC <metric> [EPSILON <relative-tolerance>]`. The vector component type spelling is `FLOAT64`; metric tokens are `L2`, `COSINE`, and `IP`.

## `FT.DROPINDEX`

### Request

```text
FT.DROPINDEX <index>
```

### Reply

Simple string `OK`, or error `ERR`.

## `FT.INFO`

### Request

```text
FT.INFO <index>
```

### Reply

Alternating field/value array. Read fields are `index_name` (bulk-string index name), `index_definition` (alternating record with `key_type`, bulk-string discriminator `hash` or `ReJSON-RL`, and `prefixes`, bulk-string prefix array), and `fields` (array of field records). Each field record is alternating and exposes `identifier` (bulk-string field name), `type` (bulk-string `tag`, `numeric`, or `vector`), and, for vector fields, `properties` (alternating record). Vector properties read are `vector_type` (bulk-string component type), `dim` (integer dimension), `distance_metric` (bulk-string metric token), and `epsilon` (numeric string). Failure uses `ERR`.

## `FT.SEARCH`

### Request

```text
FT.SEARCH <index> <query> [DIALECT <version>] [RETURN <count> <field> ...] [SORTBY <field> ASC|DESC] [LIMIT <offset> <count>] [PARAMS <token-count> <name> <value> ...]
```

### Reply

Array `[<returned-count>, <document-key>, [<field>, <value>, ...], ...]`. The count is an integer; document identifiers, projected field names, and projected values are bulk strings. Failure uses `ERR`. Query syntax includes `*`, `@<field>:{<tag>}`, `@<field>:[<lower> <upper>]`, exclusive numeric bounds prefixed with `(`, whitespace conjunction, `(<query> | <query>)`, and `-<query>`. Vector forms are `<query>=>[KNN <count> @<field> $<parameter>]` and `@<field>:[VECTOR_RANGE <threshold> $<parameter>]`. A vector parameter is a byte string of little-endian double-precision components.

Projected integer values from JSON documents use decimal integer text.

## `FT.SEARCHSQL`

### Request

```text
FT.SEARCHSQL <query>
```

### Reply

Array `[<returned-count>, <document-key>, [<field>, <value>, ...], ...]`. The count is an integer; document identifiers, projected field names, and projected values are bulk strings. Failure uses `ERR`. SQL text has the form `select <projection> from <index> [where <predicate>] [order by <field> asc|desc] [limit <count>|<offset>, <count>]`. Projection is `*` or selected fields. Predicates use numeric comparisons `=`, `<`, `<=`, `>`, `>=`, `hastag` with a quoted tag, parentheses, `and`, `or`, and `not`. Vector expressions use `<field> <-> [<component>, ...]` in `order by` or as `<field> <-> [<component>, ...] < <threshold>`.

## `FT.TAGVALS`

### Request

```text
FT.TAGVALS <index> <field>
```

### Reply

Array of bulk-string tag values.

## `FT._LIST`

### Request

```text
FT._LIST
```

### Reply

Array of bulk-string index names.

## `FUNCTION`

### Request

```text
FUNCTION LOAD [REPLACE] <source>
FUNCTION LIST
FUNCTION LISTFUNC
FUNCTION DELETE <library-name>
FUNCTION FLUSH
```

### Reply

`LOAD` returns a string success reply. `LIST` returns an array of alternating records with `library_name` (bulk string). `LISTFUNC` returns an array of alternating records with `function_name` and `from_library` (bulk strings). `DELETE` and `FLUSH` return simple string `OK`. Refusal uses `ERR`. Library source begins with `#!lua name=<library-name>`.

## `GEOADD`

### Request

```text
GEOADD <key> <longitude> <latitude> <member> [<longitude> <latitude> <member> ...]
```

### Reply

Integer new-member count, or error `ERR`. Coordinates are numeric arguments.

## `GEODIST`

### Request

```text
GEODIST <key> <member> <member> [m|km|ft|mi]
```

### Reply

Numeric bulk-string distance or null; refusal uses `ERR`.

## `GEOPOS`

### Request

```text
GEOPOS <key> <member> [<member> ...]
```

### Reply

Array of `[<longitude>, <latitude>]` coordinate pairs or nulls in argument order. Each coordinate is a numeric bulk string.

## `GEORADIUS`

### Request

```text
GEORADIUS <key> <longitude> <latitude> <radius> <unit> [ASC|DESC] [STORE <destination>|STOREDIST <destination>]
```

### Reply

Bulk-string member array, or integer stored-member count with a destination option. Unit spellings are `m`, `km`, `ft`, and `mi`.

## `GEORADIUSBYMEMBER`

### Request

```text
GEORADIUSBYMEMBER <key> <member> <radius> <unit> [ASC|DESC] [STORE <destination>|STOREDIST <destination>]
```

### Reply

Bulk-string member array, or integer stored-member count with a destination option. Unit spellings are `m`, `km`, `ft`, and `mi`.

## `GEOSEARCH`

### Request

```text
GEOSEARCH <key> <origin> <shape> [ASC|DESC] [COUNT <count>] [WITHDIST] [WITHCOORD]
```

### Reply

`<origin>` is `FROMMEMBER <member>` or `FROMLONLAT <longitude> <latitude>`; `<shape>` is `BYRADIUS <radius> <unit>` or `BYBOX <width> <height> <unit>`. Units use `m`, `km`, `ft`, or `mi`. Reply is a bulk-string member array; with `WITHDIST WITHCOORD`, rows are `[<member>, <numeric-bulk-distance>, [<numeric-bulk-longitude>, <numeric-bulk-latitude>]]`. Refusal uses `ERR`.

## `GEOSEARCHSTORE`

### Request

```text
GEOSEARCHSTORE <destination> <source> FROMMEMBER <member>|FROMLONLAT <longitude> <latitude> BYRADIUS <radius> <unit> [STOREDIST]
```

### Reply

Integer stored-member count. Unit spellings are `m`, `km`, `ft`, and `mi`.

## `GET`

### Request

```text
GET <key>
```

### Reply

Bulk-string value or null; refusal uses `ERR`.

## `GETBIT`

### Request

```text
GETBIT <key> <offset>
```

### Reply

Integer bit value, or error `ERR`.

## `GETDEL`

### Request

```text
GETDEL <key>
```

### Reply

Previous value as a bulk string, or null.

## `GETEX`

### Request

```text
GETEX <key> [EX <seconds>|PX <milliseconds>|EXAT <unix-seconds>|PXAT <unix-milliseconds>|PERSIST]
```

### Reply

Value as a bulk string or null; refusal uses `ERR`.

## `GETRANGE`

### Request

```text
GETRANGE <key> <start> <end>
```

### Reply

Bulk-string byte range. A no-byte result can be null or an empty bulk string.

## `GETSET`

### Request

```text
GETSET <key> <value>
```

### Reply

Previous value as a bulk string, or null.

## `HDEL`

### Request

```text
HDEL <key> <field> [<field> ...]
```

### Reply

Integer count of removed fields.

## `HELLO`

### Request

```text
HELLO [<protocol-version>]
```

### Reply

Protocol metadata is a RESP2 alternating field/value array or a RESP3 map. The read fields are `proto` (integer protocol version) and `mode` (bulk-string mode name, including `standalone`). An unsupported-protocol reply uses `NOPROTO`.

## `HEXISTS`

### Request

```text
HEXISTS <key> <field>
```

### Reply

Integer membership indicator (`1` or `0`).

## `HEXPIRE`

### Request

```text
HEXPIRE <key> <time> [NX|XX|GT|LT] FIELDS <count> <field> [<field> ...]
```

### Reply

Ordered array of integer field outcome codes: `1` deadline changed, `2` field removed, `0` condition unmet, `-2` missing field; refusal uses `ERR`.

Deadline-condition selectors: `NX` names no existing deadline, `XX` an existing deadline, `GT` a later deadline, and `LT` an earlier deadline.

Field-expiration time arguments use seconds for `HEXPIRE` and `HEXPIREAT`, and milliseconds for `HPEXPIRE` and `HPEXPIREAT`.

## `HEXPIREAT`

### Request

```text
HEXPIREAT <key> <time> [NX|XX|GT|LT] FIELDS <count> <field> [<field> ...]
```

### Reply

Ordered array of integer field outcome codes: `1` deadline changed, `2` field removed, `0` condition unmet, `-2` missing field; refusal uses `ERR`.

Deadline-condition selectors: `NX` names no existing deadline, `XX` an existing deadline, `GT` a later deadline, and `LT` an earlier deadline.

## `HEXPIRETIME`

### Request

```text
HEXPIRETIME <key> FIELDS <count> <field> [<field> ...]
```

### Reply

Ordered integer array of each field's absolute Unix deadline in seconds, or sentinel `-1` for persistent and `-2` for missing.

## `HGET`

### Request

```text
HGET <key> <field>
```

### Reply

Bulk-string field value or null; refusal uses `ERR`.

## `HGETALL`

### Request

```text
HGETALL <key>
```

### Reply

RESP2 alternating array `[<field>, <value>, ...]`, with bulk-string names and values. Under RESP3 the reply is a map.

## `HGETEX`

### Request

```text
HGETEX <key> [EX <seconds>|PX <milliseconds>|EXAT <unix-seconds>|PXAT <unix-milliseconds>|PERSIST] FIELDS <count> <field> [<field> ...]
```

### Reply

Array of bulk-string values or null in requested-field order; refusal uses `ERR`.

## `HINCRBY`

### Request

```text
HINCRBY <key> <field> <amount>
```

### Reply

Integer numeric result, or error `ERR`.

## `HINCRBYFLOAT`

### Request

```text
HINCRBYFLOAT <key> <field> <amount>
```

### Reply

Bulk-string numeric result, or error `ERR`.

## `HKEYS`

### Request

```text
HKEYS <key>
```

### Reply

Array of bulk-string field names. An empty field name can be null or an empty bulk string.

## `HLEN`

### Request

```text
HLEN <key>
```

### Reply

Integer field count.

## `HMGET`

### Request

```text
HMGET <key> <field> [<field> ...]
```

### Reply

Array of bulk-string values or null in requested-field order.

## `HPERSIST`

### Request

```text
HPERSIST <key> FIELDS <count> <field> [<field> ...]
```

### Reply

Ordered integer array: `1` deadline removed, `-1` already persistent, `-2` missing field.

## `HPEXPIRE`

### Request

```text
HPEXPIRE <key> <time> [NX|XX|GT|LT] FIELDS <count> <field> [<field> ...]
```

### Reply

Ordered array of integer field outcome codes: `1` deadline changed, `2` field removed, `0` condition unmet, `-2` missing field; refusal uses `ERR`.

Deadline-condition selectors: `NX` names no existing deadline, `XX` an existing deadline, `GT` a later deadline, and `LT` an earlier deadline.

## `HPEXPIREAT`

### Request

```text
HPEXPIREAT <key> <time> [NX|XX|GT|LT] FIELDS <count> <field> [<field> ...]
```

### Reply

Ordered array of integer field outcome codes: `1` deadline changed, `2` field removed, `0` condition unmet, `-2` missing field; refusal uses `ERR`.

Deadline-condition selectors: `NX` names no existing deadline, `XX` an existing deadline, `GT` a later deadline, and `LT` an earlier deadline.

## `HPEXPIRETIME`

### Request

```text
HPEXPIRETIME <key> FIELDS <count> <field> [<field> ...]
```

### Reply

Ordered integer array of each field's absolute Unix deadline in milliseconds, or sentinel `-1` for persistent and `-2` for missing.

## `HPTTL`

### Request

```text
HPTTL <key> FIELDS <count> <field> [<field> ...]
```

### Reply

Ordered integer array of each field's remaining lifetime in milliseconds, or sentinel `-1` for persistent and `-2` for missing.

## `HSCAN`

### Request

```text
HSCAN <key> <cursor> MATCH <pattern> COUNT <hint>
```

### Reply

`[<cursor>, [<field>, <value>, ...]]`, with bulk-string cursor, field names, and values. Initial and terminal cursor token: `0`.

## `HSET`

### Request

```text
HSET <key> <field> <value> [<field> <value> ...]
```

### Reply

Integer count of created fields.

## `HSETEX`

### Request

```text
HSETEX <key> [FNX|FXX] [EX <seconds>|PX <milliseconds>|EXAT <unix-seconds>|PXAT <unix-milliseconds>|KEEPTTL] FIELDS <count> <field> <value> [<field> <value> ...]
```

### Reply

Integer applied indicator (`1` or `0`). Refusal uses `ERR`.

Presence selectors: `FNX` names all fields absent and `FXX` all fields present. `KEEPTTL` names field-deadline retention. `EX` and `PX` name relative seconds and milliseconds; `EXAT` and `PXAT` name absolute Unix seconds and milliseconds.

## `HSETNX`

### Request

```text
HSETNX <key> <field> <value>
```

### Reply

Integer created indicator (`1` or `0`).

## `HTTL`

### Request

```text
HTTL <key> FIELDS <count> <field> [<field> ...]
```

### Reply

Ordered integer array of each field's remaining lifetime in seconds, or sentinel `-1` for persistent and `-2` for missing.

## `HVALS`

### Request

```text
HVALS <key>
```

### Reply

Array of bulk-string field values.

## `INCR`

### Request

```text
INCR <key>
```

### Reply

Integer numeric result, or error `ERR`.

## `INCRBY`

### Request

```text
INCRBY <key> <amount>
```

### Reply

Integer numeric result, or error `ERR`.

## `INCRBYFLOAT`

### Request

```text
INCRBYFLOAT <key> <amount>
```

### Reply

Bulk string containing the numeric result as text, or error `ERR`.

## `INFO`

### Request

```text
INFO [server|clients|commandstats|keyspace|replication|persistence]
```

### Reply

Bulk string containing text section headings and `<field>:<value>` lines. Read fields: `redis_version`, `velnora_version` (identity strings); `connected_clients` (decimal count); `cmdstat_<operation>` (comma-separated record containing `calls=<decimal-count>`); `used_disk_size` (decimal bytes); `db0` (comma-separated record containing `keys=<decimal-count>`); `role` (`master` or `slave`); `master_link_status` (`up` or `down`); `master_host` (host text), `master_port` (decimal port), `connected_slaves` (decimal count); `bgsave_in_progress` (`1` for in progress, `0` for not in progress), `last_bgsave_status` (status text `ok`), and `last_bgsave_time` (reported backup timestamp as Unix-seconds text).

## `JSON.ARRAPPEND`

### Request

```text
JSON.ARRAPPEND <key> <path> <json> [<json> ...]
```

### Reply

Array of array lengths or null elements; refusal uses `ERR`.

An incompatible stored type is reported as `-ERR WRONGTYPE <diagnostic>\r\n`.

## `JSON.ARRINDEX`

### Request

```text
JSON.ARRINDEX <key> <path> <json> [<start> [<stop>]]
```

### Reply

Array of integer element positions, with `-1` for no match, or null elements; refusal uses `ERR`.

An incompatible stored type is reported as `-ERR WRONGTYPE <diagnostic>\r\n`.

## `JSON.ARRINSERT`

### Request

```text
JSON.ARRINSERT <key> <path> <index> <json> [<json> ...]
```

### Reply

Array of array lengths or null elements; refusal uses `ERR`.

An incompatible stored type is reported as `-ERR WRONGTYPE <diagnostic>\r\n`.

## `JSON.ARRLEN`

### Request

```text
JSON.ARRLEN <key> <path>
```

### Reply

Array of integer lengths or null elements.

## `JSON.ARRPOP`

### Request

```text
JSON.ARRPOP <key> [<path> [<index>]]
```

### Reply

Array of bulk strings containing serialized JSON popped values, or null elements; refusal uses `ERR`.

An incompatible stored type is reported as `-ERR WRONGTYPE <diagnostic>\r\n`.

## `JSON.ARRTRIM`

### Request

```text
JSON.ARRTRIM <key> <path> <start> <stop>
```

### Reply

Array of array lengths or null elements; refusal uses `ERR`.

An incompatible stored type is reported as `-ERR WRONGTYPE <diagnostic>\r\n`.

## `JSON.CLEAR`

### Request

```text
JSON.CLEAR <key> <path>
```

### Reply

Integer changed-value count.

## `JSON.DEL`

### Request

```text
JSON.DEL <key> [<path>]
```

### Reply

Integer removed-value count.

## `JSON.GET`

### Request

```text
JSON.GET <key> [<path>]
```

### Reply

Bulk string containing JSON text, or null. Without a path the text carries the document; with a path it carries a JSON array of selected values. JSON path syntax uses `$`, `.<member>`, `[<index>]`, `[*]`, `.*`, and `..<member>`. Refusal uses `ERR`.

## `JSON.MERGE`

### Request

```text
JSON.MERGE <key> <path> <json>
```

### Reply

Simple string `OK`. The patch argument is serialized JSON text.

## `JSON.MGET`

### Request

```text
JSON.MGET <key> [<key> ...] <path>
```

### Reply

Array, in requested-key order, of bulk strings carrying JSON selection arrays, or nulls.

## `JSON.MSET`

### Request

```text
JSON.MSET <key> <path> <json> [<key> <path> <json> ...]
```

### Reply

Simple string `OK`. Each JSON value is serialized text.

## `JSON.NUMINCRBY`

### Request

```text
JSON.NUMINCRBY <key> <path> <number>
```

### Reply

Bulk string containing a JSON array of numeric results or null elements; refusal uses `ERR`.

An incompatible stored type is reported as `-ERR WRONGTYPE <diagnostic>\r\n`.

## `JSON.NUMMULTBY`

### Request

```text
JSON.NUMMULTBY <key> <path> <number>
```

### Reply

Bulk string containing a JSON array of numeric results or null elements; refusal uses `ERR`.

An incompatible stored type is reported as `-ERR WRONGTYPE <diagnostic>\r\n`.

## `JSON.OBJKEYS`

### Request

```text
JSON.OBJKEYS <key> <path>
```

### Reply

Array whose elements are arrays of bulk-string member names, or null.

## `JSON.OBJLEN`

### Request

```text
JSON.OBJLEN <key> <path>
```

### Reply

Array of integer lengths or null elements.

## `JSON.SET`

### Request

```text
JSON.SET <key> <path> <json>
```

### Reply

Simple string `OK`, or error `ERR`. The JSON argument is serialized JSON text.

## `JSON.STRAPPEND`

### Request

```text
JSON.STRAPPEND <key> <path> <json-string>
```

### Reply

Array of string lengths or null elements; refusal uses `ERR`.

An incompatible stored type is reported as `-ERR WRONGTYPE <diagnostic>\r\n`.

## `JSON.STRLEN`

### Request

```text
JSON.STRLEN <key> <path>
```

### Reply

Array of integer lengths or null elements.

## `JSON.TOGGLE`

### Request

```text
JSON.TOGGLE <key> <path>
```

### Reply

Array of boolean values as integer indicators or null elements; refusal uses `ERR`.

An incompatible stored type is reported as `-ERR WRONGTYPE <diagnostic>\r\n`.

## `JSON.TYPE`

### Request

```text
JSON.TYPE <key> <path>
```

### Reply

Array of bulk-string JSON type names: `object`, `array`, `string`, `integer`, `number`, `boolean`, `null`.

## `KEYS`

### Protocol request

```text
KEYS <pattern>
```

Reply: an array of bulk-string keys. Glob syntax uses `*`, `?`, `[<class>]`, `[<low>-<high>]`, `[^<class>]`, and backslash escapes.

### Lua binding

`KEYS` is the one-based Lua array of key strings supplied in an `EVAL`, `EVAL_RO`, `EVALSHA`, or `EVALSHA_RO` request.

## `LASTSAVE`

### Request

```text
LASTSAVE
```

### Reply

Integer reported backup timestamp in Unix seconds.

## `LATENCY`

### Request

```text
LATENCY HISTOGRAM [<operation> ...]
```

### Reply

Alternating array `[<operation>, <record>, ...]` with bulk-string operation names. Each record is `[calls, <integer-count>, histogram_usec, [<boundary>, <integer-cumulative-count>, ...]]`. Finite boundaries are integer microseconds; the final boundary label is bulk string `inf`.

## `LCS`

### Request

```text
LCS <key> <key> [LEN|IDX [WITHMATCHLEN] [MINMATCHLEN <length>]]
```

### Reply

Plain form returns a bulk-string subsequence; `LEN` returns an integer. `IDX` returns an alternating array with fields `matches` and `len`. `matches` is an array of `[[<first-start>, <first-end>], [<second-start>, <second-end>], <match-length>]` when `WITHMATCHLEN` is supplied; `len` is the integer total subsequence length. Without `WITHMATCHLEN`, each match contains only the two position pairs. Positions are integers.

## `LINDEX`

### Request

```text
LINDEX <key> <index>
```

### Reply

Bulk-string element or null.

## `LINSERT`

### Request

```text
LINSERT <key> BEFORE|AFTER <pivot> <element>
```

### Reply

Integer resulting list length, `0` for a missing list, or `-1` for a missing pivot.

## `LLEN`

### Request

```text
LLEN <key>
```

### Reply

Integer list length.

## `LMOVE`

### Request

```text
LMOVE <source> <destination> LEFT|RIGHT LEFT|RIGHT
```

### Reply

Bulk-string moved element, null, or error `ERR`.

## `LMPOP`

### Request

```text
LMPOP <numkeys> <key> [<key> ...] LEFT|RIGHT [COUNT <count>]
```

### Reply

`[<source-key>, [<element>, ...]]` with bulk strings, or null.

## `LPOP`

### Request

```text
LPOP <key> [<count>]
```

### Reply

Without a count: bulk-string element or null. With a count: array of bulk-string elements, or null for missing data.

## `LPOS`

### Request

```text
LPOS <key> <element> [RANK <rank>] [COUNT <count>]
```

### Reply

Without `COUNT`: integer position or null. With `COUNT`: array of decimal bulk-string positions. Refusal uses `ERR`.

## `LPUSH`

### Request

```text
LPUSH <key> <element> [<element> ...]
```

### Reply

Integer list length; refusal uses `ERR`.

## `LPUSHX`

### Request

```text
LPUSHX <key> <element> [<element> ...]
```

### Reply

Integer list length; refusal uses `ERR`.

## `LRANGE`

### Request

```text
LRANGE <key> <start> <stop>
```

### Reply

Array of bulk-string elements.

## `LREM`

### Request

```text
LREM <key> <count> <element>
```

### Reply

Integer removed-element count.

## `LSET`

### Request

```text
LSET <key> <index> <element>
```

### Reply

Simple string `OK`, or error `ERR`.

## `LTRIM`

### Request

```text
LTRIM <key> <start> <stop>
```

### Reply

Simple string `OK`.

## `MGET`

### Request

```text
MGET <key> [<key> ...]
```

### Reply

Array of bulk-string values or null elements in requested-key order.

## `MONITOR`

### Request

```text
MONITOR
```

### Reply

Simple string `OK`, followed by simple-string command records `<timestamp> [<context>] "<escaped-argument>" ...`. The timestamp is decimal text. Arguments use double quotes; escapes include `\"`, `\\`, `\n`, `\r`, `\t`, `\b`, `\a`, and `\x<two-hex-digits>`. Command names retain their spelling from the request.

## `MOVEX`

### Request

```text
MOVEX <key> <destination-token>
```

### Reply

Integer movement indicator (`1` or `0`), or error `ERR`.

## `MPUBLISH`

### Request

```text
MPUBLISH <channel> <payload> [<payload> ...]
```

### Reply

Integer delivery count.

## `MSET`

### Request

```text
MSET <key> <value> [<key> <value> ...]
```

### Reply

Simple string `OK`.

## `MSETEX`

### Request

```text
MSETEX <numkeys> <key> <value> [<key> <value> ...] [NX|XX] [EX <seconds>|PX <milliseconds>|EXAT <unix-seconds>|PXAT <unix-milliseconds>|KEEPTTL]
```

### Reply

Integer applied indicator (`1` or `0`).

Condition selectors: `NX` names all destinations absent and `XX` all destinations present. Expiration selectors: `EX` and `PX` name relative seconds and milliseconds; `EXAT` and `PXAT` name absolute Unix seconds and milliseconds; `KEEPTTL` names expiration retention.

## `MSETNX`

### Request

```text
MSETNX <key> <value> [<key> <value> ...]
```

### Reply

Integer applied indicator (`1` or `0`).

## `MULTI`

### Request

```text
MULTI
```

### Reply

Simple string `OK`, or error `ERR`.

## `NAMESPACE`

### Request

```text
NAMESPACE ADD <name> <token>
NAMESPACE SET <name> <token>
NAMESPACE DEL <name>
NAMESPACE GET <name>
NAMESPACE GET *
```

### Reply

Mutations return simple string `OK`. Named `GET` returns a bulk token or null. `GET *` returns alternating bulk-string namespace/token pairs. The administrator/default namespace record is named `__namespace`. Failure replies use `ERR`.

## `PERSIST`

### Request

```text
PERSIST <key>
```

### Reply

Integer change indicator: `1` for removal of a deadline, `0` for no change.

## `PEXPIRE`

### Request

```text
PEXPIRE <key> <time>
```

### Reply

The time argument is decimal milliseconds. Reply: integer change indicator, `1` for applied and `0` for no change; refusal uses `ERR`.

## `PEXPIREAT`

### Request

```text
PEXPIREAT <key> <time>
```

### Reply

The time argument is decimal milliseconds. Reply: integer change indicator, `1` for applied and `0` for no change; refusal uses `ERR`.

## `PEXPIRETIME`

### Request

```text
PEXPIRETIME <key>
```

### Reply

Integer absolute Unix deadline in milliseconds, or sentinel `-1` for a persistent key and `-2` for a missing key.

## `PFADD`

### Request

```text
PFADD <key> [<element> ...]
```

### Reply

Integer changed indicator (`1` or `0`).

## `PFCOUNT`

### Request

```text
PFCOUNT <key> [<key> ...]
```

### Reply

Integer cardinality estimate.

## `PFMERGE`

### Request

```text
PFMERGE <destination> <source> [<source> ...]
```

### Reply

Simple string `OK`.

## `PING`

### Request

```text
PING [<payload>]
```

### Reply

Without a payload the reply is simple string `PONG`. With a payload it is a bulk string containing the payload.

## `POLLUPDATES`

### Request

```text
POLLUPDATES <position> MAX <limit> FORMAT RESP
```

### Reply

Alternating field/value array with `latest_sequence` (integer latest change position), `next_sequence` (integer continuation position), and `updates`. `updates` is `[<namespace>, [<command-array>, ...], ...]`; namespace is a bulk string and every command-array element is a bulk string. The default namespace is labeled `default` in this reply. Failure uses `ERR`.

Command names in update arrays use uppercase ASCII.

## `PSUBSCRIBE`

### Request

```text
PSUBSCRIBE <name> [<name> ...]
```

### Reply

Acknowledgements are `[psubscribe, <name>, <subscription-count>]`, with bulk-string label and name, and integer count. Deliveries are `[pmessage, <pattern>, <channel>, <payload>]`, all bulk strings.

## `PTTL`

### Request

```text
PTTL <key>
```

### Reply

Integer remaining lifetime in milliseconds, or sentinel `-1` for a persistent key and `-2` for a missing key.

## `PUBLISH`

### Request

```text
PUBLISH <channel> <payload>
```

### Reply

Integer delivery count.

## `PUBSUB`

### Request

```text
PUBSUB CHANNELS [<pattern>]
PUBSUB SHARDCHANNELS [<pattern>]
PUBSUB NUMSUB <channel> [<channel> ...]
PUBSUB SHARDNUMSUB <channel> [<channel> ...]
PUBSUB NUMPAT
```

### Reply

Channel inspection returns an array of bulk-string channels. Subscriber inspection returns alternating bulk-string channel/integer count pairs. Pattern inspection returns an integer count.

## `PUNSUBSCRIBE`

### Request

```text
PUNSUBSCRIBE <name> [<name> ...]
```

### Reply

Acknowledgements are `[punsubscribe, <name>, <subscription-count>]`, with bulk-string label and name, and integer count.

## `QUIT`

### Request

```text
QUIT
```

### Reply

Simple string `OK`, followed by connection closure.

## `RANDOMKEY`

### Request

```text
RANDOMKEY
```

### Reply

Bulk-string key; empty bulk string is the absence representation.

## `RDB`

### Request

```text
RDB LOAD <path> [NX] [DB <index>]
```

### Reply

Simple string `OK`, or error `ERR`. The named file is a Redis RDB file. Its public format consists of `REDIS<four-digit-version>`, database-selection records, serialized persistent values, EOF, and the version-dependent checksum field.

## `READONLY`

### Request

```text
READONLY
```

### Reply

Simple string `OK`; refusal uses `ERR`.

## `READWRITE`

### Request

```text
READWRITE
```

### Reply

Simple string `OK`; refusal uses `ERR`.

## `RENAME`

### Request

```text
RENAME <source> <destination>
```

### Reply

Simple string `OK`, or error `ERR`.

## `RENAMENX`

### Request

```text
RENAMENX <source> <destination>
```

### Reply

Integer applied indicator (`1` or `0`), or error `ERR`.

## `REPLICAOF`

### Request

```text
REPLICAOF <host> <port>
REPLICAOF NO ONE
```

### Reply

Simple string `OK`, or error `ERR`.

## `RESET`

### Request

```text
RESET
```

### Reply

Simple string `RESET`.

## `RESTORE`

### Request

```text
RESTORE <key> <lifetime> <serialized-payload> [REPLACE] [ABSTTL]
```

### Reply

Simple string `OK`, or error `ERR`. Lifetime is decimal milliseconds; the payload is a byte string.

## `ROLE`

### Request

```text
ROLE
```

### Reply

Primary replies begin with bulk string `master`. The first four replica reply elements are `[slave, <host>, <port-as-bulk>, <link-state>]`, where host, port, and link state are bulk strings; state labels read are `connecting` and `connected`.

## `RPOP`

### Request

```text
RPOP <key> [<count>]
```

### Reply

Without a count: bulk-string element or null. With a count: array of bulk-string elements, or null for missing data.

## `RPUSH`

### Request

```text
RPUSH <key> <element> [<element> ...]
```

### Reply

Integer list length; refusal uses `ERR`.

## `RPUSHX`

### Request

```text
RPUSHX <key> <element> [<element> ...]
```

### Reply

Integer list length; refusal uses `ERR`.

## `SADD`

### Request

```text
SADD <key> <member> [<member> ...]
```

### Reply

Integer changed-member count; refusal uses `ERR`.

## `SCAN`

### Request

```text
SCAN <cursor> MATCH <pattern> COUNT <hint>
```

### Reply

Two-element array `[<cursor>, [<key>, ...]]`: cursor and keys are bulk strings. Initial and terminal cursor token: `0`.

## `SCARD`

### Request

```text
SCARD <key>
```

### Reply

Integer cardinality.

## `SCRIPT`

### Request

```text
SCRIPT LOAD <source>
SCRIPT EXISTS <digest> [<digest> ...]
SCRIPT FLUSH
```

### Reply

`LOAD` returns the content identity as a hexadecimal bulk string; compilation refusal uses `ERR`. `EXISTS` returns an integer presence-indicator array in argument order. `FLUSH` returns simple string `OK`.

## `SDIFF`

### Request

```text
SDIFF <key> [<key> ...]
```

### Reply

Array of bulk-string members.

## `SDIFFSTORE`

### Request

```text
SDIFFSTORE <destination> <key> [<key> ...]
```

### Reply

Integer stored cardinality.

## `SELECT`

### Request

```text
SELECT <index>
```

### Reply

Simple string `OK`, or error `ERR`.

## `SET`

### Request

```text
SET <key> <value> [NX|XX|IFEQ <comparison>|IFNE <comparison>|IFDEQ <digest>|IFDNE <digest>] [EX <seconds>|PX <milliseconds>|EXAT <unix-seconds>|PXAT <unix-milliseconds>|KEEPTTL]
```

### Reply

Simple string `OK` for an applied assignment, null for an unmet condition, or error `ERR`.

Condition selectors: `NX` names absence, `XX` presence, `IFEQ` value equality, `IFNE` value inequality, `IFDEQ` digest equality, and `IFDNE` digest inequality. `EX` and `PX` name relative seconds and milliseconds; `EXAT` and `PXAT` name absolute Unix seconds and milliseconds; `KEEPTTL` names expiration retention.

## `SETBIT`

### Request

```text
SETBIT <key> <offset> <bit>
```

### Reply

Integer previous bit value, or error `ERR`.

## `SETRANGE`

### Request

```text
SETRANGE <key> <offset> <bytes>
```

### Reply

Integer resulting byte length, or error `ERR`.

## `SHUTDOWN`

### Request

```text
SHUTDOWN
```

### Reply

The observed result is process completion with exit status `0` and a stopped listener.

## `SIADD`

### Request

```text
SIADD <key> <member> [<member> ...]
```

### Reply

Members are decimal unsigned integers. Reply: integer changed-member count, or error `ERR`.

## `SICARD`

### Request

```text
SICARD <key>
```

### Reply

Integer cardinality.

## `SIEXISTS`

### Request

```text
SIEXISTS <key> <member> [<member> ...]
```

### Reply

Array of integer membership indicators in argument order, or error `ERR`.

## `SINTER`

### Request

```text
SINTER <key> [<key> ...]
```

### Reply

Array of bulk-string members.

## `SINTERCARD`

### Request

```text
SINTERCARD <numkeys> <key> [<key> ...] [LIMIT <limit>]
```

### Reply

Integer intersection cardinality result.

## `SINTERSTORE`

### Request

```text
SINTERSTORE <destination> <key> [<key> ...]
```

### Reply

Integer stored cardinality.

## `SIRANGE`

### Request

```text
SIRANGE <key> <offset> <count> [CURSOR <member>]
```

### Reply

Array of decimal bulk-string members.

## `SIRANGEBYVALUE`

### Request

```text
SIRANGEBYVALUE <key> <bound> <bound> [LIMIT <offset> <count>]
```

### Reply

Bounds are decimal members or prefixed with `(` for exclusive syntax. Reply: array of decimal bulk-string members.

## `SIREM`

### Request

```text
SIREM <key> <member> [<member> ...]
```

### Reply

Members are decimal unsigned integers. Reply: integer changed-member count, or error `ERR`.

## `SIREVRANGE`

### Request

```text
SIREVRANGE <key> <offset> <count> [CURSOR <member>]
```

### Reply

Array of decimal bulk-string members.

## `SIREVRANGEBYVALUE`

### Request

```text
SIREVRANGEBYVALUE <key> <bound> <bound> [LIMIT <offset> <count>]
```

### Reply

Bounds are decimal members or prefixed with `(` for exclusive syntax. Reply: array of decimal bulk-string members.

## `SISMEMBER`

### Request

```text
SISMEMBER <key> <member>
```

### Reply

Integer membership indicator (`1` or `0`).

## `SLAVEOF`

### Request

```text
SLAVEOF <host> <port>
SLAVEOF NO ONE
```

### Reply

Simple string `OK`, or error `ERR`.

## `SLOWLOG`

### Request

```text
SLOWLOG GET *
SLOWLOG LEN
SLOWLOG RESET
```

### Reply

`GET` returns record arrays whose first four positions are `<id>`, `<timestamp>`, `<duration-microseconds>`, and `<argument-array>`. Duration is a RESP integer and arguments are bulk strings. `LEN` returns integer record count; `RESET` returns simple string `OK`.

## `SMEMBERS`

### Request

```text
SMEMBERS <key>
```

### Reply

Array of bulk-string members.

## `SMISMEMBER`

### Request

```text
SMISMEMBER <key> <member> [<member> ...]
```

### Reply

Array of integer membership indicators in argument order.

## `SMOVE`

### Request

```text
SMOVE <source> <destination> <member>
```

### Reply

Integer movement indicator (`1` or `0`), or error `ERR`.

## `SORT`

### Request

```text
SORT <key> [BY <pattern>] [GET <pattern> ...] [ALPHA] [ASC|DESC] [LIMIT <offset> <count>] [STORE <destination>]
```

### Reply

Array of bulk-string elements or nulls; `STORE` returns integer stored length. A projection pattern uses `#`, `<prefix>*`, or `<prefix>*-><field>`. Failure is a RESP error frame.

Projection selector `#` names the source member itself; `BY` introduces a comparison-key pattern and `GET` a projection pattern.

## `SORT_RO`

### Request

```text
SORT_RO <key> [BY <pattern>] [GET <pattern> ...] [ALPHA] [ASC|DESC] [LIMIT <offset> <count>]
```

### Reply

Array of bulk-string elements or nulls. A projection pattern uses `#`, `<prefix>*`, or `<prefix>*-><field>`. Failure is a RESP error frame with code `ERR`.

Projection selector `#` names the source member itself; `BY` introduces a comparison-key pattern and `GET` a projection pattern.

## `SPOP`

### Request

```text
SPOP <key> [<count>]
```

### Reply

Without count: bulk-string member or null. With count: array of bulk-string members.

## `SRANDMEMBER`

### Request

```text
SRANDMEMBER <key> [<count>]
```

### Reply

Without count: bulk-string member or null. With count: array of bulk-string members.

## `SREM`

### Request

```text
SREM <key> <member> [<member> ...]
```

### Reply

Integer changed-member count; refusal uses `ERR`.

## `SSCAN`

### Request

```text
SSCAN <key> <cursor> MATCH <pattern> COUNT <hint>
```

### Reply

`[<cursor>, [<member>, ...]]`, all bulk strings. Initial and terminal cursor token: `0`.

## `SSUBSCRIBE`

### Request

```text
SSUBSCRIBE <name> [<name> ...]
```

### Reply

Acknowledgements are `[ssubscribe, <name>, <subscription-count>]`, with bulk-string label and name, and integer count.

## `STATS`

### Request

```text
STATS
```

### Reply

Bulk string containing a JSON object. The read field `rocksdb.number.keys.written` is a numeric write counter.

## `STRLEN`

### Request

```text
STRLEN <key>
```

### Reply

Integer byte length.

## `SUBSCRIBE`

### Request

```text
SUBSCRIBE <name> [<name> ...]
```

### Reply

Acknowledgements are `[subscribe, <name>, <subscription-count>]`, with bulk-string label and name, and integer count. Deliveries are `[message, <channel>, <payload>]`, all bulk strings. Ordinary subscription acknowledgement counts are the total active literal and pattern subscriptions on that connection.

## `SUNION`

### Request

```text
SUNION <key> [<key> ...]
```

### Reply

Array of bulk-string members.

## `SUNIONSTORE`

### Request

```text
SUNIONSTORE <destination> <key> [<key> ...]
```

### Reply

Integer stored cardinality.

## `SUNSUBSCRIBE`

### Request

```text
SUNSUBSCRIBE <name> [<name> ...]
```

### Reply

Acknowledgements are `[sunsubscribe, <name>, <subscription-count>]`, with bulk-string label and name, and integer count.

## `TDIGEST.ADD`

### Request

```text
TDIGEST.ADD <key> <value> [<value> ...]
```

### Reply

Simple string `OK`, or error `ERR`.

## `TDIGEST.BYRANK`

### Request

```text
TDIGEST.BYRANK <key> <rank> [<rank> ...]
```

### Reply

Array of numeric bulk strings in argument order, including NaN or signed infinity where applicable; refusal uses `ERR`.

## `TDIGEST.BYREVRANK`

### Request

```text
TDIGEST.BYREVRANK <key> <rank> [<rank> ...]
```

### Reply

Array of numeric bulk strings in argument order, including NaN or signed infinity where applicable; refusal uses `ERR`.

## `TDIGEST.CDF`

### Request

```text
TDIGEST.CDF <key> <value> [<value> ...]
```

### Reply

Array of numeric bulk strings in argument order, including NaN or signed infinity where applicable; refusal uses `ERR`.

## `TDIGEST.CREATE`

### Request

```text
TDIGEST.CREATE <key> [COMPRESSION <value>]
```

### Reply

Simple string `OK`, or error `ERR`.

## `TDIGEST.INFO`

### Request

```text
TDIGEST.INFO <key>
```

### Reply

Alternating field/value array with `Observations` (integer observation count) and `Compression` (integer compression selection).

## `TDIGEST.MAX`

### Request

```text
TDIGEST.MAX <key>
```

### Reply

Numeric bulk string, including NaN for an empty summary; missing-data refusal uses `ERR`.

## `TDIGEST.MERGE`

### Request

```text
TDIGEST.MERGE <destination> <numkeys> <source> [<source> ...] [COMPRESSION <value>] [OVERRIDE]
```

### Reply

Simple string `OK`.

## `TDIGEST.MIN`

### Request

```text
TDIGEST.MIN <key>
```

### Reply

Numeric bulk string, including NaN for an empty summary; missing-data refusal uses `ERR`.

## `TDIGEST.QUANTILE`

### Request

```text
TDIGEST.QUANTILE <key> <quantile> [<quantile> ...]
```

### Reply

Array of numeric bulk strings in argument order, including NaN or signed infinity where applicable; refusal uses `ERR`.

## `TDIGEST.RANK`

### Request

```text
TDIGEST.RANK <key> <value> [<value> ...]
```

### Reply

Array of integer estimated ranks in argument order. The empty-summary sentinel is `-2`; refusal uses `ERR`.

## `TDIGEST.RESET`

### Request

```text
TDIGEST.RESET <key>
```

### Reply

Simple string `OK`.

## `TDIGEST.REVRANK`

### Request

```text
TDIGEST.REVRANK <key> <value> [<value> ...]
```

### Reply

Array of integer estimated ranks in argument order. The empty-summary sentinel is `-2`; refusal uses `ERR`.

## `TDIGEST.TRIMMED_MEAN`

### Request

```text
TDIGEST.TRIMMED_MEAN <key> <lower-quantile> <upper-quantile>
```

### Reply

Numeric bulk string, including NaN for an empty summary; refusal uses `ERR`.

## `TS.ADD`

### Request

```text
TS.ADD <key> <timestamp>|* <value> [ON_DUPLICATE <policy>]
```

### Reply

Integer sample timestamp in Unix milliseconds, or error `ERR`. Values are numeric text. Policy tokens are `block`, `first`, `last`, `min`, `max`, and `sum`.

## `TS.ALTER`

### Request

```text
TS.ALTER <key> [RETENTION <milliseconds>] [DUPLICATE_POLICY <policy>] [LABELS <label> <value> ...]
```

### Reply

Simple string `OK`, or error `ERR`. Policy tokens are `block`, `first`, `last`, `min`, `max`, and `sum`.

## `TS.CREATE`

### Request

```text
TS.CREATE <key> [RETENTION <milliseconds>] [DUPLICATE_POLICY <policy>] [LABELS <label> <value> ...]
```

### Reply

Simple string `OK`, or error `ERR`. Policy tokens are `block`, `first`, `last`, `min`, `max`, and `sum`.

## `TS.CREATERULE`

### Request

```text
TS.CREATERULE <source> <destination> AGGREGATION <aggregator> <duration>
```

### Reply

Simple string `OK`, or error `ERR`. The duration is in milliseconds; aggregator names use the time-series aggregation spellings.

## `TS.DECRBY`

### Request

```text
TS.DECRBY <key> <amount> [TIMESTAMP <timestamp>]
```

### Reply

Integer sample timestamp in Unix milliseconds, or error `ERR`.

## `TS.DEL`

### Request

```text
TS.DEL <key> <from> <to>
```

### Reply

Integer deleted-sample count.

## `TS.GET`

### Request

```text
TS.GET <key>
```

### Reply

Array containing zero or one sample arrays: `[[<integer-timestamp>, <numeric-value>]]` or `[]`. Timestamps are Unix milliseconds; values are RESP double values. Refusal uses `ERR`.

## `TS.INCRBY`

### Request

```text
TS.INCRBY <key> <amount> [TIMESTAMP <timestamp>]
```

### Reply

Integer sample timestamp in Unix milliseconds, or error `ERR`.

## `TS.INFO`

### Request

```text
TS.INFO <key>
```

### Reply

Alternating field/value array. Read fields: `firstTimestamp` and `lastTimestamp` (integer Unix milliseconds), `retentionTime` (integer milliseconds), `duplicatePolicy` (string policy token), and `labels` (array of `[<label>, <value>]` bulk-string pairs).

## `TS.MADD`

### Request

```text
TS.MADD <key> <timestamp> <value> [<key> <timestamp> <value> ...]
```

### Reply

Array of integer sample timestamps in input order.

## `TS.MGET`

### Request

```text
TS.MGET [WITHLABELS|SELECTED_LABELS <label> ...] FILTER <predicate> [<predicate> ...]
```

### Reply

Array of `[<series-key>, [[<label>, <value>], ...], [<sample>, ...]]` records. Keys, labels, and label values are bulk strings. A sample is `[<integer-timestamp>, <RESP-double-value>]`; timestamps are Unix milliseconds. Label-filter syntax is `<label>=<value>`, `<label>!=<value>`, `<label>=`, `<label>!=`, `<label>=(<value>,...)`, or `<label>!=(<value>,...)`. Refusal uses `ERR`.

## `TS.MRANGE`

### Request

```text
TS.MRANGE <from> <to> [WITHLABELS|SELECTED_LABELS <label> ...] FILTER <predicate> [<predicate> ...] [GROUPBY <label> REDUCE <reducer>]
```

### Reply

Array of `[<series-identifier>, [[<label>, <value>], ...], [[<integer-timestamp>, <RESP-double-value>], ...]]` records. Grouped identifiers use `<label>=<group-value>`. Timestamps are Unix milliseconds; bounds include `-` and `+`. Reducer spellings are `avg`, `sum`, `min`, `max`, `range`, `count`, `std.p`, `std.s`, `var.p`, and `var.s`. Label-filter syntax is `<label>=<value>`, `<label>!=<value>`, `<label>=`, `<label>!=`, `<label>=(<value>,...)`, or `<label>!=(<value>,...)`. Refusal uses `ERR`.

## `TS.MREVRANGE`

### Request

```text
TS.MREVRANGE <from> <to> [WITHLABELS|SELECTED_LABELS <label> ...] FILTER <predicate> [<predicate> ...] [GROUPBY <label> REDUCE <reducer>]
```

### Reply

Array of `[<series-identifier>, [[<label>, <value>], ...], [[<integer-timestamp>, <RESP-double-value>], ...]]` records. Grouped identifiers use `<label>=<group-value>`. Timestamps are Unix milliseconds; bounds include `-` and `+`. Reducer spellings are `avg`, `sum`, `min`, `max`, `range`, `count`, `std.p`, `std.s`, `var.p`, and `var.s`. Label-filter syntax is `<label>=<value>`, `<label>!=<value>`, `<label>=`, `<label>!=`, `<label>=(<value>,...)`, or `<label>!=(<value>,...)`. Refusal uses `ERR`.

## `TS.QUERYINDEX`

### Request

```text
TS.QUERYINDEX <predicate> [<predicate> ...]
```

### Reply

Array of bulk-string series identifiers. Label-filter syntax is `<label>=<value>`, `<label>!=<value>`, `<label>=`, `<label>!=`, `<label>=(<value>,...)`, or `<label>!=(<value>,...)`. Refusal uses `ERR`.

In label filters, `<label>=` denotes absence and `<label>!=` denotes presence.

## `TS.RANGE`

### Request

```text
TS.RANGE <key> <from> <to> [FILTER_BY_TS <timestamp> ...] [FILTER_BY_VALUE <minimum> <maximum>] [COUNT <count>] [AGGREGATION <aggregator> <duration>] [ALIGN <timestamp>] [BUCKETTIMESTAMP START|MID|END]
```

### Reply

Array of `[<integer-timestamp>, <numeric-value>]` sample pairs. Timestamps and duration arguments use milliseconds; numeric values use RESP double frames. Bounds include `-` and `+`. Aggregator spellings are `avg`, `sum`, `min`, `max`, `range`, `count`, `first`, `last`, `std.p`, `std.s`, `var.p`, and `var.s`. Refusal uses `ERR`.

## `TS.REVRANGE`

### Request

```text
TS.REVRANGE <key> <from> <to> [FILTER_BY_TS <timestamp> ...] [FILTER_BY_VALUE <minimum> <maximum>] [COUNT <count>] [AGGREGATION <aggregator> <duration>] [ALIGN <timestamp>] [BUCKETTIMESTAMP START|MID|END]
```

### Reply

Array of `[<integer-timestamp>, <numeric-value>]` sample pairs. Timestamps and duration arguments use milliseconds; numeric values use RESP double frames. Bounds include `-` and `+`. Aggregator spellings are `avg`, `sum`, `min`, `max`, `range`, `count`, `first`, `last`, `std.p`, `std.s`, `var.p`, and `var.s`. Refusal uses `ERR`.

## `TTL`

### Request

```text
TTL <key>
```

### Reply

Integer remaining lifetime in seconds, or sentinel `-1` for a persistent key and `-2` for a missing key.

## `TYPE`

### Request

```text
TYPE <key>
```

### Reply

Simple-string type identifier: `none`, `string`, `hash`, `list`, `set`, `zset`, `bitmap`, `sortedint`, `stream`, `MBbloom--`, `ReJSON-RL`, `hyperloglog`, `TDIS-TYPE`, `timeseries`, or `MBbloomCF`.

## `UNSUBSCRIBE`

### Request

```text
UNSUBSCRIBE <name> [<name> ...]
```

### Reply

Acknowledgements are `[unsubscribe, <name>, <subscription-count>]`, with bulk-string label and name, and integer count.

## `UNWATCH`

### Request

```text
UNWATCH
```

### Reply

Simple string `OK`, or error `ERR`.

## `WAIT`

### Request

```text
WAIT <replica-count> <timeout-milliseconds>
```

### Reply

Integer acknowledging-replica count, or error `ERR`.

## `WATCH`

### Request

```text
WATCH <key> [<key> ...]
```

### Reply

Simple string `OK`, or error `ERR`.

## `XACK`

### Request

```text
XACK <key> <group> <id> [<id> ...]
```

### Reply

Integer acknowledged-entry count.

## `XADD`

### Request

```text
XADD <key> [NOMKSTREAM] <id>|* <field> <value> [<field> <value> ...]
```

### Reply

Bulk-string entry ID `<milliseconds>-<sequence>`, or null; refusal uses `ERR`.

## `XAUTOCLAIM`

### Request

```text
XAUTOCLAIM <key> <group> <consumer> <minimum-idle-milliseconds> <start> COUNT <count>
```

### Reply

Three-element array `[<continuation-id>, [<claimed-entry>, ...], [<deleted-id>, ...]]`. IDs are bulk strings of the form `<milliseconds>-<sequence>`; terminal continuation is `0-0`. Each claimed entry is `[<id>, [<field>, <value>, ...]]`, with bulk-string IDs, field names, and values.

## `XCLAIM`

### Request

```text
XCLAIM <key> <group> <consumer> <minimum-idle-milliseconds> <id> [<id> ...]
```

### Reply

Array of claimed entries, each `[<id>, [<field>, <value>, ...]]`, with bulk-string IDs, field names, and values.

## `XDEL`

### Request

```text
XDEL <key> <id> [<id> ...]
```

### Reply

Integer removed-entry count.

## `XGROUP`

### Request

```text
XGROUP CREATE <key> <group> <id>|$ [MKSTREAM]
XGROUP SETID <key> <group> <id>|$
XGROUP CREATECONSUMER <key> <group> <consumer>
XGROUP DELCONSUMER <key> <group> <consumer>
XGROUP DESTROY <key> <group>
```

### Reply

`CREATE` and `SETID` return simple string `OK`. Consumer creation returns an integer created indicator; consumer deletion returns an integer removed-pending count; destruction returns an integer destroyed indicator. Failure carriers are `ERR`, `BUSYGROUP`, and `NOGROUP`.

## `XINFO`

### Request

```text
XINFO STREAM <key>
XINFO GROUPS <key>
XINFO CONSUMERS <key> <group>
```

### Reply

`STREAM` is an alternating field/value array: `length` is an integer, `first-entry` and `last-entry` are entry arrays or null, `last-generated-id` is a bulk-string ID. An entry is `[<id>, [<field>, <value>, ...]]`, with bulk-string IDs, field names, and values. `GROUPS` and `CONSUMERS` return arrays of alternating records. Group fields read are `name` (bulk), `consumers` (integer), and `pending` (integer). Consumer fields read are `name` (bulk), `pending` (integer), and `idle` (integer milliseconds).

## `XLEN`

### Request

```text
XLEN <key>
```

### Reply

Integer stream length; refusal uses `ERR`.

## `XPENDING`

### Request

```text
XPENDING <key> <group> [<start> <end> <count>]
```

### Reply

Summary form: `[<pending-count>, <minimum-id>, <maximum-id>, [[<consumer>, <count-as-bulk>], ...]]`. Extended form: `[[<id>, <consumer>, <idle-milliseconds>, <delivery-count>], ...]`. IDs and consumer names are bulk strings; pending, idle, and delivery counts are integers.

## `XRANGE`

### Request

```text
XRANGE <key> <bound> <bound> [COUNT <count>]
```

### Reply

Array of entries, each `[<id>, [<field>, <value>, ...]]`, with bulk-string IDs, field names, and values. ID bounds use `<milliseconds>-<sequence>`, an ID prefixed by `(`, `-`, or `+`. Refusal uses `ERR`.

## `XREAD`

### Request

```text
XREAD [COUNT <count>] [BLOCK <milliseconds>] STREAMS <key> [<key> ...] <id> [<id> ...]
```

### Reply

Array of `[<stream-key>, [<entry>, ...]]` rows or null. Each entry is `[<id>, [<field>, <value>, ...]]`, with bulk-string IDs, field names, and values. Read positions are ID text or `$`.

## `XREADGROUP`

### Request

```text
XREADGROUP GROUP <group> <consumer> [COUNT <count>] [BLOCK <milliseconds>] [NOACK] STREAMS <key> [<key> ...] <id> [<id> ...]
```

### Reply

Array of `[<stream-key>, [<entry>, ...]]` rows. Each entry is `[<id>, [<field>, <value>, ...]]`, with bulk-string IDs, field names, and values. The entry array can be empty. Read positions include ID text and `>`.

## `XREVRANGE`

### Request

```text
XREVRANGE <key> <bound> <bound> [COUNT <count>]
```

### Reply

Array of entries, each `[<id>, [<field>, <value>, ...]]`, with bulk-string IDs, field names, and values. ID bounds use `<milliseconds>-<sequence>`, an ID prefixed by `(`, `-`, or `+`. Refusal uses `ERR`.

## `XTRIM`

### Request

```text
XTRIM <key> MAXLEN|MINID = <threshold>
```

### Reply

Integer removed-entry count.

## `ZADD`

### Request

```text
ZADD <key> [NX|XX] [GT|LT] [CH] [INCR] <score> <member> [<score> <member> ...]
```

### Reply

Integer member/change count, or with `INCR`, a numeric bulk string or null. Refusal uses `ERR`.

`NX` names absence, `XX` presence, `GT` a greater score, and `LT` a smaller score. `CH` selects change counting and `INCR` selects score increment.

## `ZCARD`

### Request

```text
ZCARD <key>
```

### Reply

Integer cardinality.

## `ZCOUNT`

### Request

```text
ZCOUNT <key> <bound> <bound>
```

### Reply

Integer count. Score bounds are numeric text with optional `(`.

## `ZDIFF`

### Request

```text
ZDIFF <numkeys> <key> [<key> ...] [WITHSCORES]
```

### Reply

Bulk-string member array, or alternating member/numeric-bulk-score array with `WITHSCORES`.

## `ZDIFFSTORE`

### Request

```text
ZDIFFSTORE <destination> <numkeys> <key> [<key> ...]
```

### Reply

Integer stored-member count.

## `ZINCRBY`

### Request

```text
ZINCRBY <key> <increment> <member>
```

### Reply

Numeric bulk-string score, or error `ERR`.

## `ZINTER`

### Request

```text
ZINTER <numkeys> <key> [<key> ...] [WEIGHTS <weight> ...] [AGGREGATE SUM|MIN|MAX] [WITHSCORES]
```

### Reply

Bulk-string member array, or alternating member/numeric-bulk-score array with `WITHSCORES`.

## `ZINTERSTORE`

### Request

```text
ZINTERSTORE <destination> <numkeys> <key> [<key> ...] [WEIGHTS <weight> ...] [AGGREGATE SUM|MIN|MAX]
```

### Reply

Integer stored-member count.

## `ZLEXCOUNT`

### Request

```text
ZLEXCOUNT <key> <bound> <bound>
```

### Reply

Integer count. Lex bounds use `[<bytes>`, `(<bytes>`, `-`, or `+`.

## `ZMSCORE`

### Request

```text
ZMSCORE <key> <member> [<member> ...]
```

### Reply

Array of numeric bulk-string scores or null in argument order.

## `ZPOPMAX`

### Request

```text
ZPOPMAX <key> [<count>]
```

### Reply

Alternating bulk-string member/numeric-bulk-score array.

## `ZPOPMIN`

### Request

```text
ZPOPMIN <key> [<count>]
```

### Reply

Alternating bulk-string member/numeric-bulk-score array.

## `ZRANGE`

### Request

```text
ZRANGE <key> <start> <stop> [BYSCORE|BYLEX] [REV] [LIMIT <offset> <count>] [WITHSCORES]
```

### Reply

Array of bulk-string members. With `WITHSCORES`: alternating member/numeric-bulk-score array. Score bounds use numeric text or infinity; `(<value>` is an exclusive bound. Lex bounds use `[<bytes>`, `(<bytes>`, `-`, or `+`.

## `ZRANGEBYLEX`

### Request

```text
ZRANGEBYLEX <key> <bound> <bound> [LIMIT <offset> <count>]
```

### Reply

Array of bulk-string members. Bounds use `[<bytes>`, `(<bytes>`, `-`, or `+`.

## `ZRANGEBYSCORE`

### Request

```text
ZRANGEBYSCORE <key> <bound> <bound> [LIMIT <offset> <count>]
```

### Reply

Array of bulk-string members. Bounds use numeric text or infinity, optionally prefixed by `(`.

## `ZRANGESTORE`

### Request

```text
ZRANGESTORE <destination> <source> <start> <stop> [BYSCORE|BYLEX] [REV] [LIMIT <offset> <count>]
```

### Reply

Integer stored-member count.

## `ZRANK`

### Request

```text
ZRANK <key> <member>
```

### Reply

Integer rank or null.

## `ZREM`

### Request

```text
ZREM <key> <member> [<member> ...]
```

### Reply

Integer removed-member count.

## `ZREMRANGEBYLEX`

### Request

```text
ZREMRANGEBYLEX <key> <start> <stop>
```

### Reply

Integer removed-member count.

## `ZREMRANGEBYRANK`

### Request

```text
ZREMRANGEBYRANK <key> <start> <stop>
```

### Reply

Integer removed-member count.

## `ZREMRANGEBYSCORE`

### Request

```text
ZREMRANGEBYSCORE <key> <start> <stop>
```

### Reply

Integer removed-member count.

## `ZREVRANGE`

### Request

```text
ZREVRANGE <key> <start> <stop> [WITHSCORES]
```

### Reply

Array of bulk-string members, or alternating member/numeric-bulk-score array with `WITHSCORES`.

## `ZREVRANGEBYLEX`

### Request

```text
ZREVRANGEBYLEX <key> <bound> <bound> [LIMIT <offset> <count>]
```

### Reply

Array of bulk-string members. Bounds use `[<bytes>`, `(<bytes>`, `-`, or `+`.

## `ZREVRANGEBYSCORE`

### Request

```text
ZREVRANGEBYSCORE <key> <bound> <bound> [LIMIT <offset> <count>]
```

### Reply

Array of bulk-string members. Bounds use numeric text or infinity, optionally prefixed by `(`.

## `ZREVRANK`

### Request

```text
ZREVRANK <key> <member>
```

### Reply

Integer rank or null.

## `ZSCORE`

### Request

```text
ZSCORE <key> <member>
```

### Reply

Numeric bulk-string score or null.

## `ZUNION`

### Request

```text
ZUNION <numkeys> <key> [<key> ...] [WEIGHTS <weight> ...] [AGGREGATE SUM|MIN|MAX] [WITHSCORES]
```

### Reply

Bulk-string member array, or alternating member/numeric-bulk-score array with `WITHSCORES`.

## `ZUNIONSTORE`

### Request

```text
ZUNIONSTORE <destination> <numkeys> <key> [<key> ...] [WEIGHTS <weight> ...] [AGGREGATE SUM|MIN|MAX]
```

### Reply

Integer stored-member count.

## `__keyspace@0__:`

Notification channel names use `__keyspace@0__:<key>` and `__keyevent@0__:<event>`. Pattern subscriptions use the corresponding `*` suffixes. Delivery is a `pmessage` array containing the subscribed pattern, concrete channel, and a bulk-string payload. The keyspace carrier's payload is the event name; the key-event carrier's payload is the key. Event labels read here are `set` and `del`.

## `backup`

`backup` is the saved-backup directory beneath the configured `dir`. Its contents are opaque. Backup removal leaves this directory absent or empty.

## `build/velnora`

### Invocation

```text
build/velnora [-c <configuration-file>] [--<setting> <value> ...]
```

The configuration file is a text file of whitespace-separated `<setting> <value>` directives, one per line. Runtime paths are supplied by the caller. `dir <directory>` identifies persistent data. `bind <host>`, `port <port>`, `unixsocket <path>`, and `tls-port <port>` name listener endpoints. `daemonize <value>`, `log-dir <destination>`, and `pidfile <path>` provide process/logging destinations; `log-dir stdout` selects stdout. `tls-cert-file <path>`, `tls-key-file <path>`, and `tls-ca-cert-file <path>` name PEM credential files.

The configuration names reached through file directives or long options are:

`max-backup-to-keep`, `maxclients`, `timeout`, `requirepass`, `masterauth`, `redis-databases`, `resp3-enabled`, `proto-max-bulk-len`, `tls-auth-clients`, `client-output-buffer-limit`, `hash-encoding-mode`, `hash-length-mode`, `slowlog-log-slower-than`, `slowlog-max-len`, `json-max-nesting-depth`, `lua-strict-key-accessing`, `workers`, `notify-keyspace-events`, `repl-namespace-enabled`, `slave-read-only`, `slaveof`, `db-name`, `rocksdb.wal_ttl_seconds`, `rocksdb.wal_size_limit_mb`, `cluster-enabled`, `histogram-bucket-boundaries`, `migrate-batch-size-kb`, and `migrate-batch-rate-limit-mb`.

Additional directive forms are `namespace.<name> <token>` and `rename-command <original-command> <replacement-command>`. An empty replacement is written as `""`. A rewritten configuration remains a text configuration at the supplied `-c` path. `histogram-bucket-boundaries` takes comma-separated decimal boundaries; `client-output-buffer-limit` takes whitespace-separated `<class> <hard-bytes> <soft-bytes> <soft-seconds>` records, with class names `normal`, `slave`, and `pubsub`. The `slaveof` value is `<host> <port>` or an empty string. Boolean setting values use `yes` and `no`; `tls-auth-clients` also has the spelling `optional`. `hash-encoding-mode` takes `legacy` or `field-expiration`; `hash-length-mode` takes `accurate` or `approximate`. `notify-keyspace-events` takes a concatenated flag string: `K` and `E` select keyspace and key-event channels; `$` and `g` select string and generic event categories.

`rocksdb.wal_ttl_seconds <seconds>` supplies the history age retention control, and `rocksdb.wal_size_limit_mb <mebibytes>` supplies the history size retention control; both arguments are decimal integers.

For `tls-auth-clients`, `yes` names the required-certificate policy, `optional` the optional-certificate policy, and `no` the unrequested-certificate policy.

## `db`

`db` is the persistent database directory beneath the configured `dir`. Its contents are opaque. A stopped instance can receive a saved backup directory at this path and then be started with its configured data directory.

## `velnora2redis`

### Invocation and configuration

```text
build/velnora2redis -c <configuration-file>
```

The exporter is a foreground process when its text configuration contains `daemonize no`. The configuration uses one whitespace-separated directive per line:

```text
data-dir <source-directory>
output-dir <output-directory>
namespace.<name> <destination-host> <destination-port>
```

`data-dir` names the server's data directory. `output-dir` names a writable export/progress directory reused when restarting the exporter. `namespace.<name>` names the source namespace and the destination Redis endpoint. The default namespace is addressed by the name `__namespace`. The destination is reached through Redis RESP commands and replies.

## `redis.call`

### Lua entry

`redis.call(<command>, <argument>, ...)` is available in scripts and registered functions. Arguments name the database command and its request arguments. The result is a Lua representation of that command's reply, usable as a script/function result; a command error becomes an execution error returned through the enclosing invocation.

## `redis.register_function`

### Lua entry

`redis.register_function(<name>, <callback>)` and `redis.register_function(<name>, <callback>, {'no-writes'})` appear in library source. A callback has signature `function(keys, args)`; `keys` and `args` are one-based Lua arrays of the declared key strings and supplied argument strings. The name is subsequently used with `FCALL` or `FCALL_RO`.
