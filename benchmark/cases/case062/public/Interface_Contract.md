# Interface Contract

The native C interface is declared in `include/aro.h`. Consumers use `#include "aro.h"` with `include` on their header search path and compile as C11.

The native library build is reached through the `make` command from the product root. Analysis consumers link its static archive and the C source `tests/stubs.c`. Public API results are returned as C values and borrowed or owned pointers; explicit dump entries write to the caller-selected stream or return text.

## `Source`

`Source` is a caller-readable C aggregate. Its fields are:

| Field | C type | Meaning |
| --- | --- | --- |
| `data` | `const char *` | UTF-8 source bytes. |
| `len` | `size_t` | Byte count, excluding a terminating NUL. |
| `filename` | `const char *` | NUL-terminated source filename. |

A `Source` supplied to standalone tokenization has NUL-terminated `data`. Counted analysis exposes its source through the byte span `data[0:len]`.

## `TokenType`

`TokenType` supplies these classification constants: `TOK_IDENTIFIER`, `TOK_KEYWORD`, `TOK_INTEGER_LIT`, `TOK_FLOAT_LIT`, `TOK_STRING_LIT`, `TOK_OPERATOR`, `TOK_PUNCT`, `TOK_COMMENT`, `TOK_WHITESPACE`, `TOK_NEWLINE`, and `TOK_EOF`. The final name is the end-of-input marker.

## `Token`

`Token` exposes:

| Field | C type | Meaning |
| --- | --- | --- |
| `type` | `TokenType` | Token classification. |
| `pos` | `uint32_t` | Zero-based byte offset in the associated source. |
| `len` | `uint32_t` | Byte length of the source span. |
| `line` | `uint32_t` | One-based source line. |
| `col` | `uint32_t` | One-based source column. |
| `has_leading_newline` | `uint8_t` | Newline-provenance flag, encoded as `0` or `1`. |

The span of an escaped identifier names its text inside the backticks.

The `TOK_EOF` span has `pos` equal to the source byte length and `len` equal to `0`.

## `TokenStream`

`TokenStream` is a caller-owned C aggregate. `Token *tokens` points to the token array and `size_t count` gives its length. The stream is initialized with `token_stream_init` and released with `token_stream_free`.

## `LexerDiagnostics`

`LexerDiagnostics` is an opaque C handle for lexical diagnostics. It is obtained from `lexer_diagnostics_new` and released with `lexer_diagnostics_free`.

## `token_stream_init`

```c
void token_stream_init(TokenStream *ts, size_t capacity);
```

Initializes caller-owned `ts`; `capacity` is a caller-supplied token-capacity hint. This entry returns no value.

## `token_stream_free`

```c
void token_stream_free(TokenStream *ts);
```

Releases storage owned by the token stream; the caller owns the `TokenStream` object. This entry returns no value.

## `lexer_tokenize`

```c
int lexer_tokenize(const Source *src, TokenStream *out, int skip_ws, LexerDiagnostics *diag);
```

`src` supplies source and filename, `out` is an initialized token stream, and `skip_ws` encodes trivia retention as `0` and trivia omission as a nonzero integer. `diag` is a diagnostic sink or `NULL`. Return `0` denotes a completed token stream.

## `lexer_diagnostics_new`

```c
LexerDiagnostics *lexer_diagnostics_new(void);
```

Returns a diagnostic handle for the caller to release.

## `lexer_diagnostics_free`

```c
void lexer_diagnostics_free(LexerDiagnostics *d);
```

Releases the diagnostic handle; `NULL` can be passed. Returns no value.

## `lexer_diagnostic_count`

```c
size_t lexer_diagnostic_count(const LexerDiagnostics *d);
```

Returns the number of lexical diagnostic entries, indexed from zero.

## `lexer_diagnostic_message`

```c
const char *lexer_diagnostic_message(const LexerDiagnostics *d, size_t i);
```

Returns a borrowed NUL-terminated diagnostic message for entry `i`. The message is human-readable text.

## `lexer_diagnostic_line`

```c
uint32_t lexer_diagnostic_line(const LexerDiagnostics *d, size_t i);
```

Returns the one-based source line of diagnostic `i`.

## `lexer_diagnostic_col`

```c
uint32_t lexer_diagnostic_col(const LexerDiagnostics *d, size_t i);
```

Returns the one-based source column of diagnostic `i`.

## `AROResult`

`AROResult` is an opaque C analysis-result handle. Results are released with `aro_result_free`; returned source, token and tree pointers are borrowed from their result.

## `aro_analyze`

```c
AROResult *aro_analyze(const char *code, const char *filename);
```

`code` and `filename` are NUL-terminated source text and filename. Returns an owned `AROResult *`; `NULL` denotes refusal or failure to produce a result.

## `aro_analyze_bytes`

```c
AROResult *aro_analyze_bytes(const char *code, size_t len, const char *filename);
```

`code` supplies a byte buffer, `len` its explicit byte count, and `filename` a NUL-terminated filename. Returns an owned `AROResult *`; `NULL` denotes refusal or failure to produce a result.

## `aro_analyze_in_module`

```c
AROResult *aro_analyze_in_module(const char *code, const char *filename, const char *const *module_types, size_t module_type_count);
```

Accepts NUL-terminated source and filename, plus `module_types`, an array of NUL-terminated in-scope type names, and its `module_type_count`. Returns an owned `AROResult *`.

## `aro_analyze_with_vocab`

```c
AROResult *aro_analyze_with_vocab(const char *code, const char *filename, const struct AROVocab *vocab);
```

Accepts NUL-terminated source and filename and a borrowed `AROVocab *` import vocabulary. Returns an owned `AROResult *`.

## `aro_result_free`

```c
void aro_result_free(AROResult *r);
```

Releases an analysis result and its borrowed outputs. `NULL` can be passed. Returns no value.

## `aro_free`

```c
void aro_free(void *p);
```

Releases a caller-owned buffer returned by a library text-producing entry. `NULL` can be passed. Returns no value.

## `aro_root`

```c
const ASTNode *aro_root(const AROResult *r);
```

Returns the borrowed `const ASTNode *` root of the result.

## `aro_source`

```c
const Source *aro_source(const AROResult *r);
```

Returns the borrowed `const Source *` source descriptor.

## `aro_tokens`

```c
const Token *aro_tokens(const AROResult *r);
```

Returns a borrowed contiguous array of `Token` records.

## `aro_token_count`

```c
size_t aro_token_count(const AROResult *r);
```

Returns the number of records in the result's token array, including its end marker.

## `aro_parse_expression`

```c
const ASTNode *aro_parse_expression(AROResult *r, const char *expr_text, const Token **out_tokens);
```

`r` is the owning analysis result and `expr_text` is a NUL-terminated expression. Returns a borrowed expression root, or `NULL` for refusal. `out_tokens` is optional and may be `NULL`. A non-NULL `out_tokens` receives its `const Token *` array, terminated by `TOK_EOF`; token spans refer to the expression text. The root and tokens share the owner's lifetime.

## `aro_error_count`

```c
uint32_t aro_error_count(const AROResult *r);
```

Returns the number of result diagnostics; entries use zero-based indices.

## `aro_error_message`

```c
const char *aro_error_message(const AROResult *r, uint32_t i);
```

Returns the borrowed NUL-terminated human-readable message for diagnostic `i`.

A semantic suppression summary has the message form `... and <suppressed-count> <message>`. `<suppressed-count>` is an unsigned decimal integer, and `<message>` is nonempty human-readable text describing the suppression.

## `aro_error_line`

```c
uint32_t aro_error_line(const AROResult *r, uint32_t i);
```

Returns diagnostic `i`'s one-based source line.

## `aro_error_col`

```c
uint32_t aro_error_col(const AROResult *r, uint32_t i);
```

Returns diagnostic `i`'s one-based source column.

## `aro_error_start_offset`

```c
uint32_t aro_error_start_offset(const AROResult *r, uint32_t i);
```

Returns diagnostic `i`'s zero-based inclusive source byte offset.

## `aro_error_end_offset`

```c
uint32_t aro_error_end_offset(const AROResult *r, uint32_t i);
```

Returns diagnostic `i`'s zero-based exclusive source byte offset.

## `AROModule`

`AROModule` is an opaque C whole-module handle, obtained from `aro_module_new` or a project analysis entry and released with `aro_module_free`. Per-file source, tree and token pointers are borrowed from the module.

## `aro_module_new`

```c
AROModule *aro_module_new(void);
```

Returns an owned `AROModule *`.

## `aro_module_add_file`

```c
int aro_module_add_file(AROModule *m, const char *code, const char *filename);
```

Accepts a module handle, NUL-terminated source and filename. Return `0` denotes successful addition; a nonzero result denotes refusal or failure.

## `aro_module_add_file_bytes`

```c
int aro_module_add_file_bytes(AROModule *m, const char *code, size_t len, const char *filename);
```

Accepts a module handle, a source byte buffer, its explicit byte length, and a NUL-terminated filename. Return `0` denotes successful addition; a nonzero result denotes refusal or failure.

## `aro_module_set_vocabulary`

```c
int aro_module_set_vocabulary(AROModule *m, const struct AROVocab *vocab);
```

Accepts a module and borrowed import-vocabulary handle. Return `0` denotes successful attachment; nonzero denotes refusal.

## `aro_module_set_sdk_vocabulary`

```c
int aro_module_set_sdk_vocabulary(AROModule *m, const struct AROVocab *vocab);
```

Accepts a module and borrowed supplementary SDK-vocabulary handle. Return `0` denotes successful attachment; nonzero denotes refusal.

## `aro_module_analyze`

```c
int aro_module_analyze(AROModule *m);
```

Returns `0` for completed analysis without semantic diagnostics, `1` for completed analysis with semantic diagnostics, and a negative integer for refusal or failure.

## `aro_module_error_count`

```c
uint32_t aro_module_error_count(const AROModule *m);
```

Returns the number of module semantic diagnostics, with zero-based diagnostic indices.

## `aro_module_error_message`

```c
const char *aro_module_error_message(const AROModule *m, uint32_t index);
```

Returns a borrowed NUL-terminated human-readable message for the diagnostic at `index`.

## `aro_module_error_file`

```c
const char *aro_module_error_file(const AROModule *m, uint32_t index);
```

Returns the borrowed NUL-terminated originating filename for the diagnostic at `index`.

## `aro_module_error_line`

```c
uint32_t aro_module_error_line(const AROModule *m, uint32_t index);
```

Returns the diagnostic's one-based line within its originating file.

## `aro_module_error_col`

```c
uint32_t aro_module_error_col(const AROModule *m, uint32_t index);
```

Returns the diagnostic's one-based column within its originating file.

## `aro_module_error_length`

```c
uint32_t aro_module_error_length(const AROModule *m, uint32_t index);
```

Returns the byte length of the diagnostic's source range.

## `aro_module_file_count`

```c
size_t aro_module_file_count(const AROModule *m);
```

Returns the number of successfully added files; file indices are zero-based.

## `aro_module_file_name`

```c
const char *aro_module_file_name(const AROModule *m, size_t i);
```

Returns the borrowed NUL-terminated filename for file `i`; `NULL` is the absence carrier.

## `aro_module_file_root`

```c
const ASTNode *aro_module_file_root(const AROModule *m, size_t i);
```

Returns the borrowed `const ASTNode *` root for file `i`; `NULL` is the absence carrier.

## `aro_module_file_source`

```c
const Source *aro_module_file_source(const AROModule *m, size_t i);
```

Returns the borrowed `const Source *` descriptor for file `i`; `NULL` is the absence carrier.

## `aro_module_file_tokens`

```c
const Token *aro_module_file_tokens(const AROModule *m, size_t i);
```

Returns the borrowed `const Token *` array for file `i`; `NULL` is the absence carrier.

## `aro_module_file_token_count`

```c
size_t aro_module_file_token_count(const AROModule *m, size_t i);
```

Returns the length of file `i`'s token array. The absent-array count is `0`.

## `aro_module_entry_file_index`

```c
size_t aro_module_entry_file_index(const AROModule *m);
```

Returns the zero-based entry-file index. `SIZE_MAX` denotes no entry.

## `aro_module_parse_expression`

```c
const ASTNode *aro_module_parse_expression(AROModule *m, const char *expr_text, const Token **out_tokens);
```

Accepts an owning module and NUL-terminated expression text. Returns a borrowed `const ASTNode *` root. The optional `out_tokens` may be `NULL`; when non-NULL it receives the borrowed token array. The array ends in `TOK_EOF`, and spans are relative to the expression. These outputs share the module's lifetime.

## `aro_module_free`

```c
void aro_module_free(AROModule *m);
```

Releases a module and its borrowed outputs. `NULL` can be passed. Returns no value.

## `AROVocab`

`AROVocab` is an opaque C vocabulary handle. Creation and loading return an owned handle released with `aro_vocab_free`. Names, signatures and name arrays returned by vocabulary queries are borrowed.

## `AROVocabKind`

`AROVocabKind` names declaration categories: `ARO_VOCAB_STRUCT` (structure), `ARO_VOCAB_CLASS` (class), `ARO_VOCAB_ENUM` (enumeration), `ARO_VOCAB_PROTOCOL` (protocol), `ARO_VOCAB_ACTOR` (actor), and `ARO_VOCAB_TYPEALIAS` (type alias).

## `AROVocabMemberKind`

`AROVocabMemberKind` supplies `ARO_VOCAB_MEMBER_FUNC` (function), `ARO_VOCAB_MEMBER_PROPERTY` (property), `ARO_VOCAB_MEMBER_INIT` (initializer), `ARO_VOCAB_MEMBER_SUBSCRIPT` (subscript), `ARO_VOCAB_MEMBER_CASE` (enumeration case), and `ARO_VOCAB_MEMBER_TYPEALIAS` (type alias).

## `aro_vocab_new`

```c
AROVocab *aro_vocab_new(void);
```

Returns an owned `AROVocab *`.

## `aro_vocab_free`

```c
void aro_vocab_free(AROVocab *v);
```

Releases a vocabulary. `NULL` can be passed. Returns no value.

## `aro_vocab_add_interface`

```c
size_t aro_vocab_add_interface(AROVocab *v, const char *module_name, const char *interface_src);
```

Accepts a destination vocabulary, a NUL-terminated module name and NUL-terminated textual Swift interface. Returns a count of newly added type names.

## `aro_vocab_add_interface_testable`

```c
size_t aro_vocab_add_interface_testable(AROVocab *v, const char *module_name, const char *interface_src);
```

Accepts a destination vocabulary, a NUL-terminated module name and NUL-terminated textual Swift interface for testable extraction. Returns a count of newly added type names.

## `aro_vocab_module_type_count`

```c
size_t aro_vocab_module_type_count(const AROVocab *v, const char *module_name);
```

Accepts a module name as NUL-terminated text and returns its type count; an absent module is represented by count `0`.

## `aro_vocab_module_truncate`

```c
void aro_vocab_module_truncate(AROVocab *v, const char *module_name, size_t count);
```

Accepts the destination vocabulary, a NUL-terminated module name and a caller-supplied type count. Returns no value; the resulting vocabulary remains queryable.

## `aro_vocab_add_type`

```c
int aro_vocab_add_type(AROVocab *v, const char *module, const char *name, AROVocabKind kind);
```

Accepts a destination vocabulary, NUL-terminated module and type names, and `AROVocabKind`. Return `1` denotes a newly added type; `0` denotes no new type.

## `aro_vocab_module_count`

```c
size_t aro_vocab_module_count(const AROVocab *v);
```

Returns the number of modules; module indices are zero-based.

## `aro_vocab_module_name`

```c
const char *aro_vocab_module_name(const AROVocab *v, size_t index);
```

Returns the borrowed NUL-terminated name for module `index`; `NULL` is the absence carrier.

## `aro_vocab_type_count`

```c
size_t aro_vocab_type_count(const AROVocab *v, size_t index);
```

Returns the number of types in module `index`; type indices are zero-based within that module.

## `aro_vocab_type_name`

```c
const char *aro_vocab_type_name(const AROVocab *v, size_t m, size_t t);
```

Returns the borrowed NUL-terminated name for type `t` in module `m`; `NULL` is the absence carrier.

## `aro_vocab_type_kind`

```c
AROVocabKind aro_vocab_type_kind(const AROVocab *v, size_t m, size_t t);
```

Returns the `AROVocabKind` of type `t` in module `m`.

## `aro_vocab_type_conformances`

```c
const char *aro_vocab_type_conformances(const AROVocab *v, size_t m, size_t t);
```

Returns a borrowed NUL-terminated, space-separated list of direct conformance names for type `t` in module `m`. `NULL` denotes no recorded conformances.

## `aro_vocab_member_count`

```c
size_t aro_vocab_member_count(const AROVocab *v, size_t m, size_t t);
```

Returns the number of recorded members of type `t` in module `m`; member indices are zero-based.

## `aro_vocab_member_kind`

```c
AROVocabMemberKind aro_vocab_member_kind(const AROVocab *v, size_t m, size_t t, size_t i);
```

Returns the `AROVocabMemberKind` for member `i` of type `t` in module `m`.

## `aro_vocab_member_signature`

```c
const char *aro_vocab_member_signature(const AROVocab *v, size_t m, size_t t, size_t i);
```

Returns a borrowed NUL-terminated signature for member `i` of type `t` in module `m`. Signature payload forms are:

| Member category | Text form |
| --- | --- |
| Function | `<name>(<parameters>)` with an optional `-> <result-type>` |
| Property | `<name>: <type>` |
| Initializer | `init(<parameters>)` |
| Subscript | `subscript(<parameters>) -> <result-type>` |
| Enumeration case | `<name>` |

Parameter and type portions carry their supplied source spelling, including labels and local names. Signatures have no surrounding whitespace.

## `aro_vocab_find_member`

```c
const char *aro_vocab_find_member(const AROVocab *v, const char *type_name, const char *member_name, int prefer_callable, AROVocabMemberKind *out_kind);
```

Accepts NUL-terminated type and member names and integer `prefer_callable` (`0` for plain access, `1` for callable access). Returns a borrowed NUL-terminated signature and writes its member kind through `out_kind`. `NULL` is the absence carrier.

## `aro_vocab_module_dep_count`

```c
size_t aro_vocab_module_dep_count(const AROVocab *v, size_t m);
```

Returns the number of dependencies recorded for module `m`; dependency indices are zero-based.

## `aro_vocab_module_dep`

```c
const char *aro_vocab_module_dep(const AROVocab *v, size_t m, size_t d);
```

Returns the borrowed NUL-terminated dependency module name at index `d` for module `m`.

## `aro_vocab_import_closure`

```c
size_t aro_vocab_import_closure(const AROVocab *v, const char *const *seeds, size_t seed_count, const char **out, size_t out_cap);
```

`seeds` is an array of NUL-terminated module names with `seed_count` entries. `out` is a caller-owned array with `out_cap` pointer slots, receiving borrowed module-name strings. The return value is the total closure size, including entries beyond the destination capacity. `NULL` with capacity `0` is a sizing call.

## `aro_vocab_module_types`

```c
const char *const *aro_vocab_module_types(const AROVocab *v, const char *module_name, size_t *out_count);
```

Accepts a NUL-terminated module name. Returns a borrowed array of borrowed NUL-terminated type names and writes its length through `out_count`. The absence form is `NULL` with output count `0`.

## `aro_vocab_serialize`

```c
char *aro_vocab_serialize(const AROVocab *v);
```

Returns caller-owned, NUL-terminated portable vocabulary text in the `.arovocab` format, released with `aro_free`.

## `aro_vocab_parse`

```c
AROVocab *aro_vocab_parse(const char *text);
```

Accepts NUL-terminated portable vocabulary text in the `.arovocab` format. Returns an owned `AROVocab *`; `NULL` is the refusal carrier.

## `aro_vocab_materialize_referenced_types`

```c
size_t aro_vocab_materialize_referenced_types(AROVocab *v);
```

Accepts the vocabulary to update. Returns the number of newly materialized type names; vocabulary queries expose the resulting entries.

## `TypeKind`

`TypeKind` is the type-classification enum. Scalar enum names and their textual type spellings are:

| Enum constant | Type spelling |
| --- | --- |
| `TY_VOID` | `Void` |
| `TY_BOOL` | `Bool` |
| `TY_INT` | `Int` |
| `TY_INT8` | `Int8` |
| `TY_INT16` | `Int16` |
| `TY_INT32` | `Int32` |
| `TY_INT64` | `Int64` |
| `TY_UINT` | `UInt` |
| `TY_UINT8` | `UInt8` |
| `TY_UINT16` | `UInt16` |
| `TY_UINT32` | `UInt32` |
| `TY_UINT64` | `UInt64` |
| `TY_FLOAT` | `Float` |
| `TY_DOUBLE` | `Double` |
| `TY_STRING` | `String` |
| `TY_CHARACTER` | `Character` |
| `TY_SUBSTRING` | `Substring` |
| `TY_DATA` | `Data` |
| `TY_JSONENCODER` | `JSONEncoder` |
| `TY_JSONDECODER` | `JSONDecoder` |

Compound classifications are `TY_OPTIONAL`, `TY_ARRAY`, `TY_SET`, `TY_DICT`, `TY_TUPLE`, `TY_FUNC`, `TY_NAMED`, `TY_METATYPE`, `TY_GENERIC_PARAM`, `TY_GENERIC_INST`, `TY_ASSOC_REF`, and `TY_PROTOCOL_COMPOSITION`.

## `TypeInfo`

`TypeInfo` is a C aggregate that callers can construct and inspect. `TypeKind kind` selects the active fields. An analysis node's `type` is a borrowed `TypeInfo *`; `NULL` represents the absence of an assigned type.

The compound fields are:

| Classification | Fields and C types | Meaning |
| --- | --- | --- |
| `TY_OPTIONAL`, `TY_ARRAY`, `TY_SET`, `TY_METATYPE` | `TypeInfo *inner` | Contained or represented type. |
| `TY_NAMED` | `const char *named.name` | NUL-terminated type name. |
| `TY_DICT` | `TypeInfo *dict.key`, `TypeInfo *dict.value` | Key type and value type. |
| `TY_TUPLE` | `TypeInfo **tuple.elems`, `const char **tuple.labels`, `size_t tuple.elem_count` | Element array, parallel optional labels, and element count. `NULL` labels denote no label. |
| `TY_FUNC` | `TypeInfo **func.params`, `size_t func.param_count`, `TypeInfo *func.ret`, `uint8_t func.is_async`, `uint8_t func.throws` | Parameter types, parameter count, result type, and zero/nonzero effect flags. |
| `TY_GENERIC_PARAM` | `const char *param.name`, `uint32_t param.index` | Parameter name and declared position. |
| `TY_GENERIC_INST` | `TypeInfo *generic.base`, `TypeInfo **generic.args`, `uint32_t generic.arg_count` | Base type, argument types and argument count. |
| `TY_ASSOC_REF` | `const char *assoc_ref.param_name`, `const char *assoc_ref.assoc_name` | Enclosing generic parameter and associated-type name. |
| `TY_PROTOCOL_COMPOSITION` | `TypeInfo **composition.protocols`, `uint32_t composition.protocol_count` | Protocol type array and count. |

Names and labels are NUL-terminated strings; the pointer arrays use their accompanying counts.

A generic parameter additionally exposes `TypeConstraint *param.constraints` and `uint32_t param.constraint_count`, giving its constraint array and count.

## `TypeConstraint`

`TypeConstraint` is a caller-readable C record with `TypeConstraintKind kind`, `const char *protocol_name`, and `TypeInfo *rhs_type`. `protocol_name` is the NUL-terminated protocol name for a conformance constraint. `rhs_type` is the type operand of a superclass or same-type constraint.

## `TypeConstraintKind`

`TypeConstraintKind` exposes `TC_CONFORMANCE`, `TC_SUPERCLASS`, `TC_SAME_TYPE`, `TC_SUPPRESSED`, and `TC_SAME_TYPE_ASSOC`. These identify conformance, superclass, same-type, suppressed-conformance, and associated-type equality constraints respectively.

## `type_kind_of`

```c
TypeKind type_kind_of(const TypeInfo *ty);
```

Accepts a `const TypeInfo *` and returns its `TypeKind` classification.

## `type_to_string`

```c
const char *type_to_string(const TypeInfo *t, char *buf, size_t size);
```

`buf` is a caller-owned character buffer and `size` is its capacity in bytes. The description is written there as NUL-terminated text. Its component syntax is:

| Type form | Description syntax |
| --- | --- |
| Scalar | The scalar spelling listed under `TypeKind`. |
| Named type or generic parameter | `<name>` |
| Optional | `<type>?` |
| Array | `[<element-type>]` |
| Set | `Set<<element-type>>` |
| Dictionary | `[<key-type>: <value-type>]` |
| Tuple | `(<element>, ...)`, each element being `<type>` or `<label>: <type>`; `()` is the empty tuple. |
| Function | `(<parameter-type>, ...)` followed by the effect markers `async` and `throws` when present, then `-> <result-type>`. |
| Generic instance | `<base><<argument-type>, ...>` |
| Associated type | `<parameter-name>.<associated-name>` |
| Metatype | `<represented-type>.Type` |
| Protocol composition | `<protocol-type> & <protocol-type> ...` |

## `type_equal`

```c
int type_equal(const TypeInfo *a, const TypeInfo *b);
```

Accepts two type pointers, including `NULL`. A nonzero integer denotes equality; `0` denotes inequality.

## `type_equal_deep`

```c
int type_equal_deep(const TypeInfo *a, const TypeInfo *b);
```

Accepts two type pointers, including `NULL`. A nonzero integer denotes equality; `0` denotes inequality.

## `TypeArena`

`TypeArena` is a complete caller-owned C type for the owner passed to type substitution. It is initialized with `type_arena_init` and released with `type_arena_free`.

## `TypeSubstitution`

`TypeSubstitution` is a complete caller-owned C type for name-to-type replacements. It supports zero initialization with `{0}`. Its entries are supplied through `type_sub_set` and queried through `type_sub_lookup`.

## `type_arena_init`

```c
void type_arena_init(TypeArena *a, size_t capacity);
```

Initializes the caller-owned type-storage owner. `capacity` is a `size_t` hint, including `0`. Returns no value.

## `type_arena_free`

```c
void type_arena_free(TypeArena *a);
```

Releases the storage owned by the caller's `TypeArena`. Returns no value.

## `type_sub_set`

```c
void type_sub_set(TypeSubstitution *sub, const char *param, TypeInfo *concrete);
```

Accepts the caller-owned replacement collection, a NUL-terminated name and a `TypeInfo *` replacement. Returns no value.

## `type_sub_lookup`

```c
TypeInfo *type_sub_lookup(const TypeSubstitution *sub, const char *param_name);
```

Accepts the collection and a NUL-terminated name. Returns a replacement `TypeInfo *`; `NULL` denotes absence.

## `type_substitute`

```c
TypeInfo *type_substitute(const TypeInfo *ty, const TypeSubstitution *sub, TypeArena *arena);
```

Accepts the input type, replacement collection and type-storage owner. Returns the resulting `TypeInfo *`, inspectable through its public fields.

## `ConformanceTable`

`ConformanceTable` is a complete caller-owned C type supporting zero initialization with `{0}`. Records are accessed through its public recording and query functions. Release owned storage with `conformance_table_free`.

## `conformance_table_add`

```c
void conformance_table_add(ConformanceTable *ct, const char *type_name, const char *protocol_name);
```

Accepts a table and NUL-terminated type and protocol names. The condition form for this entry is absent. Returns no value.

## `conformance_table_add_conditional`

```c
void conformance_table_add_conditional(ConformanceTable *ct, const char *type_name, const char *protocol_name, const void *where_ast);
```

Accepts a table, NUL-terminated type and protocol names, and a borrowed `const void *where_ast` condition handle. A condition can be a caller-owned `ASTNode` of kind `AST_WHERE_CLAUSE`. Returns no value.

## `conformance_table_has`

```c
int conformance_table_has(const ConformanceTable *ct, const char *type_name, const char *protocol_name);
```

Accepts the table and NUL-terminated type and protocol names. Nonzero denotes a recorded relationship; `0` denotes absence.

## `conformance_table_get_where`

```c
const void *conformance_table_get_where(const ConformanceTable *ct, const char *type_name, const char *protocol_name);
```

Accepts the table and NUL-terminated type and protocol names. Returns the recorded caller-supplied condition handle as `const void *`; `NULL` denotes no recorded condition.

## `conformance_table_init_builtins`

```c
void conformance_table_init_builtins(ConformanceTable *ct);
```

Accepts the destination conformance table and returns no value. Built-in relationships are exposed through the table's query functions.

## `conformance_table_free`

```c
void conformance_table_free(ConformanceTable *ct);
```

Releases storage owned by the table. The `ConformanceTable` object and supplied strings remain caller-owned. Returns no value.

## `AssocTypeTable`

`AssocTypeTable` is a complete caller-owned C type, initialized with `assoc_type_table_init` and released with `assoc_type_table_free`.

## `assoc_type_table_init`

```c
void assoc_type_table_init(AssocTypeTable *at);
```

Initializes the caller-owned associated-type table. Returns no value.

## `assoc_type_table_add`

```c
void assoc_type_table_add(AssocTypeTable *at, const char *type_name, const char *protocol_name, const char *assoc_name, const char *concrete_type_name);
```

Accepts the table and NUL-terminated enclosing type, protocol, associated-type and concrete-type names. Returns no value.

## `assoc_type_table_get`

```c
const char *assoc_type_table_get(const AssocTypeTable *at, const char *type_name, const char *protocol_name, const char *assoc_name);
```

Accepts the table and NUL-terminated enclosing type, protocol and associated-type names. Returns a borrowed NUL-terminated concrete-type name; `NULL` denotes absence.

## `assoc_type_table_free`

```c
void assoc_type_table_free(AssocTypeTable *at);
```

Releases the table's owned storage. The table object and supplied strings remain caller-owned. Returns no value.

## `ASTNodeKind`

`ASTNodeKind` is the syntax-node discriminator enum.

Declarations: `AST_SOURCE_FILE`, `AST_FUNC_DECL`, `AST_VAR_DECL`, `AST_LET_DECL`, `AST_CLASS_DECL`, `AST_STRUCT_DECL`, `AST_ENUM_DECL`, `AST_PROTOCOL_DECL`, `AST_EXTENSION_DECL`, `AST_IMPORT_DECL`, `AST_TYPEALIAS_DECL`, `AST_INIT_DECL`, `AST_DEINIT_DECL`, `AST_ACTOR_DECL`, `AST_PARAM`, `AST_ATTRIBUTE`, `AST_GENERIC_PARAM`, `AST_WHERE_CLAUSE`, `AST_PROTOCOL_REQ`, `AST_CONFORMANCE`, `AST_ENUM_CASE_DECL`, `AST_ENUM_ELEMENT_DECL`, `AST_SUBSCRIPT_DECL`.

Expressions: `AST_IDENT_EXPR`, `AST_INTEGER_LITERAL`, `AST_FLOAT_LITERAL`, `AST_STRING_LITERAL`, `AST_BOOL_LITERAL`, `AST_NIL_LITERAL`, `AST_CALL_EXPR`, `AST_MEMBER_EXPR`, `AST_SUBSCRIPT_EXPR`, `AST_BINARY_EXPR`, `AST_UNARY_EXPR`, `AST_ASSIGN_EXPR`, `AST_PAREN_EXPR`, `AST_ARRAY_LITERAL`, `AST_DICT_LITERAL`, `AST_TUPLE_EXPR`, `AST_CLOSURE_EXPR`, `AST_CLOSURE_CAPTURE`, `AST_TRY_EXPR`, `AST_AWAIT_EXPR`, `AST_CAST_EXPR`, `AST_OPTIONAL_CHAIN`, `AST_FORCE_UNWRAP`, `AST_TERNARY_EXPR`, `AST_KEY_PATH_EXPR`.

Statements: `AST_RETURN_STMT`, `AST_THROW_STMT`, `AST_IF_STMT`, `AST_GUARD_STMT`, `AST_FOR_STMT`, `AST_WHILE_STMT`, `AST_REPEAT_STMT`, `AST_DO_STMT`, `AST_SWITCH_STMT`, `AST_CASE_CLAUSE`, `AST_BREAK_STMT`, `AST_CONTINUE_STMT`, `AST_FALLTHROUGH_STMT`, `AST_DEFER_STMT`, `AST_EXPR_STMT`, `AST_BLOCK`, `AST_CATCH_CLAUSE`.

Type syntax and patterns: `AST_TYPE_IDENT`, `AST_PATTERN_ENUM`, `AST_PATTERN_TUPLE`, `AST_PATTERN_TYPE`, `AST_PATTERN_WILDCARD`, `AST_PATTERN_VALUE_BINDING`.

Optional binding: `AST_OPTIONAL_BINDING`.

## `ASTNode`

`ASTNode` is a caller-readable C record. `ASTNodeKind kind` identifies its syntax category. `ASTNode *first_child` begins the child sequence, and `ASTNode *next_sibling` links successive children; `NULL` terminates a sequence. `TypeInfo *type` carries the resolved type or is `NULL`.

`uint32_t tok_idx` selects a token in the node's associated token array. For named expression references, type identifiers, imports, attributes, generic parameters, protocol requirements, captures and string literals, that token supplies the spelling. Function declaration tokens identify the function name. `uint32_t arg_label_tok` selects an external argument-label token; `0` encodes no label.

`uint32_t tok_end` is the exclusive endpoint of the node's token interval `[tok_idx, tok_end)`.

Kind-specific payload fields are:

| Field | C type | Meaning |
| --- | --- | --- |
| `data.func.name_tok` | `uint32_t` | Function declaration name token. |
| `data.var.name_tok` | `uint32_t` | Name token for variable, constant, nominal, extension, alias and parameter declarations, enumeration elements, member access, key paths, optional bindings and named binding or enumeration patterns. |
| `data.binary.op_tok` | `uint32_t` | Operator token for binary, assignment, cast and unary prefix expressions. |
| `data.integer.ival` | `int64_t` | Integer literal value. |
| `data.flt.fval` | `double` | Floating-point literal value. |
| `data.boolean.bval` | `uint8_t` | Boolean literal: zero is false, nonzero is true. |
| `data.cas.is_default` | `uint8_t` | Zero/nonzero default-case marker. |
| `data.cas.has_guard` | `uint8_t` | Zero/nonzero case-filter marker. |
| `data.cas.where_expr` | `ASTNode *` | Case-filter expression, or `NULL` when absent. |

Property payloads under `data.var` expose the zero/nonzero `uint8_t` flags `is_computed`, `has_getter`, `has_setter`, `has_will_set`, and `has_did_set`. Their `ASTNode *` body fields are `getter_body`, `setter_body`, `will_set_body`, and `did_set_body`; an absent body is `NULL`.

Wrapper metadata uses `uint8_t data.var.has_wrapper` as a zero/nonzero marker and `uint32_t data.var.wrapper_type_tok` as the wrapper-name token index.

On a call expression, `ASTNode *data.call.resolved_callee_decl` is the selected declaration reference or `NULL`. A referenced declaration is inspectable through the same public node fields.

`uint64_t modifiers` carries symbolic masks `MOD_PUBLIC`, `MOD_FINAL`, `MOD_STATIC`, `MOD_OPEN`, `MOD_OVERRIDE`, `MOD_LAZY`, `MOD_MUTATING`, `MOD_PRIVATE`, `MOD_FILEPRIVATE`, `MOD_INTERNAL`, `MOD_PACKAGE`, `MOD_CAPTURE_WEAK`, and `MOD_PROTOCOL_ASSOC_TYPE`. On `AST_PATTERN_VALUE_BINDING`, the expression `(1u << 18)` selects the optional-binding marker.

### Declaration child roles

| Node | Child roles |
| --- | --- |
| `AST_SOURCE_FILE` | Top-level declarations and statement nodes. |
| `AST_VAR_DECL`, `AST_LET_DECL` | Type annotation when present, followed by initializer when present. Accessor and observer bodies use the property body fields. |
| `AST_FUNC_DECL` | Generic parameters, parameters, result type, constraints, attributes, and body, identified by their node kinds. Parameters form the signature's parameter sequence. |
| `AST_INIT_DECL`, `AST_SUBSCRIPT_DECL` | Parameters and signature type nodes; an initializer body is an `AST_BLOCK`. |
| `AST_DEINIT_DECL` | Body block. |
| `AST_CLASS_DECL`, `AST_STRUCT_DECL`, `AST_ENUM_DECL`, `AST_ACTOR_DECL`, `AST_EXTENSION_DECL` | Generic parameters, conformance and constraint nodes, and a member `AST_BLOCK`. |
| `AST_PROTOCOL_DECL` | Protocol requirement nodes. |
| `AST_PROTOCOL_REQ` | Parameter nodes and type annotations. |
| `AST_PARAM`, `AST_TYPEALIAS_DECL` | Type annotation. |
| `AST_GENERIC_PARAM` | A conformance node when present. |
| `AST_CONFORMANCE` | Type-syntax nodes identifying inherited types or protocols. |
| `AST_WHERE_CLAUSE` | Binary-shaped requirement nodes with left and right type operands; their `tok_idx` identifies the relation. |
| `AST_ENUM_CASE_DECL` | Enumeration element declarations. |

### Expression child roles

| Node | Child sequence |
| --- | --- |
| `AST_BINARY_EXPR`, `AST_ASSIGN_EXPR`, `AST_CAST_EXPR` | Left operand, right operand; the cast's right operand is a type node. |
| `AST_UNARY_EXPR`, `AST_PAREN_EXPR`, `AST_OPTIONAL_CHAIN`, `AST_FORCE_UNWRAP`, `AST_TRY_EXPR`, `AST_AWAIT_EXPR` | Operand or enclosed expression. |
| `AST_TERNARY_EXPR` | Condition, true expression, false expression. |
| `AST_CALL_EXPR` | Callee expression, then arguments, including a trailing closure argument. |
| `AST_MEMBER_EXPR` | Base expression. |
| `AST_SUBSCRIPT_EXPR` | Base expression, then index expressions in source order. |
| `AST_TUPLE_EXPR`, `AST_ARRAY_LITERAL` | Element expressions. |
| `AST_DICT_LITERAL` | Alternating key and value expressions. |
| `AST_CLOSURE_EXPR` | Capture nodes, parameter nodes, result-type annotation when present, then body statements. |
| `AST_CLOSURE_CAPTURE` | Capture initializer expression when present. |
| `AST_KEY_PATH_EXPR` | Root type node. |

### Statement and pattern child roles

| Node | Child sequence |
| --- | --- |
| `AST_BLOCK` | Statements and local declarations. |
| `AST_EXPR_STMT` | Expression. |
| `AST_RETURN_STMT`, `AST_THROW_STMT` | Carried expression when present. |
| `AST_IF_STMT` | Condition sequence, then-block, then an else-block or nested `AST_IF_STMT` when present. |
| `AST_GUARD_STMT` | Condition sequence, else-block. |
| `AST_FOR_STMT` | Binding parameter, sequence expression, optional filter expression, body block. |
| `AST_WHILE_STMT` | Condition sequence, body block. |
| `AST_REPEAT_STMT` | Body block, condition. |
| `AST_SWITCH_STMT` | Subject expression, then case clauses. |
| `AST_CASE_CLAUSE` | Pattern sequence when present, then statements. |
| `AST_DO_STMT` | Body block, then catch clauses. |
| `AST_CATCH_CLAUSE` | Optional pattern, optional filter expression, then body block. |
| `AST_DEFER_STMT` | Body block. |
| `AST_PATTERN_ENUM`, `AST_PATTERN_TUPLE` | Associated or tuple subpatterns. |
| `AST_PATTERN_TYPE` | Type-syntax node. |
| `AST_OPTIONAL_BINDING` | Bound expression. |

A binding-cast pattern is represented by an `AST_PATTERN_TUPLE` whose children are the binding pattern and type pattern.

## `MOD_PUBLIC`

`MOD_PUBLIC` is a bit mask used with `ASTNode.modifiers`. Public declaration marker. A bitwise AND with this mask gives zero for absence and nonzero for presence.

## `MOD_FINAL`

`MOD_FINAL` is a bit mask used with `ASTNode.modifiers`. Final declaration marker. A bitwise AND with this mask gives zero for absence and nonzero for presence.

## `MOD_STATIC`

`MOD_STATIC` is a bit mask used with `ASTNode.modifiers`. Static declaration marker. A bitwise AND with this mask gives zero for absence and nonzero for presence.

## `MOD_CAPTURE_WEAK`

`MOD_CAPTURE_WEAK` is a bit mask used with `ASTNode.modifiers`. Weak capture marker on `AST_CLOSURE_CAPTURE`. A bitwise AND with this mask gives zero for absence and nonzero for presence.

## `MOD_PROTOCOL_ASSOC_TYPE`

`MOD_PROTOCOL_ASSOC_TYPE` is a bit mask used with `ASTNode.modifiers`. Associated-type requirement marker on `AST_PROTOCOL_REQ`. A bitwise AND with this mask gives zero for absence and nonzero for presence.

## `ast_kind_name`

```c
const char *ast_kind_name(ASTNodeKind k);
```

Accepts an `ASTNodeKind` and returns its borrowed NUL-terminated textual label.

`AST_SOURCE_FILE` has label `source_file`.

`AST_FUNC_DECL` has label `func_decl`.

`AST_VAR_DECL` has label `var_decl`.

`AST_LET_DECL` has label `var_decl`.

`AST_CLASS_DECL` has label `class_decl`.

`AST_STRUCT_DECL` has label `struct_decl`.

`AST_ACTOR_DECL` has label `actor_decl`.

`AST_ENUM_DECL` has label `enum_decl`.

`AST_ENUM_CASE_DECL` has label `enum_case_decl`.

`AST_ENUM_ELEMENT_DECL` has label `enum_element_decl`.

`AST_PROTOCOL_DECL` has label `protocol_decl`.

`AST_EXTENSION_DECL` has label `extension_decl`.

`AST_TYPEALIAS_DECL` has label `typealias_decl`.

`AST_PARAM` has label `parameter`.

`AST_GENERIC_PARAM` has label `generic_param`.

`AST_WHERE_CLAUSE` has label `where_clause`.

`AST_PROTOCOL_REQ` has label `protocol_requirement`.

`AST_CONFORMANCE` has label `conformance`.

`AST_RETURN_STMT` has label `return_stmt`.

`AST_IF_STMT` has label `if_stmt`.

`AST_GUARD_STMT` has label `guard_stmt`.

`AST_BLOCK` has label `brace_stmt`.

`AST_EXPR_STMT` has label `expr_stmt`.

`AST_IDENT_EXPR` has label `unresolved_decl_ref_expr`.

`AST_INTEGER_LITERAL` has label `integer_literal_expr`.

`AST_FLOAT_LITERAL` has label `float_literal_expr`.

`AST_STRING_LITERAL` has label `string_literal_expr`.

`AST_BOOL_LITERAL` has label `boolean_literal_expr`.

`AST_CALL_EXPR` has label `call_expr`.

`AST_MEMBER_EXPR` has label `unresolved_dot_expr`.

`AST_BINARY_EXPR` has label `binary_expr`.

`AST_ASSIGN_EXPR` has label `assign_expr`.

`AST_ARRAY_LITERAL` has label `array_expr`.

`AST_DICT_LITERAL` has label `dictionary_expr`.

`AST_CLOSURE_EXPR` has label `closure_expr`.

`AST_AWAIT_EXPR` has label `await_expr`.

`AST_CAST_EXPR` has label `cast_expr`.

`AST_TYPE_IDENT` has label `type_ident`.

`AST_OPTIONAL_BINDING` has label `optional_binding_cond`.

`AST_UNARY_EXPR` has label `prefix_unary_expr`.

`AST_PAREN_EXPR` has label `paren_expr`.

Type-syntax labels begin with `type_`.

## `aro_dump_json`

```c
void aro_dump_json(const AROResult *r, FILE *out);
```

`out` is a caller-selected `FILE *` stream. The output is a UTF-8 JSON node object:

| Field | JSON form | Meaning |
| --- | --- | --- |
| `kind` | string | Node label returned by `ast_kind_name`. |
| `value` | string, number, or Boolean | Node payload, when present. |
| `children` | array of node objects | Child nodes; a leaf can omit this field or use an empty array. |

Named declarations and parameters carry their names as string payloads; type identifiers and expression references carry their spellings; operators carry the operator spelling. String-literal payloads contain the source lexeme, including delimiters. Integer and floating-point payloads are JSON numbers; Boolean payloads are `true` or `false`. JSON string syntax carries quotation marks, backslashes, control characters and Unicode text.

## `aro_dump_text`

```c
void aro_dump_text(const AROResult *r, FILE *out);
```

`out` is a caller-selected `FILE *` stream. The output is UTF-8 text. Each nesting level contributes `2` leading spaces. A node record is `<indent><kind>` or `<indent><kind>(<payload>)`, followed by a newline. `<kind>` is the label returned by `ast_kind_name`.

The payload carries declaration names, reference or type spellings, operator spellings, or literal values. Textual payloads are raw text inside the parentheses, including source delimiters for string literals. Integer and floating-point values use numeric text; Boolean values use `true` or `false`.

## `aro_dump_sexpr`

```c
void aro_dump_sexpr(const AROResult *r, FILE *out);
```

`out` is a caller-selected `FILE *` stream. The UTF-8 output consists of one nested expression with form `(<kind> [<payload>] <child> ...)`, where square brackets here mark the optional payload. `<kind>` is the label returned by `ast_kind_name`; each child has the same parenthesized form. Inter-token whitespace separates labels, payloads and children.

Payloads use JSON scalar syntax: quoted strings for declaration names, reference or type spellings, operators and string-literal source lexemes; numbers for integer and floating-point values; `true` or `false` for Boolean values.

## `aro_dump_json_string`

```c
char *aro_dump_json_string(const AROResult *r);
```

Returns caller-owned NUL-terminated text using the output grammar of `aro_dump_json`. Release it with `aro_free`. `NULL` is the absence carrier.

## `aro_dump_text_string`

```c
char *aro_dump_text_string(const AROResult *r);
```

Returns caller-owned NUL-terminated text using the output grammar of `aro_dump_text`. Release it with `aro_free`. `NULL` is the absence carrier.

## `aro_dump_sexpr_string`

```c
char *aro_dump_sexpr_string(const AROResult *r);
```

Returns caller-owned NUL-terminated text using the output grammar of `aro_dump_sexpr`. Release it with `aro_free`. `NULL` is the absence carrier.

## `AROProject`

`AROProject` is an opaque native C project-discovery handle, obtained from `aro_project_open` and released with `aro_project_free`. Project query strings are borrowed from that handle.

## `aro_project_open`

```c
AROProject *aro_project_open(const char *root_dir);
```

`root_dir` is a NUL-terminated directory path. Returns an owned `AROProject *` whose discovered modules are available through project queries.

## `aro_project_free`

```c
void aro_project_free(AROProject *p);
```

Releases the project handle and its borrowed outputs. Returns no value.

## `aro_project_module_count`

```c
size_t aro_project_module_count(const AROProject *p);
```

Returns the number of discovered modules; module indices are zero-based.

## `aro_project_module_name`

```c
const char *aro_project_module_name(const AROProject *p, size_t i);
```

Returns the borrowed NUL-terminated module name for index `i`; `NULL` is the absence carrier.

## `aro_project_module_kind`

```c
const char *aro_project_module_kind(const AROProject *p, size_t i);
```

Returns a borrowed NUL-terminated target-kind label: `xcode-target` for an Xcode target, `spm-target` for an ordinary SwiftPM target, `spm-executable` for an executable SwiftPM target, or `spm-test` for a SwiftPM test target. `NULL` is the absence carrier.

## `aro_project_module_dir`

```c
const char *aro_project_module_dir(const AROProject *p, size_t i);
```

Returns the borrowed NUL-terminated absolute source-root directory for module `i`; `NULL` is the absence carrier.

For an Xcode target with explicit source-build-phase membership, the directory denotes the project root. For a synchronized-folder target, it denotes the synchronized source directory.

## `aro_project_module_file_count`

```c
size_t aro_project_module_file_count(const AROProject *p, size_t i);
```

Returns the number of discovered source files in module `i`; file indices are zero-based within that module. The absent-module count is `0`.

## `aro_project_module_file`

```c
const char *aro_project_module_file(const AROProject *p, size_t i, size_t j);
```

Returns the borrowed NUL-terminated absolute path of source file `j` in module `i`; `NULL` is the absence carrier.

## `aro_project_module_dep_count`

```c
size_t aro_project_module_dep_count(const AROProject *p, size_t i);
```

Returns the number of in-project dependencies of module `i`; dependency indices are zero-based. The absent-module count is `0`.

## `aro_project_module_dep`

```c
size_t aro_project_module_dep(const AROProject *p, size_t i, size_t k);
```

Returns the project module index of dependency `k` of module `i`. `SIZE_MAX`, equivalently `(size_t)-1`, is the absence carrier.

## `aro_project_external_import_count`

```c
size_t aro_project_external_import_count(const AROProject *p);
```

Returns the number of external imported modules, indexed from zero.

## `aro_project_external_import`

```c
const char *aro_project_external_import(const AROProject *p, size_t k);
```

Returns the borrowed NUL-terminated external module name at index `k`; `NULL` is the absence carrier.

## `aro_project_entry_module`

```c
size_t aro_project_entry_module(const AROProject *p);
```

Returns the project module index of the executable entry. `SIZE_MAX` denotes no entry.

## `aro_project_compile_order`

```c
size_t aro_project_compile_order(const AROProject *p, size_t *out, size_t cap);
```

`out` is a caller-owned array of `size_t` module indices with `cap` slots. Returns the number of entries actually written; these entries form the dependency-order result.

## `aro_project_harvest_frameworks`

```c
size_t aro_project_harvest_frameworks(const AROProject *p, AROVocab *v);
```

Accepts a discovered project and destination vocabulary. Its observable output is the vocabulary's queryable type surface.

## `aro_project_harvest_packages`

```c
size_t aro_project_harvest_packages(const AROProject *p, AROVocab *v);
```

Accepts a discovered project and destination vocabulary. Its observable output is the vocabulary's queryable type surface.

## `aro_project_harvest_own_headers`

```c
size_t aro_project_harvest_own_headers(const AROProject *p, AROVocab *v);
```

Accepts a discovered project and destination vocabulary. Its observable output is the vocabulary's queryable type surface.

## `aro_project_analyze_module`

```c
AROModule *aro_project_analyze_module(const AROProject *p, size_t i);
```

Accepts a project and module index. Returns an owned `AROModule *`, released with `aro_module_free`; `NULL` is the refusal carrier.

File-read failure diagnostics appear on `stderr` as `warning: <message>`. The message carries the unreadable source file's path.

## `aro_project_analyze_module_resolved`

```c
AROModule *aro_project_analyze_module_resolved(const AROProject *p, size_t i, AROVocab *shared_vocab);
```

Accepts a project, module index and mutable shared vocabulary. Returns an owned `AROModule *`, released with `aro_module_free`; `NULL` is the refusal carrier. Published type surfaces are read through queries on `shared_vocab`.

File-read failure diagnostics appear on `stderr` as `warning: <message>`. The message carries the unreadable source file's path.

## `aro_project_set_sdk_vocabulary`

```c
void aro_project_set_sdk_vocabulary(AROProject *p, const struct AROVocab *v);
```

Accepts a project and borrowed supplementary SDK vocabulary. Returns no value.

## `make`

From the product root, the build entry is:

```sh
make -j2 'CFLAGS=-std=c11 -D_GNU_SOURCE -Wall -Wextra -Wpedantic -g -O0' debug
```

`CFLAGS` is a Make command-line variable. A successful build exits `0` and supplies the static archive `build/native/libAroFrontend.a`.

## `tests/stubs.c`

`tests/stubs.c` is the native host SDK provider C source. It is compiled and linked together with the static archive by analysis consumers.

## `.arovocab`

Portable vocabulary text is UTF-8, with one record per line. Its first line is `arovocab 1`, `arovocab 2`, or `arovocab 3`.

Record forms are:

| Form | Meaning |
| --- | --- |
| `module <module-name> <type-count>` | Starts a module section; the decimal count is its number of type records. |
| `import <module-name>` | A dependency name in the current module section. |
| `<type-tag> <type-name>` | A type record in the current module. |
| `<type-tag> <type-name> : <conformance-name> ...` | A type record with space-separated direct conformances. |
| `\t<member-tag> <signature>` | A member of the preceding type; `\t` denotes a literal tab and the tag is followed by one space. |

Module and type names are single tokens. A member signature occupies the remainder of its line, using the signature form of `aro_vocab_member_signature`.

Type tags are `S` (structure), `C` (class), `E` (enumeration), `P` (protocol), `A` (actor), and `T` (type alias). Member tags are `f` (function), `p` (property), `i` (initializer), `s` (subscript), and `c` (enumeration case).

## `Package.swift`

A SwiftPM package manifest is named `Package.swift` in the package root. It is Swift source containing a `Package(...)` declaration with `name: "<package-name>"`, `dependencies: [...]`, and `targets: [...]` arguments.

Target declaration forms are `.target(name: "<target-name>")`, `.executableTarget(name: "<target-name>")`, and `.testTarget(name: "<target-name>")`. A local dependency has form `.package(path: "<relative-package-path>")` or `.package(name: "<package-name>", path: "<relative-package-path>")` within the dependencies list.

## `project.pbxproj`

Xcode project metadata is stored at `<project-name>.xcodeproj/project.pbxproj`. The text uses brace-delimited dictionaries with `key = value;` entries and parenthesized, comma-separated lists. Its `objects` dictionary maps object identifiers to records.

The record discriminator is `isa`. These fields name the exchanged records and their references:

| `isa` value | Fields |
| --- | --- |
| `PBXNativeTarget` | `name`: target name; `fileSystemSynchronizedGroups`: group identifiers; `buildPhases`: build-phase identifiers. |
| `PBXFileSystemSynchronizedRootGroup` | `path`: source directory; `sourceTree`: path-base marker. |
| `PBXGroup` | `path`: directory; `sourceTree`: path-base marker; `children`: file or group identifiers. |
| `PBXFileReference` | `path`: source-file path; `sourceTree`: path-base marker. |
| `PBXBuildFile` | `fileRef`: file-reference identifier. |
| `PBXSourcesBuildPhase` | `files`: build-file identifiers. |

The group-relative `sourceTree` spelling is `"<group>"`. Identifiers in reference lists name records in the same `objects` dictionary.

## `.swift`

Swift source files use the `.swift` suffix and contain UTF-8 source text. Xcode source paths are named by its project metadata.

SwiftPM source layouts use `Sources/<target-name>/` for ordinary and executable targets and `Tests/<target-name>/` for test targets. A flat source root is `Sources/`; a package-named source root is `<package-root>/<package-name>/`. Source files can occur in nested directories.

Vendored Swift source paths are under `Pods/<dependency-name>/` or `Carthage/Checkouts/<dependency-name>/`, with `.swift` source files below those roots.

The source spellings for wrapper and builder annotations are `@propertyWrapper` and `@resultBuilder`; an application is `@<declared-type-name>`. Wrapper member names are `wrappedValue` and `projectedValue`, and the projected-reference spelling is `$<property-name>`. Builder operation names are `buildBlock` (block combination), `buildExpression` (expression conversion), and `buildFinalResult` (final result).

Concurrency spellings are `async`, `await`, `actor`, `@MainActor`, `nonisolated`, `@Sendable`, and the `Sendable` protocol name. Import attributes are `@testable` and `@_exported`.

Collection member spellings are `count` (size), `isEmpty` (emptiness), `first` and `last` (end elements), `sorted()` and `reversed()` (ordered copies), `keys` and `values` (dictionary components), and `contains(...)` (membership). String checks use `hasPrefix(...)` and `hasSuffix(...)`; conversions use `uppercased()` and `lowercased()`. Set relation calls use `isSubset(of: ...)`, `isSuperset(of: ...)`, and `isDisjoint(with: ...)`.

## `.swiftinterface`

Textual Swift module interfaces use the `.swiftinterface` suffix. Their contents are UTF-8 Swift declaration text.

Dependency interfaces reside below `Pods/<dependency-name>/` or `Carthage/Checkouts/<dependency-name>/`. A Carthage framework interface path has form `Carthage/Build/<platform>/<module>.framework/Modules/<module>.swiftmodule/<architecture>.swiftinterface`.

## `.h`

Objective-C header files use the `.h` suffix and contain Objective-C declaration text. Headers belonging to the project itself occur below the module's source directory.

Bundled framework header paths have form `<bundle-path>/<bundle-name>.xcframework/<slice>/<module>.framework/Headers/<header>.h`. Framework headers can contain multiple `.h` files.

Vendored headers reside below `Pods/<dependency-name>/`, `Carthage/Checkouts/<dependency-name>/`, or `Carthage/Build/<platform>/<module>.framework/Headers/`.
