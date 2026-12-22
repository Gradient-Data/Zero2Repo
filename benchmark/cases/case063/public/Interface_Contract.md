# Interface Contract

The product root is `/app`. The command-line executable is `/app/target/release/quorvex`; invoke it with the grammar project as the working directory when a command takes its project from the current directory.

Command text and JSON use UTF-8. `stdout` carries command results and `stderr` carries diagnostics, with command-specific channels stated below. Status `0` represents completed command execution; command failures use a nonzero status.

The native runtime shared library is `/app/libquorvex.so`. C and C++ consumers include `<quorvex/api.h>` from `/app/lib/include` and link against that library. Generated parser and scanner source headers use `quorvex/parser.h` and `quorvex/alloc.h`.

Rust packages are `quorvex` at `/app/lib`, `quorvex-language` at `/app/crates/language`, `quorvex-highlight` at `/app/crates/highlight`, and `quorvex-tags` at `/app/crates/tags`. Their import roots are `quorvex`, `quorvex_language`, `quorvex_highlight`, and `quorvex_tags`. The `quorvex` package accepts the `wasm` Cargo feature.

The JavaScript ES module `/app/lib/binding_web/web-quorvex.js` exports `Parser`, `Language`, and `Query`.

`TSSymbol`, `TSFieldId`, and `TSStateId` are unsigned 16-bit C types.

Child indices and query pattern/capture indices are zero-based array positions. Node-kind enumeration uses identities from zero through the symbol count minus one. Field enumeration uses identities from one through the field count; field identity zero denotes absence.

Parsing-state identities range from zero through the parsing-state count minus one.

## `Query`

```typescript
new Query(language: Language, source: string)
query.matches(node: Node): QueryMatch[]
query.predicatesForPattern(patternIndex: number): QueryPredicate[]
```

Construction failure throws an exception.

Each match has a `captures` array whose elements have a `node: Node` and `name: string` (capture name). `setProperties`, `assertedProperties`, and `refutedProperties` are arrays indexed by pattern; each element is a map from property names to string values or `null` when no value is supplied. A `QueryPredicate` has an `operator` string and an `operands` array. An operand is `{type: 'capture', name: string}` or `{type: 'string', value: string}`.

The query source also accepts the operators `#any-eq?`, `#any-not-eq?`, `#any-match?`, and `#any-not-match?`.

## `ts_node_child`

```c
TSNode ts_node_child(TSNode self, uint32_t child_index);
```

Takes a node and a `uint32_t` child index. Returns the indexed visible child as `TSNode`, or a null node for absence.

## `ts_node_child_by_field_id`

```c
TSNode ts_node_child_by_field_id(TSNode self, TSFieldId field_id);
```

Takes a `TSFieldId`. Returns the field's child as `TSNode`, or a null node for absence.

## `ts_node_child_by_field_name`

```c
TSNode ts_node_child_by_field_name( TSNode self, const char *name, uint32_t name_length );
```

Takes a field-name byte string and its byte length. Returns the field's child as `TSNode`, or a null node for absence.

## `ts_node_child_count`

```c
uint32_t ts_node_child_count(TSNode self);
```

Returns the count of immediate visible children as `uint32_t`.

## `ts_node_descendant_count`

```c
uint32_t ts_node_descendant_count(TSNode self);
```

Returns the count of visible nodes in the subtree as `uint32_t`.

## `ts_node_descendant_for_byte_range`

```c
TSNode ts_node_descendant_for_byte_range(TSNode self, uint32_t start, uint32_t end);
```

Takes start and end byte offsets. Returns the selected descendant as `TSNode`, or a null node for absence.

## `ts_node_descendant_for_point_range`

```c
TSNode ts_node_descendant_for_point_range(TSNode self, TSPoint start, TSPoint end);
```

Takes start and end `TSPoint` values. Returns the selected descendant as `TSNode`, or a null node for absence.

## `ts_node_edit`

```c
void ts_node_edit(TSNode *self, const TSInputEdit *edit);
```

Takes pointers to the retained `TSNode` value and `TSInputEdit`; updates that value in place and returns `void`.

## `ts_node_end_byte`

```c
uint32_t ts_node_end_byte(TSNode self);
```

Returns the node's end source byte offset as `uint32_t`.

## `ts_node_end_point`

```c
TSPoint ts_node_end_point(TSNode self);
```

Returns the node's end source position as a `TSPoint` value.

## `ts_node_eq`

```c
bool ts_node_eq(TSNode self, TSNode other);
```

Takes two `TSNode` values and returns a `bool` indicating node identity equality.

## `ts_node_field_name_for_child`

```c
const char *ts_node_field_name_for_child(TSNode self, uint32_t child_index);
```

Takes a child index. Returns the associated field name as a borrowed NUL-terminated `const char *`, or `NULL` for absence.

## `ts_node_field_name_for_named_child`

```c
const char *ts_node_field_name_for_named_child(TSNode self, uint32_t named_child_index);
```

Takes a child index. Returns the associated field name as a borrowed NUL-terminated `const char *`, or `NULL` for absence.

## `ts_node_grammar_symbol`

```c
TSSymbol ts_node_grammar_symbol(TSNode self);
```

Returns the node's original grammar kind identity as an unsigned 16-bit identity.

## `ts_node_grammar_type`

```c
const char *ts_node_grammar_type(TSNode self);
```

Returns the node's original grammar kind name as a borrowed NUL-terminated `const char *`.

## `ts_node_has_error`

```c
bool ts_node_has_error(TSNode self);
```

Returns a `bool` indicating whether the subtree contains a syntax error.

## `ts_node_is_error`

```c
bool ts_node_is_error(TSNode self);
```

Returns a `bool` indicating whether this node is a syntax-error node.

## `ts_node_is_extra`

```c
bool ts_node_is_extra(TSNode self);
```

Returns a `bool` indicating extra-token status.

## `ts_node_is_missing`

```c
bool ts_node_is_missing(TSNode self);
```

Returns a `bool` indicating missing-token status.

## `ts_node_is_named`

```c
bool ts_node_is_named(TSNode self);
```

Returns a `bool` indicating named status.

## `ts_node_is_null`

```c
bool ts_node_is_null(TSNode self);
```

Returns a `bool` indicating absence of a node.

## `ts_node_language`

```c
const TSLanguage *ts_node_language(TSNode self);
```

Returns the node's language as a `const TSLanguage *`.

## `ts_node_named_child`

```c
TSNode ts_node_named_child(TSNode self, uint32_t child_index);
```

Takes a node and a `uint32_t` child index. Returns the indexed named child as `TSNode`, or a null node for absence.

## `ts_node_named_child_count`

```c
uint32_t ts_node_named_child_count(TSNode self);
```

Returns the count of immediate named children as `uint32_t`.

## `ts_node_named_descendant_for_byte_range`

```c
TSNode ts_node_named_descendant_for_byte_range(TSNode self, uint32_t start, uint32_t end);
```

Takes start and end byte offsets. Returns the selected descendant as `TSNode`, or a null node for absence.

## `ts_node_next_named_sibling`

```c
TSNode ts_node_next_named_sibling(TSNode self);
```

Returns the following named sibling as `TSNode`, or a null node for absence.

## `ts_node_next_parse_state`

```c
TSStateId ts_node_next_parse_state(TSNode self);
```

Returns the node's parsing state after the construct as an unsigned 16-bit identity.

## `ts_node_next_sibling`

```c
TSNode ts_node_next_sibling(TSNode self);
```

Returns the following sibling as `TSNode`, or a null node for absence.

## `ts_node_parent`

```c
TSNode ts_node_parent(TSNode self);
```

Returns the parent as `TSNode`, or a null node for absence.

## `ts_node_parse_state`

```c
TSStateId ts_node_parse_state(TSNode self);
```

Returns the node's parsing state before the construct as an unsigned 16-bit identity.

## `ts_node_prev_named_sibling`

```c
TSNode ts_node_prev_named_sibling(TSNode self);
```

Returns the preceding named sibling as `TSNode`, or a null node for absence.

## `ts_node_prev_sibling`

```c
TSNode ts_node_prev_sibling(TSNode self);
```

Returns the preceding sibling as `TSNode`, or a null node for absence.

## `ts_node_start_byte`

```c
uint32_t ts_node_start_byte(TSNode self);
```

Returns the node's start source byte offset as `uint32_t`.

## `ts_node_start_point`

```c
TSPoint ts_node_start_point(TSNode self);
```

Returns the node's start source position as a `TSPoint` value.

## `ts_node_symbol`

```c
TSSymbol ts_node_symbol(TSNode self);
```

Returns the node's displayed kind identity as an unsigned 16-bit identity.

## `ts_node_type`

```c
const char *ts_node_type(TSNode self);
```

Returns the node's displayed kind name as a borrowed NUL-terminated `const char *`.

## `ts_parser_delete`

```c
void ts_parser_delete(TSParser *self);
```

Releases the supplied parser handle; returns `void`.

## `ts_parser_included_ranges`

```c
const TSRange *ts_parser_included_ranges( const TSParser *self, uint32_t *count );
```

Returns a borrowed pointer to the parser's `TSRange` array and writes its element count to `count`.

## `ts_parser_new`

```c
TSParser *ts_parser_new(void);
```

Returns a new `TSParser *` handle.

## `ts_parser_parse_string`

```c
TSTree *ts_parser_parse_string( TSParser *self, const TSTree *old_tree, const char *string, uint32_t length );
```

Takes source bytes and their byte length. `old_tree` is either `NULL` or a previous `TSTree *`. Returns a `TSTree *`; `NULL` denotes no completed tree.

## `ts_parser_parse_string_encoding`

```c
TSTree *ts_parser_parse_string_encoding( TSParser *self, const TSTree *old_tree, const char *string, uint32_t length, TSInputEncoding encoding );
```

Takes source bytes, their byte length, and a `TSInputEncoding`. `old_tree` accepts `NULL`. Returns a `TSTree *`; `NULL` denotes no completed tree.

## `ts_parser_parse_with_options`

```c
TSTree* ts_parser_parse_with_options( TSParser *self, const TSTree *old_tree, TSInput input, TSParseOptions parse_options );
```

Takes a `TSInput` and `TSParseOptions` by value. `old_tree` accepts `NULL`. Returns a `TSTree *`; `NULL` denotes no completed tree, including cancellation.

## `ts_parser_reset`

```c
void ts_parser_reset(TSParser *self);
```

Takes a parser handle; returns `void`.

## `ts_parser_set_included_ranges`

```c
bool ts_parser_set_included_ranges( TSParser *self, const TSRange *ranges, uint32_t count );
```

Takes a pointer to a `TSRange` array and its element count. Returns `true` for an assigned selection and `false` for refusal.

## `ts_parser_set_language`

```c
bool ts_parser_set_language(TSParser *self, const TSLanguage *language);
```

Takes a parser and a language pointer. Returns `true` for successful assignment and `false` for refusal.

## `ts_point_edit`

```c
void ts_point_edit(TSPoint *point, uint32_t *point_byte, const TSInputEdit *edit);
```

Takes pointers to a `TSPoint`, its `uint32_t` byte offset, and a `TSInputEdit`; updates the point and offset in place and returns `void`.

## `ts_range_edit`

```c
void ts_range_edit(TSRange *range, const TSInputEdit *edit);
```

Takes pointers to a `TSRange` and a `TSInputEdit`; updates the range in place and returns `void`.

## `ts_tree_copy`

```c
TSTree *ts_tree_copy(const TSTree *self);
```

Returns another owned `TSTree *` handle for the supplied tree.

## `ts_tree_delete`

```c
void ts_tree_delete(TSTree *self);
```

Releases the supplied tree handle; returns `void`.

## `ts_tree_edit`

```c
void ts_tree_edit(TSTree *self, const TSInputEdit *edit);
```

Takes a mutable tree handle and a pointer to `TSInputEdit`. The edited tree is observed through its node accessors; returns `void`.

## `ts_tree_get_changed_ranges`

```c
TSRange *ts_tree_get_changed_ranges( const TSTree *old_tree, const TSTree *new_tree, uint32_t *length );
```

Takes old and new tree handles. Returns a `TSRange *` array and writes its element count to `length`. The caller releases the array with `free`.

## `ts_tree_included_ranges`

```c
TSRange *ts_tree_included_ranges(const TSTree *self, uint32_t *length);
```

Returns a `TSRange *` array describing the tree's selection and writes its element count to `length`. The caller releases the array with `free`.

## `ts_tree_print_dot_graph`

```c
void ts_tree_print_dot_graph(const TSTree *self, int file_descriptor);
```

Writes a DOT graph to the supplied open file descriptor and returns `void`. Visible-node vertices carry their kind in `label`; directed paths express visible-node ancestry. The root vertex has a `tooltip` line `range: <start> - <end>` containing decimal source byte endpoints.

## `ts_tree_root_node`

```c
TSNode ts_tree_root_node(const TSTree *self);
```

Returns the tree's root as a `TSNode` value.

## `ts_node_named_descendant_for_point_range`

```c
TSNode ts_node_named_descendant_for_point_range(TSNode self, TSPoint start, TSPoint end);
```

Takes start and end `TSPoint` values. Returns the selected descendant as `TSNode`, or a null node for absence.

## `ts_node_first_child_for_byte`

```c
TSNode ts_node_first_child_for_byte(TSNode self, uint32_t byte);
```

Takes a byte offset. Returns the selected child as `TSNode`, or a null node for absence.

## `ts_node_first_named_child_for_byte`

```c
TSNode ts_node_first_named_child_for_byte(TSNode self, uint32_t byte);
```

Takes a byte offset. Returns the selected child as `TSNode`, or a null node for absence.

## `ts_node_string`

```c
char *ts_node_string(TSNode self);
```

Returns an owned NUL-terminated `char *` containing an S-expression. Parentheses delimit nodes; the first atom is the kind, nested expressions are children, and `<field>:` precedes an assigned child. The caller releases the string with `free`.

## `ts_tree_cursor_new`

```c
TSTreeCursor ts_tree_cursor_new(TSNode node);
```

Takes a starting `TSNode`; returns a `TSTreeCursor` value.

## `ts_tree_cursor_copy`

```c
TSTreeCursor ts_tree_cursor_copy(const TSTreeCursor *cursor);
```

Takes a cursor pointer and returns another `TSTreeCursor` value.

## `ts_tree_cursor_delete`

```c
void ts_tree_cursor_delete(TSTreeCursor *self);
```

Takes a mutable cursor pointer; releases its resources and returns `void`.

## `ts_tree_cursor_reset`

```c
void ts_tree_cursor_reset(TSTreeCursor *self, TSNode node);
```

Takes a mutable cursor pointer and a `TSNode`; returns `void`.

## `ts_tree_cursor_reset_to`

```c
void ts_tree_cursor_reset_to(TSTreeCursor *dst, const TSTreeCursor *src);
```

Takes destination and source cursor pointers; returns `void`.

## `ts_tree_cursor_current_node`

```c
TSNode ts_tree_cursor_current_node(const TSTreeCursor *self);
```

Returns the current node as `TSNode`.

## `ts_tree_cursor_current_field_name`

```c
const char *ts_tree_cursor_current_field_name(const TSTreeCursor *self);
```

Returns the current field name as a borrowed NUL-terminated `const char *`, or `NULL` for absence.

## `ts_tree_cursor_current_field_id`

```c
TSFieldId ts_tree_cursor_current_field_id(const TSTreeCursor *self);
```

Returns the current `TSFieldId`, with `0` denoting absence.

## `ts_tree_cursor_current_depth`

```c
uint32_t ts_tree_cursor_current_depth(const TSTreeCursor *self);
```

Returns the traversal depth as `uint32_t`.

## `ts_tree_cursor_current_descendant_index`

```c
uint32_t ts_tree_cursor_current_descendant_index(const TSTreeCursor *self);
```

Returns the descendant position as `uint32_t`.

## `ts_tree_cursor_goto_descendant`

```c
void ts_tree_cursor_goto_descendant(TSTreeCursor *self, uint32_t goal_descendant_index);
```

Takes a mutable cursor pointer and a descendant index; returns `void`.

## `ts_tree_cursor_goto_first_child_for_byte`

```c
int64_t ts_tree_cursor_goto_first_child_for_byte(TSTreeCursor *self, uint32_t goal_byte);
```

Returns the selected child index as `int64_t`, or `-1` for absence.

## `ts_tree_cursor_goto_first_child_for_point`

```c
int64_t ts_tree_cursor_goto_first_child_for_point(TSTreeCursor *self, TSPoint goal_point);
```

Returns the selected child index as `int64_t`, or `-1` for absence.

## `ts_tree_cursor_goto_parent`

```c
bool ts_tree_cursor_goto_parent(TSTreeCursor *self);
```

Takes a mutable cursor pointer. Returns `true` for a completed move and `false` for an unavailable move.

## `ts_tree_cursor_goto_first_child`

```c
bool ts_tree_cursor_goto_first_child(TSTreeCursor *self);
```

Takes a mutable cursor pointer. Returns `true` for a completed move and `false` for an unavailable move.

## `ts_tree_cursor_goto_last_child`

```c
bool ts_tree_cursor_goto_last_child(TSTreeCursor *self);
```

Takes a mutable cursor pointer. Returns `true` for a completed move and `false` for an unavailable move.

## `ts_tree_cursor_goto_next_sibling`

```c
bool ts_tree_cursor_goto_next_sibling(TSTreeCursor *self);
```

Takes a mutable cursor pointer. Returns `true` for a completed move and `false` for an unavailable move.

## `ts_tree_cursor_goto_previous_sibling`

```c
bool ts_tree_cursor_goto_previous_sibling(TSTreeCursor *self);
```

Takes a mutable cursor pointer. Returns `true` for a completed move and `false` for an unavailable move.

## `ts_language_symbol_count`

```c
uint32_t ts_language_symbol_count(const TSLanguage *self);
```

Returns the node-kind count as `uint32_t`.

## `ts_language_field_count`

```c
uint32_t ts_language_field_count(const TSLanguage *self);
```

Returns the field-name count as `uint32_t`.

## `ts_language_state_count`

```c
uint32_t ts_language_state_count(const TSLanguage *self);
```

Returns the parsing-state count as `uint32_t`.

## `ts_language_abi_version`

```c
uint32_t ts_language_abi_version(const TSLanguage *self);
```

Returns the language's parser ABI version as `uint32_t`.

## `ts_language_name`

```c
const char *ts_language_name(const TSLanguage *self);
```

Returns the language name as a borrowed NUL-terminated `const char *`, or `NULL` for absent metadata.

## `ts_language_metadata`

```c
const TSLanguageMetadata *ts_language_metadata(const TSLanguage *self);
```

Returns a borrowed pointer to `TSLanguageMetadata`, or `NULL` for absent metadata.

## `ts_language_symbol_name`

```c
const char *ts_language_symbol_name(const TSLanguage *self, TSSymbol symbol);
```

Returns a borrowed NUL-terminated kind-name string, or `NULL` for absence.

## `ts_language_symbol_for_name`

```c
TSSymbol ts_language_symbol_for_name( const TSLanguage *self, const char *string, uint32_t length, bool is_named );
```

Takes a kind-name byte string, its byte length, and the named-status boolean. Returns a `TSSymbol`, with `0` denoting failed lookup.

## `ts_language_symbol_type`

```c
TSSymbolType ts_language_symbol_type(const TSLanguage *self, TSSymbol symbol);
```

Returns `TSSymbolType`: `TSSymbolTypeRegular = 0` (named), `TSSymbolTypeAnonymous = 1` (anonymous), `TSSymbolTypeSupertype = 2` (supertype), or `TSSymbolTypeAuxiliary = 3` (hidden auxiliary).

## `ts_language_field_name_for_id`

```c
const char *ts_language_field_name_for_id(const TSLanguage *self, TSFieldId id);
```

Returns a borrowed NUL-terminated field-name string, or `NULL` for absence.

## `ts_language_field_id_for_name`

```c
TSFieldId ts_language_field_id_for_name(const TSLanguage *self, const char *name, uint32_t name_length);
```

Takes a field-name byte string and its byte length. Returns a `TSFieldId`, with `0` denoting failed lookup.

## `ts_language_supertypes`

```c
const TSSymbol *ts_language_supertypes(const TSLanguage *self, uint32_t *length);
```

Returns a borrowed `TSSymbol` array and writes its element count to `length`.

## `ts_language_subtypes`

```c
const TSSymbol *ts_language_subtypes( const TSLanguage *self, TSSymbol supertype, uint32_t *length );
```

Takes a supertype identity. Returns a borrowed `TSSymbol` array and writes its element count to `length`.

## `ts_language_next_state`

```c
TSStateId ts_language_next_state(const TSLanguage *self, TSStateId state, TSSymbol symbol);
```

Takes a language, `TSStateId`, and `TSSymbol`. Returns the successor `TSStateId`.

## `ts_lookahead_iterator_new`

```c
TSLookaheadIterator *ts_lookahead_iterator_new(const TSLanguage *self, TSStateId state);
```

Returns a `TSLookaheadIterator *`, or `NULL` for refused creation.

## `ts_lookahead_iterator_delete`

```c
void ts_lookahead_iterator_delete(TSLookaheadIterator *self);
```

Releases the iterator handle; returns `void`.

## `ts_lookahead_iterator_next`

```c
bool ts_lookahead_iterator_next(TSLookaheadIterator *self);
```

Returns `true` for a next symbol and `false` for exhaustion.

## `ts_lookahead_iterator_reset_state`

```c
bool ts_lookahead_iterator_reset_state(TSLookaheadIterator *self, TSStateId state);
```

Returns `true` for successful reset and `false` for refusal.

## `ts_lookahead_iterator_current_symbol`

```c
TSSymbol ts_lookahead_iterator_current_symbol(const TSLookaheadIterator *self);
```

Returns the current symbol as `TSSymbol`.

## `ts_lookahead_iterator_current_symbol_name`

```c
const char *ts_lookahead_iterator_current_symbol_name(const TSLookaheadIterator *self);
```

Returns the current symbol name as a borrowed NUL-terminated `const char *`.

## `ts_query_new`

```c
TSQuery *ts_query_new( const TSLanguage *language, const char *source, uint32_t source_len, uint32_t *error_offset, TSQueryError *error_type );
```

Takes a language pointer and query-source bytes with their byte length. Returns a `TSQuery *`. A rejected query is represented by `NULL`, with byte location and category written through `error_offset` and `error_type`.

## `ts_query_delete`

```c
void ts_query_delete(TSQuery *self);
```

Releases the query handle; returns `void`.

## `ts_query_cursor_new`

```c
TSQueryCursor *ts_query_cursor_new(void);
```

Returns a new `TSQueryCursor *` handle.

## `ts_query_cursor_delete`

```c
void ts_query_cursor_delete(TSQueryCursor *self);
```

Releases the cursor handle; returns `void`.

## `ts_query_cursor_exec`

```c
void ts_query_cursor_exec(TSQueryCursor *self, const TSQuery *query, TSNode node);
```

Takes a mutable cursor, a query, and a starting `TSNode`; returns `void`.

## `ts_query_cursor_next_match`

```c
bool ts_query_cursor_next_match(TSQueryCursor *self, TSQueryMatch *match);
```

Returns `true` and writes a `TSQueryMatch` through `match` for a result; returns `false` for exhaustion.

## `ts_query_string_count`

```c
uint32_t ts_query_string_count(const TSQuery *self);
```

Returns the query's literal-string count as `uint32_t`.

## `ts_query_string_value_for_id`

```c
const char *ts_query_string_value_for_id( const TSQuery *self, uint32_t index, uint32_t *length );
```

Returns a borrowed `const char *` for the requested string identity and writes its byte length through `length`.

## `ts_query_capture_name_for_id`

```c
const char *ts_query_capture_name_for_id( const TSQuery *self, uint32_t index, uint32_t *length );
```

Returns a borrowed `const char *` for the requested capture identity and writes its byte length through `length`.

## `ts_query_predicates_for_pattern`

```c
const TSQueryPredicateStep *ts_query_predicates_for_pattern( const TSQuery *self, uint32_t pattern_index, uint32_t *step_count );
```

Takes a pattern index. Returns a borrowed `TSQueryPredicateStep` array and writes its element count through `step_count`.

## `ts_query_cursor_set_byte_range`

```c
bool ts_query_cursor_set_byte_range(TSQueryCursor *self, uint32_t start_byte, uint32_t end_byte);
```

Takes start and end source locations. Returns `true` for an accepted restriction and `false` for refusal.

## `ts_query_cursor_set_containing_byte_range`

```c
bool ts_query_cursor_set_containing_byte_range(TSQueryCursor *self, uint32_t start_byte, uint32_t end_byte);
```

Takes start and end source locations. Returns `true` for an accepted restriction and `false` for refusal.

## `ts_query_cursor_set_point_range`

```c
bool ts_query_cursor_set_point_range(TSQueryCursor *self, TSPoint start_point, TSPoint end_point);
```

Takes start and end source locations. Returns `true` for an accepted restriction and `false` for refusal.

## `ts_query_cursor_set_containing_point_range`

```c
bool ts_query_cursor_set_containing_point_range(TSQueryCursor *self, TSPoint start_point, TSPoint end_point);
```

Takes start and end source locations. Returns `true` for an accepted restriction and `false` for refusal.

## `TSNode`

```c
typedef struct TSNode {
  uint32_t context[4];
  const void *id;
  const TSTree *tree;
} TSNode;
```

`context`, `id`, and `tree` are opaque ABI storage.

## `TSTreeCursor`

```c
typedef struct TSTreeCursor {
  const void *tree;
  const void *id;
  uint32_t context[3];
} TSTreeCursor;
```

`tree`, `id`, and `context` are opaque ABI storage.

## `TSPoint`

```c
typedef struct TSPoint {
  uint32_t row;
  uint32_t column;
} TSPoint;
```

`row` and `column` carry the source position.

## `TSRange`

```c
typedef struct TSRange {
  TSPoint start_point;
  TSPoint end_point;
  uint32_t start_byte;
  uint32_t end_byte;
} TSRange;
```

The members carry the start and end in point and byte forms.

## `TSInputEdit`

```c
typedef struct TSInputEdit {
  uint32_t start_byte;
  uint32_t old_end_byte;
  uint32_t new_end_byte;
  TSPoint start_point;
  TSPoint old_end_point;
  TSPoint new_end_point;
} TSInputEdit;
```

The members carry the edit start, former end, and replacement end in byte and point forms.

## `TSInput`

```c
typedef struct TSInput {
  void *payload;
  const char *(*read)(void *payload, uint32_t byte_index, TSPoint position, uint32_t *bytes_read);
  TSInputEncoding encoding;
  TSDecodeFunction decode;
} TSInput;
```

`payload` is caller data supplied to `read`. The reader receives a requested byte offset and point and returns a borrowed byte buffer, writing its length through `bytes_read`; zero length signals end of input. `encoding` selects the encoding. `decode` has type `uint32_t (*)(const uint8_t *, uint32_t, int32_t *)`: it returns the consumed byte count and writes the decoded code point.

## `TSParseOptions`

```c
typedef struct TSParseOptions {
  void *payload;
  bool (*progress_callback)(TSParseState *state);
} TSParseOptions;
```

`payload` is caller data. `progress_callback` is nullable; its argument is a `TSParseState *`, and its boolean return is the cancellation request.

## `TSParseState`

```c
typedef struct TSParseState {
  void *payload;
  uint32_t current_byte_offset;
  bool has_error;
} TSParseState;
```

`payload` carries caller data. `current_byte_offset` reports the current source byte location; `has_error` reports whether a syntax error has been encountered.

## `TSLanguageMetadata`

```c
typedef struct TSLanguageMetadata {
  uint8_t major_version;
  uint8_t minor_version;
  uint8_t patch_version;
} TSLanguageMetadata;
```

Members carry the major, minor, and patch release components in that ABI order.

## `TSQueryCapture`

```c
typedef struct TSQueryCapture {
  TSNode node;
  uint32_t index;
} TSQueryCapture;
```

`node` is the captured node; `index` is its capture identity.

## `TSQueryMatch`

```c
typedef struct TSQueryMatch {
  uint32_t id;
  uint16_t pattern_index;
  uint16_t capture_count;
  const TSQueryCapture *captures;
} TSQueryMatch;
```

`id` identifies the match. `pattern_index` identifies the matching pattern. `capture_count` gives the element count of the borrowed `captures` array.

## `TSQueryPredicateStep`

```c
typedef struct TSQueryPredicateStep {
  TSQueryPredicateStepType type;
  uint32_t value_id;
} TSQueryPredicateStep;
```

`type` is `0` for the end of a condition, `1` for a capture reference, or `2` for a string value. `value_id` identifies that capture or string in the query.

## `TSInputEncoding`

```c
typedef enum TSInputEncoding {
  TSInputEncodingUTF8 = 0,
  TSInputEncodingUTF16LE = 1,
  TSInputEncodingUTF16BE = 2,
  TSInputEncodingCustom = 3
} TSInputEncoding;
```

The enum selects UTF-8, UTF-16 little endian, UTF-16 big endian, or caller-provided decoding, respectively.

## `quorvex build`

```text
quorvex build --output <file> [--wasm] <grammar-directory>
```

`--output` names the native library or Wasm module file. `--wasm` selects the Wasm artifact form. The project source paths are `src/parser.c` and, for a supplied scanner, `src/scanner.c`. Build diagnostics are on stderr; a build failure has nonzero status.

`QUORVEX_WASI_SDK_PATH` supplies the filesystem path of the local WASI SDK.

## `quorvex generate`

```text
quorvex generate [--output <directory>] [--abi <version>] [--no-parser] [--js-runtime <executable>] [--json-summary] [<grammar-file>]
```

`<grammar-file>` is a JavaScript grammar or a structured JSON grammar. The project grammar path is `grammar.js` when no positional path is supplied. `--output` names the generated source directory; the project path is `src`. `--abi` names the generated parser ABI target. `--js-runtime` names a JavaScript executable. `--no-parser` requests the descriptions-only output form. The node-description output is `node-types.json`. JavaScript grammar export is `grammar.json`. Parser-source output consists of `parser.c` and the headers `quorvex/parser.h` and `quorvex/alloc.h`.

With `--json-summary`, the generation report is a JSON object on stderr with an `error` member. `null` denotes no generation error; a non-null value carries generation error information. JavaScript evaluation failures can instead carry non-JSON diagnostic text on stderr. A generation failure has nonzero exit status.

For a grammar conflict, the non-null `error` value contains the name of each conflicting grammar rule as a JSON string value at some depth within it.

## `quorvex parse`

```text
quorvex parse [--config-path <file>] [--lib-path <library>] [--lang-name <name>] [--scope <scope>] [--rebuild] [--no-ranges] [--encoding <encoding>] [--paths <file>] [--edits <edit> ...] [--cst] [--xml] [--] [<source-path-or-pattern> ...]
```

`--config-path` names a configuration file. `--lib-path` names a parser library and `--lang-name` its language identity. `--scope` carries a scope identifier. `--rebuild` requests a rebuild. Positional arguments carry source paths or filename patterns; `--paths` names a text file with one source path per line. Source bytes can also be supplied on stdin. The encoding spellings are `utf8` and `utf16-le`. Selection, input-reading, rebuild, and malformed-edit failures have nonzero status and diagnostics on stderr; a syntax-error parse has nonzero status while its tree remains on stdout.

Tree text is written to stdout as parenthesized S-expressions with node-kind atoms, nested children, and `<field>:` prefixes. `ERROR` labels syntax-error nodes. A missing-token entry is `(MISSING <kind>)` for a named kind or `(MISSING "<kind>")` for an anonymous kind. The `--no-ranges` form omits coordinate annotations. The coordinate-bearing form appends `[<start-row>, <start-column>] - [<end-row>, <end-column>]` to the kind, with decimal integers. Multiple input trees are consecutive tree expressions.

Each `--edits` argument is a string of the form `<position> <delete-count> <inserted-text>`. Positions and deletion lengths are decimal byte offsets/counts; inserted text occupies the remainder, which can be empty. `--` separates edit arguments from positional source paths.

With `--cst`, stdout contains indented records of the form `<start-row>:<start-column> - <end-row>:<end-column><indent><content>`. The indentation expresses parent/child nesting. A named-node content is `[<field>: ]<kind>` and a named leaf appends a space and backtick-delimited source text. An anonymous-node content is a double-quoted kind. ANSI SGR styling can surround these tokens.

With `--xml`, stdout is an XML document rooted at `sources`, containing `source` elements whose `name` attribute is the source path and whose child is the document node. A named node is an element named by its kind, with decimal attributes `srow`, `scol`, `erow`, and `ecol`. An assigned field is carried by the `field` attribute. Leaf text and anonymous source tokens are XML character content, including child tails.

## `quorvex dump-languages`

```text
quorvex dump-languages --config-path <file>
```

The result is on stderr, as blank-line-separated records. Each relevant field occupies a line `<label>: <value>`. The labels are `name` (language identity), `scope` (scope identifier), `parser` (grammar source directory), and `file_types` (a JSON array of filename associations). Configuration failure has nonzero status and diagnostics on stderr.

## `quorvex init-config`

```text
quorvex init-config
```

Writes the user configuration JSON file at `<XDG_CONFIG_HOME>/quorvex/config.json`.

## `config.json`

The user configuration is a JSON object. `parser-directories` is an array of directory-path strings. `theme` is an object keyed by highlight-category strings; a style value is either a color-name string or an object with `color` (color-name string) and `bold` (boolean).

## `quorvex query`

```text
quorvex query --config-path <file> [--captures] [--scope <scope>] [--lib-path <library> --lang-name <language>] [--rebuild] <query-file> <source-file>
```

Results are on stdout. The first line is the source path. In match mode, each match begins with an indented pattern line followed by capture records:

```text
pattern: <pattern-index>
capture: <capture-index> - <capture-name>, start: (<row>, <column>), end: (<row>, <column>), text: `<captured-text>`
```

A multiline capture in match mode has the form `capture: <capture-name>, start: (<row>, <column>), end: (<row>, <column>)`.

With `--captures`, each record has this form:

```text
pattern: <pattern-index>, capture: <capture-index> - <capture-name>, start: (<row>, <column>), end: (<row>, <column>), text: `<captured-text>`
```

In capture mode, `<captured-text>` can include literal line breaks.

The indices and coordinates are decimal integers. Query failures have nonzero status and diagnostics on stderr.

## `quorvex highlight`

```text
quorvex highlight --config-path <file> [--html --layout <layout> --style <style>] <source-file>
```

Highlighted output is on stdout. Terminal output is source text interspersed with ANSI SGR escape sequences. HTML output uses `span` elements for highlighted regions. Source lines are separated by line-feed characters in decoded HTML text. A styled span uses either a `class` attribute or a `style` attribute with CSS declarations, including `color:` and `font-weight:`.

Only highlighted source text has a classed or styled `span` ancestor; generated CSS consists of selector rules with declaration blocks. Generated color declarations contain CSS color literals; font-weight declarations contain a numeric weight or `normal`, `bold`, `bolder`, or `lighter`.

The layout spellings are `document`, `line-numbers`, and `fragment`. Document source content is in `code`; line-numbered source content is in a `table` with `td` cells whose class is `line`; a fragment is embeddable markup without a `body` element. Styling spellings are `classes`, `inline`, and `minimal`. Classes are carried on spans; generated CSS is in a `style` element for a complete document. Inline CSS is carried in the span's `style` attribute. The minimal form carries class attributes without generated category CSS.

## `quorvex init`

```text
quorvex init [--update]
```

Operates in the grammar project directory and writes `quorvex.json`, `grammar.js`, and enabled binding-project files. `--update` requests project updating.

Interactive metadata input is presented on stderr with these field labels: `Parser name`, `CamelCase name`, `Title (human-readable name)`, `Description`, `Repository URL`, `Funding URL`, `TextMate scope`, `File types (space-separated)`, `Version`, `License`, `Author name`, `Author email`, `Author URL`, `Package namespace`, `Bindings`. Text fields accept a line of text. `File types (space-separated)` carries space-separated associations; `Bindings` is a terminal selection. The section labeled `Your current configuration:` carries the configuration preview as JSON; a confirmation accepts `y` followed by a line terminator.

## `quorvex version`

```text
quorvex version [<version> | --bump <level>]
```

The bump-level spellings are `patch`, `minor`, and `major`. A version read emits one stderr record `Current version: <version>` followed by a newline. Invalid version syntax exits `2` with stderr diagnostics; configuration-reading failure exits `1` with stderr diagnostics.

## `quorvex test`

```text
quorvex test --json-summary [--file-name <name>] [--include <regex>] [--exclude <regex>] [--update] [--rebuild]
```

Runs in the grammar project. The structured result is one JSON object on stdout. A successful run exits `0`; a failed corpus or highlighting result has nonzero status.

The JSON members are `parse_results` (array of nested group/case objects), `parse_failures` (array of mismatch objects), and `highlight_results` (array of nested group/case objects). A group carries `children`, an array of further objects. A parse case carries `name` (case name) and `outcome`, whose string forms are `Passed`, `Failed`, `Updated`, `Skipped`, and `Platform`. A mismatch carries `name`, `actual` and `expected` (tree strings in the case's selected form), and `is_cst` (boolean identifying a concrete-tree comparison). A highlighting case carries `name` (source filename) and `outcome`; its forms are `{"AssertionPassed":{"assertion_count":<integer>}}` and an object keyed by `AssertionFailed`.

## `quorvex fuzz`

```text
quorvex fuzz [--iterations <count>] [--include <regex>] [--exclude <regex>] [--skip <name>]
```

Runs in the grammar project and writes its report on stdout. A case record has the form `<indent><number>. <qualified-name>`, where the indentation is whitespace and the number is a decimal integer. The qualified name consists of the language identity, `corpus`, the corpus file stem, and the case name, separated by ` - `. The `--skip` argument is a qualified case name. A skipped-case record appends ` - SKIPPED`. Completed runs reporting initial expectation mismatches or trial failures use exit status `0`.

An initial expectation mismatch is reported by a stdout line `Incorrect initial parse for <qualified-name>`. A failed mutation-and-undo trial is reported by a stdout line `Incorrect parse for <qualified-name> - seed <seed>`, where `<seed>` is the decimal seed of that trial. Free-form diagnostic text may follow either line. The environment variable `QUORVEX_SEED` supplies the reproducibility seed as a decimal integer.

## `quorvex::Language`

`Language::new(builder: LanguageFn) -> Language` accepts a generated language-function wrapper. A `LanguageFn` also converts to `Language` through `into()`. `Language` supports `clone() -> Language`.

## `quorvex_language::LanguageFn`

```rust
unsafe fn from_raw(f: unsafe extern "C" fn() -> *const ()) -> LanguageFn;
fn into_raw(self) -> unsafe extern "C" fn() -> *const ();
```

`LanguageFn` carries a generated language entry function; `into_raw` returns that callable function.

## `quorvex::Parser`

```rust
fn new() -> Parser;
fn set_language(&mut self, language: &Language) -> Result<(), LanguageError>;
fn parse(&mut self, text: impl AsRef<[u8]>, old_tree: Option<&Tree>) -> Option<Tree>;
```

`Parser` accepts byte slices and strings for `text`. `set_language` reports successful assignment as `Ok(())` and refusal as `Err`. A parse result is `Some(Tree)` or `None` for no completed tree.

`parse_with_options(&mut callback, old_tree, options) -> Option<Tree>` accepts a callback `FnMut(usize, Point) -> T` where `T: AsRef<[u8]>`, an optional old tree, and optional parse options. The callback receives a byte offset and position and returns source bytes from that location.

`set_wasm_store(&mut self, store: WasmStore) -> Result<(), LanguageError>` accepts a store by value; successful assignment is `Ok(())`.

## `quorvex::LanguageError`

The refusal variant is `LanguageError::Wasm`, indicating unavailable Wasm execution support.

`LanguageError` implements `Debug`.

## `quorvex::wasmtime`

The `wasmtime` re-export provides `wasmtime::Engine::default()`, returning an engine accepted by `WasmStore::new`.

## `quorvex::WasmStore`

```rust
fn new(engine: &wasmtime::Engine) -> Result<WasmStore, WasmError>;
fn load_language(&mut self, name: &str, bytes: &[u8]) -> Result<Language, WasmError>;
```

`WasmStore` accepts the module bytes and requested language identity; loading returns `Ok(Language)` or `Err(WasmError)`.

The returned `WasmError` implements `Debug`.

## `quorvex::Tree`

`root_node(&self) -> Node` returns the root node of a `Tree`.

## `quorvex::Node`

```rust
fn has_error(&self) -> bool;
fn to_sexp(&self) -> String;
fn start_byte(&self) -> usize;
fn end_byte(&self) -> usize;
fn start_position(&self) -> Point;
fn end_position(&self) -> Point;
fn named_child(&self, i: u32) -> Option<Node>;
fn utf8_text<'a>(&self, source: &'a [u8]) -> Result<&'a str, Utf8Error>;
```

`Node` exposes a subtree-error boolean, a named-tree S-expression, source byte endpoints and positions, an optional named child, and the node's UTF-8 source slice, respectively. In the S-expression, parenthesized nodes begin with their kind and fields appear as `<field>:` prefixes.

`Node` implements `Copy` and `Clone`.

## `quorvex::Query`

```rust
fn new(language: &Language, source: &str) -> Result<Query, QueryError>;
fn pattern_count(&self) -> usize;
fn start_byte_for_pattern(&self, pattern_index: usize) -> usize;
fn end_byte_for_pattern(&self, pattern_index: usize) -> usize;
fn capture_names(&self) -> &[&str];
fn capture_quantifiers(&self, index: usize) -> &[CaptureQuantifier];
fn property_settings(&self, index: usize) -> &[QueryProperty];
fn property_predicates(&self, index: usize) -> &[(QueryProperty, bool)];
fn general_predicates(&self, index: usize) -> &[QueryPredicate];
fn is_pattern_rooted(&self, index: usize) -> bool;
fn deep_clone(&self) -> Query;
fn disable_pattern(&mut self, index: usize);
fn disable_capture(&mut self, name: &str);
```

`Query` carries the compiled query. Inspection members report pattern counts and source byte locations, capture names and per-pattern quantifiers, and the single-root property. Failure is `Err(QueryError)`.

`QueryProperty` exposes `key: Box<str>` and `value: Option<Box<str>>`. A property-condition pair contains a property and a boolean indicating whether it is positive. `QueryPredicate` exposes `operator: Box<str>` and `args: Box<[QueryPredicateArg]>`; an argument is `QueryPredicateArg::Capture(u32)` or `QueryPredicateArg::String(Box<str>)`.

### Query source syntax

Query source is text containing parenthesized node patterns `(<kind> <children-and-fields>)`. Anonymous-token kinds are double-quoted strings. Child-field syntax is `<field>: <pattern>`; absence-field syntax is `!<field>`. A capture suffix is `@<capture-name>`. Wildcard forms are `_` and `(_)`. Supertype forms are `(<supertype>)` and `(<supertype>/<subtype>)`. Error-node forms use `ERROR`; missing-token forms use `(MISSING)` or `(MISSING "<token-kind>")`. Alternatives use `[<patterns>]`; sibling groups use `(<patterns>)`. Postfix quantifiers are `?`, `*`, and `+`. The anchor token is `.`.

Predicate and directive syntax is `(#<operator> <arguments>)`; arguments are capture references, double-quoted strings, or bare property names/values. Operator spellings are `#eq?`, `#not-eq?`, `#match?`, `#not-match?`, `#any-of?`, `#not-any-of?`, `#set!`, `#is?`, and `#is-not?`. Application-supplied operator names use the same syntax.

`Query` implements `Debug`.

## `quorvex::QueryError`

`QueryError` has public members `row: usize`, `column: usize`, `offset: usize`, and `kind: QueryErrorKind`. They carry the error location and category.

`QueryError` implements `Debug`.

## `quorvex::QueryErrorKind`

The `QueryErrorKind` variants are `Syntax`, `NodeType`, `Field`, `Capture`, and `Structure`, identifying syntax, node-kind, field, capture-reference, and structural query problems.

`QueryErrorKind` supports equality comparison and implements `Debug`.

## `quorvex::CaptureQuantifier`

The `CaptureQuantifier` variants are `Zero`, `One`, and `OneOrMore`: absence, a single occurrence, and one-or-more occurrences.

`CaptureQuantifier` supports equality comparison and implements `Debug`.

## `quorvex::QueryCursor`

`QueryCursor::new() -> QueryCursor` constructs an execution cursor. `matches(&query, node, source)` and `captures(&query, node, source)` take `&Query`, `Node`, and either source bytes as `&[u8]` or a callback `FnMut(Node) -> Iterator<Item = &[u8]>` supplying source chunks for that node. They return `QueryMatches` and `QueryCaptures`, respectively. `matches_with_options` and `captures_with_options` take the same arguments followed by a `QueryCursorOptions` value.

```rust
fn set_max_start_depth(&mut self, max_start_depth: Option<u32>) -> &mut QueryCursor;
fn set_match_limit(&mut self, limit: u32);
fn match_limit(&self) -> u32;
fn did_exceed_match_limit(&self) -> bool;
```

These members carry the requested starting-depth bound, the integer search-budget control, the configured limit, and the limit-exceeded indicator.

## `quorvex::QueryMatches`

The `QueryMatches` stream implements `streaming_iterator::StreamingIterator`. `next()` returns `Some(&QueryMatch)` for a match and `None` for exhaustion.

## `quorvex::QueryCaptures`

The `QueryCaptures` stream implements `streaming_iterator::StreamingIterator`. `next()` returns `Some(&(QueryMatch, usize))`; the integer is the capture's position within that match's capture slice. `None` denotes exhaustion.

## `quorvex::QueryMatch`

`pattern_index: usize` identifies the matching pattern. `captures(&self) -> &[QueryCapture]` returns its captured nodes. `remove(&self)` takes no arguments and returns `()`.

## `quorvex::QueryCapture`

`QueryCapture` has public members `node: Node` (captured node) and `index: u32` (capture identity used with the query's capture-name list).

## `quorvex::QueryCursorOptions`

`QueryCursorOptions::new()` constructs an options value. `progress_callback(&mut callback)` accepts a `FnMut(&QueryCursorState) -> ControlFlow<()>` callback and returns an options value. `ControlFlow::Break(())` requests cancellation and `ControlFlow::Continue(())` requests continuation.

## `quorvex::QueryCursorState`

`QueryCursorState` is the borrowed callback argument supplied to query progress observers.

## `quorvex_highlight::HighlightConfiguration`

```rust
fn new(language: Language, name: impl Into<String>, highlights_query: &str, injection_query: &str, locals_query: &str) -> Result<HighlightConfiguration, quorvex::QueryError>;
fn configure(&mut self, recognized_names: &[impl AsRef<str>]);
```

`HighlightConfiguration` exposes `language: Language`. Query arguments are strings; recognized names are category strings. The constructor returns `Ok(configuration)` or a query error.

### Highlight query role names

Local-information captures are `@local.scope`, `@local.definition`, `@local.definition-value`, and `@local.reference`. The local-scope property is `local.scope-inherits`, passed through `#set!`; the nonlocal property condition uses `#is-not? local`. Injection captures are `@injection.language` and `@injection.content`. Injection properties passed through `#set!` are `injection.language`, `injection.self`, `injection.parent`, `injection.include-children`, and `injection.combined`. Highlight-category capture names are supplied by the caller.

Highlight category components are separated by `.` in category names.

## `quorvex_highlight::Highlighter`

`Highlighter::new() -> Highlighter` constructs a highlighter. `highlight(config, source, encoding, cancellation_flag, injection_callback)` accepts a borrowed `HighlightConfiguration`, source `&[u8]`, `Option<u32>`, `Option<&AtomicUsize>`, and `FnMut(&str) -> Option<&HighlightConfiguration>`. It returns `Result<impl Iterator<Item = Result<HighlightEvent, Error>>, Error>`. Cancellation can be represented by `Err(Error::Cancelled)` from the initial call or from an iterator item.

## `quorvex_highlight::HighlightEvent`

```rust
enum HighlightEvent {
    Source { start: usize, end: usize },
    HighlightStart(Highlight),
    HighlightEnd,
}
```

`Source` carries source byte endpoints. `HighlightStart` carries the category identifier; `HighlightEnd` closes the active category.

## `quorvex_highlight::Highlight`

`Highlight(pub usize)` carries a configured highlight-category index in its public `.0` member.

## `quorvex_highlight::Error`

The highlighting cancellation variant is `Error::Cancelled`.

`Error` implements `Debug`.

## `quorvex_tags::TagsConfiguration`

```rust
fn new(language: Language, tags_query: &str, locals_query: &str) -> Result<TagsConfiguration, Error>;
fn syntax_type_name(&self, id: u32) -> &str;
```

`TagsConfiguration` accepts query text and resolves a returned tag's entity-kind identity to its query-declared name.

### Tag query role names

Entity roles use `@definition.<kind>` and `@reference.<kind>` with caller-chosen kind names. The name capture is `@name`; documentation is `@doc`; exclusion is `@ignore`. Local-information captures are `@local.scope` and `@local.definition`. Local properties use `local.scope-inherits` through `#set!` and `local` through `#is-not?`. Documentation directives use `(#strip! @doc "<expression>")` and `(#select-adjacent! @doc @<target-capture>)`.

## `quorvex_tags::TagsContext`

`TagsContext::new() -> TagsContext` constructs a tagging context. `generate_tags(&configuration, source: &[u8], cancellation_flag: Option<&AtomicUsize>)` returns `Result<(impl Iterator<Item = Result<Tag, Error>>, bool), Error>`. The boolean reports a source parse error. Cancellation can be returned by the call or by an iterator item as `Error::Cancelled`.

## `quorvex_tags::Tag`

`Tag` has public members `range: Range<usize>` (enclosing entity source bytes), `name_range: Range<usize>` (name source bytes), `line_range: Range<usize>` (source-line context bytes), `span: Range<quorvex::Point>` (name positions), `docs: Option<String>` (documentation), `is_definition: bool` (entity role), and `syntax_type_id: u32` (entity-kind identity).

## `quorvex::Point`

`Point` exposes `row: usize` and `column: usize` for a source position.

## `quorvex_tags::Error`

Tagging errors use `Error::InvalidCapture(_)`, `Error::Query(_)`, `Error::Regex(_)`, and `Error::Cancelled`, representing invalid tagging capture, query configuration, documentation expression, and cancellation failures.

`Error` implements `Debug`.

## `grammar.js`

The JavaScript grammar file exports a grammar value using `module.exports = <grammar>` or `export default <grammar>`. An ECMAScript module project can declare `"type": "module"` in `package.json`.

## `grammar`

Call forms are `grammar(options)` and `grammar(baseGrammar, options)`. The result is a grammar value. `options.name` is a string identity. `options.rules` maps rule names to callbacks `($) => <expression>`; an inherited rule callback can receive `($, previous)`. `$` supplies references as `$.<rule-name>`. Expressions accept JavaScript strings, regular-expression literals, rule references, `RustRegex` values, and values returned by grammar-expression functions.

Declaration members are `extras`, `externals`, `inline`, `supertypes`, `word`, `precedences`, `conflicts`, and `reserved`. `extras`, `externals`, `inline`, and `supertypes` are callbacks receiving `$` and returning arrays of rule expressions/references. `word` is a callback returning a reference. `precedences` returns arrays of precedence-name arrays. `conflicts` returns arrays of rule-reference arrays. `reserved` maps caller-chosen set names to callbacks returning arrays of token expressions/references.

Rule names beginning with `_` are the hidden-rule spelling.

## `seq`

`seq(...elements)` returns a sequence expression.

## `choice`

`choice(...elements)` returns an alternative expression.

## `optional`

`optional(value)` returns an optional expression.

## `repeat`

`repeat(rule)` returns a repeated expression.

## `repeat1`

`repeat1(rule)` returns a repeated expression.

## `field`

`field(name: string, rule)` returns a field-assigned expression.

## `alias`

`alias(rule, value)` returns an alias expression; `value` is a string or a rule reference.

## `token`

`token(value)` returns a token expression.

## `token.immediate`

`token.immediate(value)` returns an immediate-token expression.

## `prec`

`prec(number, rule)` returns a precedence expression with numeric precedence.

## `prec.left`

`prec.left(rule)` or `prec.left(precedence, rule)` returns a left-associative expression; explicit precedence is numeric or a string.

## `prec.right`

`prec.right(rule)` returns a right-associative expression.

## `prec.dynamic`

`prec.dynamic(number, rule)` returns a dynamic-precedence expression.

## `reserved`

`reserved(wordset: string, rule)` returns a reserved-set expression.

## `eof`

`eof()` returns an end-of-input expression.

## `RustRegex`

`new RustRegex(value: string)` constructs a token-pattern expression from a string.

## `quorvex_`

A generated native parser exports `const TSLanguage *quorvex_<name>(void)`, where `<name>` is the grammar identity. The exported function has C linkage and takes no arguments.

## `TSLexer`

The `TSLexer` supplied to a scanner exposes `lookahead: int32_t` (current code point), `result_symbol: TSSymbol` (recognized external-token identity), `advance(TSLexer *, bool)` (a callback accepting a skip-text flag), and `log(const TSLexer *, const char *, ...)` (a diagnostic callback).

## `ts_malloc`

`ts_malloc(size_t size) -> void *` is exposed by `quorvex/alloc.h` for allocating scanner storage.

## `ts_free`

`ts_free(void *pointer)` is exposed by `quorvex/alloc.h` for releasing scanner storage.

## `quorvex.json`

The project configuration is `quorvex.json`, a JSON object. `grammars` is an array of declarations. A declaration carries `name` (language identity), `path` (grammar source directory relative to the project), `scope` (scope identifier), and `file-types` (array of filename associations). `camelcase` and `title` carry the supplied class-style name and human-readable title. `content-regex` and `first-line-regex` carry source-recognition expression strings.

`external-files` is an array of paths relative to the grammar directory identifying additional source dependencies.

`metadata` carries `version` (release string), `license`, `description`, `authors` (array of objects with `name`, `email`, and `url` strings), and `links` (object with `repository` and `funding` URL strings).

`bindings` is an object with boolean members `c`, `go`, `java`, `node`, `python`, `rust`, `swift`, and `zig`, corresponding to the project binding targets.

## `Makefile`

The C binding project has a root `Makefile`. Running `make TS=<cli-path>` builds the parser archive `libquorvex-<dashed-name>.a`. `<dashed-name>` is the grammar identity with underscores written as hyphens. `TS` names the generator executable. The release declaration is a line `VERSION := <release>`.

## `CMakeLists.txt`

`CMakeLists.txt` carries the project release in its project declaration as `VERSION "<release>"`.

## `package.json`

The root `package.json` is a JSON package document with `version: string` as the release declaration. The `type` string `module` declares ECMAScript module loading.

## `binding.gyp`

The Node.js binding project has a root `binding.gyp` accepted by `node-gyp rebuild`. The built binding is importable through `bindings/node/index.js`.

## `setup.py`

The Python binding project has a root `setup.py`. Run `python3 setup.py build_ext --inplace` in that project; `bindings/python` is the import root for its language package.

## `quorvex_<name>`

The generated Python package is `quorvex_<name>` under `bindings/python`, where `<name>` is the grammar identity. It exports `language()`, a function returning a Python capsule named `quorvex.Language` containing the native language pointer.

## `pyproject.toml`

The root `pyproject.toml` is a TOML project document. The release declaration is the string member `version` in the `[project]` table.

## `Cargo.toml`

The generated Rust project has root `Cargo.toml`. The `[package]` table names the package `quorvex-<dashed-name>` and carries the string `version` release declaration. Underscores in the grammar identity are written as hyphens in `<dashed-name>`.

## `LANGUAGE`

The generated Rust grammar crate exports `pub const LANGUAGE: quorvex_language::LanguageFn`.

## `go.mod`

The generated Go project has root `go.mod`. Its grammar package is importable at `<module-path>/bindings/go`.

## `pom.xml`

The Java binding project has a root `pom.xml`.

## `Package.swift`

The Swift binding project has root `Package.swift`. The SwiftPM product and importable module are `Quorvex<camelcase>`, using the supplied CamelCase name. The module exports the C language entry `quorvex_<name>()`, returning an optional language pointer.

## `build.zig`

The Zig project has root `build.zig`. It accepts `zig build -Doptimize=ReleaseFast`; the parser library is under `zig-out/lib` with link name `quorvex-<name>`, where `<name>` is the grammar identity.

## `build.zig.zon`

The root `build.zig.zon` carries a release declaration line `.version = "<release>",`. The package identity uses `.name = .<identifier>,` and `.fingerprint = <integer>,` members; the caller can edit these before building.

## `src/scanner.c`

A caller-supplied external scanner source is at `<grammar-directory>/src/scanner.c`. It includes `quorvex/parser.h` and can include `quorvex/alloc.h`. Scanner callback names use the grammar identity in `quorvex_<name>_external_scanner_<operation>`.

## `src/grammar.json`

`src/grammar.json`, or `grammar.json` inside a selected output directory, is the exported JSON grammar accepted as positional input by `quorvex generate`.

The object carries `name: string` and `rules`, an object mapping rule names to expression objects in declaration order. Declaration members are `extras` and `externals` (arrays of expressions), `inline` and `supertypes` (arrays of rule-name strings), `word` (rule-name string), `conflicts` (arrays of rule-name arrays), `precedences` (arrays of expression arrays using `STRING` or `SYMBOL`), and `reserved` (object mapping set names to expression arrays).

Every expression has a string `type` discriminator. Its remaining members are:

| `type` | Members |
| --- | --- |
| `STRING` | `value: string` |
| `PATTERN` | `value: string`, optional `flags: string` |
| `SYMBOL` | `name: string` |
| `SEQ`, `CHOICE` | `members: expression[]` |
| `BLANK`, `EOF` | none |
| `REPEAT`, `REPEAT1`, `TOKEN`, `IMMEDIATE_TOKEN` | `content: expression` |
| `FIELD` | `name: string`, `content: expression` |
| `ALIAS` | `value: string`, `named: boolean`, `content: expression` |
| `PREC`, `PREC_LEFT`, `PREC_RIGHT` | `value: number or string`, `content: expression` |
| `PREC_DYNAMIC` | `value: number`, `content: expression` |
| `RESERVED` | `context_name: string`, `content: expression` |

These discriminator spellings correspond to the grammar-expression forms; `BLANK` is the empty-expression form and `PATTERN.flags` carries regular-expression flags.

## `src/parser.c`

`src/parser.c`, or `parser.c` inside a selected output directory, is C source exposing the grammar language function. Its supporting include files are under `quorvex/` in that output directory.

`quorvex/parser.h` defines `struct TSLanguage` completely; its first member is the language's parser ABI version as `uint32_t`.

## `src/node-types.json`

`src/node-types.json`, or `node-types.json` inside a selected output directory, is a JSON array of node descriptions. Each description has `type: string` (visible kind) and `named: boolean`. A `fields` object maps assigned field names to descriptions, and `children` describes unassigned named children. These child descriptions contain `required: boolean`, `multiple: boolean`, and `types: array` of `{ "type": <string>, "named": <boolean> }` references. A supertype description has `subtypes`, an array of these references.

## `bindings/c/quorvex/quorvex-<dashed-name>.h`

The generated C header is `bindings/c/quorvex/quorvex-<dashed-name>.h`, where underscores in the grammar identity are written as hyphens. C and C++ consumers include `<quorvex/quorvex-<dashed-name>.h>` with `bindings/c` as their include root. It declares `const TSLanguage *quorvex_<name>(void)` with C linkage.

## `bindings/node/index.js`

`bindings/node/index.js` is an ES module with a default export object. Its `language` property is a Node-API external pointer to the generated language.

## `bindings/go`

The generated `bindings/go` package exports `Language() unsafe.Pointer`, returning the native language pointer.

## `bindings/java/main/io/github/quorvex/jquorvex/<compact-name>/Quorvex<camelcase>.java`

The generated Java source is `bindings/java/main/io/github/quorvex/jquorvex/<compact-name>/Quorvex<camelcase>.java`. `<compact-name>` is the grammar identity with underscores removed; `<camelcase>` is its supplied CamelCase name. It defines `io.github.quorvex.jquorvex.<compact-name>.Quorvex<camelcase>`. The public static call `language(SymbolLookup lookup) -> MemorySegment` accepts a lookup for the native parser library and returns its language address.

## `bindings/zig/root.zig`

The module at `bindings/zig/root.zig` exports `pub fn language() *const anyopaque`, returning the native language pointer.

## `test/corpus`

Corpus files are under `test/corpus/`, including nested subdirectories. Each case has a header enclosed in matching lines of `=` characters, followed by its source, a line of `-` characters, and its expected tree. The header contains a case-name line and optional attribute lines. Attribute syntax is `:skip`, `:error`, `:fail-fast`, `:cst`, `:platform(<platform-name>)`, and `:language(<language-name>)`. More than one language attribute can appear in a header. Updated expectations are written back into these same files.

Without `:cst`, the expected tree is an S-expression, optionally including `<field>:` before a child. With `:cst`, it is a line per node, in tree order: `<start-row>:<start-column><padding>- <end-row>:<end-column><padding><indent><node>`. Rows and columns are decimal integers. Each coordinate is right-padded with spaces (`<padding>`) to the same width, two more than the largest sum of the decimal digit counts of a source line's row and byte length. The root has two spaces of indentation after the padded end coordinate, with two additional spaces per child level. A named node is written as `[<field>: ]<kind>`; a named leaf adds its source text in backticks. An anonymous literal is written in double quotes.

## `queries/highlights.scm`

`queries/highlights.scm` is the project highlighting-query file. It contains structural query text with highlight-category capture names.

## `test/highlight`

Highlight assertion sources are under `test/highlight/`. An assertion is a source-comment line containing `<- <category-name>` or one or more `^` markers followed by a category name. The arrow addresses the beginning of the preceding source line; caret markers address the columns they occupy on that line.

## `Parser`

`Parser.init() -> Promise<void>` initializes the Web API. `new Parser()` constructs a parser. `setLanguage(language: Language)` returns the parser. `parse(source: string | ((index: number) => string)) -> Tree | null` accepts source text or a callback supplying text from an index and returns a tree or no completed tree.

## `Language`

`Language.load(path: string) -> Promise<Language>` loads a Wasm language from a filesystem path. A loading failure rejects the promise.

## `Tree`

A Web `Tree` exposes `rootNode: Node`.

## `Node`

A Web node exposes `hasError: boolean`, `text: string`, and `toString() -> string`. The string returned by `toString` is a named-tree S-expression with parenthesized kind names, nested children, and field-name prefixes.

`namedChild(index: number) -> Node | null` selects a named child. `startIndex` and `endIndex` are numeric source offsets; `startPosition` and `endPosition` have numeric `row` and `column` fields.

## `quorvex_<name>_external_scanner_create`

```c
void *quorvex_<name>_external_scanner_create(void);
```

Returns the caller scanner payload pointer.

## `quorvex_<name>_external_scanner_destroy`

```c
void quorvex_<name>_external_scanner_destroy(void *payload);
```

Receives that payload and returns `void`.

## `quorvex_<name>_external_scanner_scan`

```c
bool quorvex_<name>_external_scanner_scan(void *payload, TSLexer *lexer, const bool *valid_symbols);
```

Receives the payload, lexer, and an array of permitted external-token flags. Returns a recognition boolean; `lexer->result_symbol` carries the recognized token identity.

## `quorvex_<name>_external_scanner_serialize`

```c
unsigned quorvex_<name>_external_scanner_serialize(void *payload, char *buffer);
```

Writes scanner state to the supplied buffer and returns its byte count.

## `quorvex_<name>_external_scanner_deserialize`

```c
void quorvex_<name>_external_scanner_deserialize(void *payload, const char *buffer, unsigned length);
```

Receives serialized scanner bytes and their byte count; returns `void`.
