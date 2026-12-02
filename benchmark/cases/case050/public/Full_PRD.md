# VELNORA Full Product Requirements

VELNORA — Velnora: validate, normalize, resolve — validates data, expresses schemas and policies, and derives configuration. Its command-line tools and Go integration connect these capabilities to data formats, modules, workflows and editors.

### FP-01: VELNORA source and expression evaluation

- VELNORA accepts source documents and individual expressions containing nulls, booleans, integers, decimal numbers, strings, byte sequences, structs and lists, and produces their evaluated values. A syntactically malformed document or expression is refused as invalid source with its source location.

- Integer values are represented exactly through at least 256 bits. Decimal values retain at least 256 bits of significand precision and a signed binary exponent of at least 16 bits. An integer that cannot be represented exactly is refused; a decimal that exceeds the supported exponent range is refused, and a decimal that exceeds the supported precision is rounded to the nearest representable value.

- Numeric arithmetic supports addition, subtraction, multiplication and division, and unary signs. Division returns the numeric quotient, including a non-integral decimal result from integer operands; division by zero is an arithmetic failure. Ordered comparisons apply to two numbers, two strings or two byte sequences of the same kind and compare their values or contents in order. Pattern matching compares a string and a regular-expression operand and yields whether they match; incompatible operand kinds are type errors. Boolean conjunction, disjunction and negation operate on booleans; operands of an incompatible type are refused as type errors.

- String and byte-sequence literals support escaped content, multiline content and caller-selected raw delimiters. Evaluation preserves the resulting characters or bytes; invalid escapes and invalid Unicode scalar escapes are refused as malformed literals.

- Strings and byte sequences can be concatenated and repeated an integral number of times from zero through 1,000,000 inclusive. Repetition counts outside that range are refused as invalid operands. Equality compares concrete values recursively: numbers with the same numeric value compare equal across integer and decimal kinds; other different kinds compare unequal. Lists compare by length and corresponding elements, and structs by ordinary field labels and corresponding values, ignoring field order and closedness.

- Grouping overrides precedence. From highest to lowest, precedence is unary operations, multiplication and division, addition and subtraction, comparisons and pattern matching, boolean conjunction, boolean disjunction, unification, and alternatives. Binary operations at the same precedence associate from left to right. A caller can select one or more expressions within a configuration and receive each selected value; an unresolved name or a selection on an incompatible value is an evaluation failure.

### FP-02: Constraint unification, alternatives and defaults

- Combining VELNORA constraints accepts exactly the values satisfying every contributing constraint. Repeated declarations of a field constrain the same field; incompatible concrete values or disjoint type and bound constraints produce a conflict identifying the affected value.

- Null, boolean, integer, decimal number, string and byte-sequence constraints restrict their corresponding kinds of value. Numeric lower and upper bounds distinguish inclusive from exclusive endpoints, and a numeric value outside an imposed bound is refused as a constraint violation.

- Alternatives admit a value when at least one alternative admits it. Combining alternatives with further constraints retains the compatible alternatives; an empty set of compatible alternatives is a conflict. Equivalent surviving alternatives do not create ambiguity.

- A marked default expresses a preference within an alternative without excluding the other alternatives from later refinement. A value-demanding operation uses the preference when it determines one concrete value; a compatible explicitly supplied value can select a different alternative.

- When default-bearing constraints are unified, their preferred values are constrained by every contributing constraint; incompatible preferences cannot produce a preferred result. A marked alternative remains preferred only while it survives refinement. If all marked alternatives are eliminated, the remaining alternatives are treated as having no preference. A value-demanding operation uses a surviving preference only when it determines one concrete value; multiple remaining values without a concrete preference remain incomplete.

- An incomplete constraint remains available for additional refinement and for VELNORA schema output. An operation requiring concrete data refuses a value that still admits multiple choices or has only a type or bound, identifying the unresolved value.

### FP-03: Structural schemas and field constraints

- Struct constraints combine fields recursively by their labels. Open structs accept additional fields; closed structs refuse fields not declared or admitted by a pattern or explicit opening. Referencing a definition closes its nested struct constraints except where additional fields are explicitly allowed.

- An optional field constrains a field only when it is present and does not create a data field by itself. A required field must be present when complete data is requested; its absence is a missing-required-field failure. A present field that contradicts either kind of constraint is a constraint violation.

- A field-name pattern constrains every present field whose label matches the pattern, and all matching patterns apply together. A pattern alone does not create matching fields. A conflicting value in a matching field is refused at that field.

- Definitions and hidden fields can supply constraints and intermediate values without becoming ordinary exported data. They need not be concrete for ordinary data export, but their constraints still govern ordinary fields that refer to them.

- A closed list fixes its length and constrains each position. An open list fixes a prefix and constrains additional elements by its tail constraint. Combining lists unifies corresponding positions and rejects incompatible lengths or element constraints.

- Embedding a struct combines its constraints with the surrounding struct. Under VELNORA language version 0.18.0, embedding a closed value retains its closedness; explicitly spreading that value permits additional fields while retaining its field constraints.

### FP-04: References, comprehensions and interpolation

- A field reference resolves to the declaration visible in its lexical scope, including forward references. A nested declaration shadows the same name in an enclosing scope. Local bindings and aliases retain the identity of the value or field they name; an undeclared reference is an unresolved-reference failure.

- A caller can select a struct field or list element using a concrete label or index. Missing fields, out-of-range indices and selections on incompatible types fail at the selection. A computed label or index that is still undetermined cannot supply a concrete selection.

- List and struct comprehensions generate content from supplied list elements or struct fields, can nest iterations, bind intermediate expressions and filter with boolean conditions. List generation preserves list iteration order; fields generated with the same label are unified.

- Conditional declarations contribute their content when their condition is true and omit it when false. A non-boolean condition is a type failure, and an unresolved condition leaves the generated content incomplete.

- Interpolation constructs string or byte-sequence content and dynamic field labels from the values of its embedded expressions. An expression without a concrete interpolatable value prevents the corresponding content from becoming concrete.

- A cycle consisting of field references can resolve when compatible concrete information fixes the referenced value. A cycle that supplies no concrete information remains incomplete; contradictory constraints within a cycle produce a conflict.

### FP-05: Value inspection, refinement and comparison

- A caller can inspect the possible kinds of a VELNORA value, distinguish an existing value from a missing selection, and distinguish a concrete value, an incomplete value and a conflicting value. Reading a concrete scalar as an incompatible type fails as a type mismatch; conversion outside a requested numeric range fails as out of range.
  A missing selection that its containing structure still permits is incomplete rather than conflicting.

- A caller can navigate nested fields and list positions, enumerate ordinary present fields and iterate list elements in list order. Optional fields, definitions and hidden fields are excluded from ordinary field enumeration by default and can be requested explicitly with their categories distinguishable.

- A caller can refine a value at a selected path with additional data or constraints and receive the refined value while the original value retains its previous meaning. Refinement creates admissible missing structure and refuses a conflicting value or a path disallowed by a closed structure.

- For concrete values, semantic equality compares their values recursively and ignores optional field constraints. A schema-containment comparison succeeds when the candidate is an instance of the accepting schema and otherwise returns an incompatibility failure; closedness and caller-selected final-data treatment affect which fields are permitted.

- A caller can obtain VELNORA source representing a value while retaining unresolved constraints, or request only concrete data. Source documentation, attributes, field locations and the target of a resolvable field reference can be inspected independently of the value data; a non-reference does not report a reference target.

### FP-06: Package loading and configurable inputs

- A package instance combines source files with the selected package name from its directory and ancestor directories up to its module root. Imports expose the selected package and keep hidden names private to their package. Missing imports, import cycles and an ambiguous package choice are loading failures.

- Callers can load a package, an explicit collection of VELNORA files, or packages selected by a recursive local-directory pattern. Recursive selection excludes nested modules. Ordinary discovery excludes dot-prefixed and underscore-prefixed files and directories, reserved test files and workflow tool files; explicitly selected ordinary hidden filenames are accepted. Tool files are included for workflow commands in the explicitly selected packages.

- An explicitly selected collection of files is evaluated independently of unselected files. With no input selection, commands use the single named package in the working directory; absence of that package or multiple eligible packages requires a valid explicit selection.

- A source file with a build condition is included exactly when the caller-supplied tags satisfy its boolean condition. A source file marked ignored is excluded. A malformed build condition is refused as invalid selection metadata.

- Injection refines tagged fields with caller-supplied strings, integers, numbers or booleans; strings are the default. Declared shorthand values select their associated string. Injection is refused for an invalid value of the declared type, a conflicting field constraint or a tag that identifies neither a field nor a build condition.

- When system-variable injection is requested, tagged fields can receive the current time, operating system, architecture, working directory, username, hostname or a random 128-bit integer, drawn afresh and uniformly from 0 through 2^128-1 for each evaluation that requests it. Explicit caller-supplied tag values take precedence over system-derived values.

- Source evaluation honors the language version declared by its module. For source outside a versioned module, a file-level version overrides a caller-selected language version. A file-level version declaration inside a versioned module is refused, and the caller-selected version does not override that module. Module language versions must be canonical semantic versions from 0.8.0-alpha.0 through 0.18.0, inclusive; versions outside that range are refused. Legacy prefix field aliases are accepted under language version 0.17.0 and refused under 0.18.0.

### FP-07: Module management and distribution

- A caller can initialize a VELNORA module with a module identity and language version, inspect or edit its identity and declared dependencies, and rename it with corresponding updates to imports referring to that module. Initializing an existing module is refused; malformed identities, incompatible major versions and invalid language versions are refused as invalid module metadata.

- When dependencies are resolved through a dependency update request, resolution selects the highest version required by the selected dependency graph for each module major version. Loading or tidying a manually inconsistent dependency description does not guarantee this reconciliation when all imported packages are already available. Different major versions can coexist. An import without an explicit major version uses the declared default major version; an unresolved or ambiguous major version is refused.

- A caller can add or change a dependency to a specified version or the latest non-prerelease release within a requested major or minor version. A downgrade that contradicts another dependency requirement is refused. Tidying adds needed dependencies and removes unused dependencies; checking tidiness reports whether metadata would need changing without rewriting it.

- A main module can replace dependencies with a specified module version or a local module directory for local development. If a version replacement target already has a version requirement in the effective dependency description, its selected dependency version takes precedence over the version written in the replacement. Local replacement content takes precedence for that main module, including its subpackages. A missing replacement or incompatible replacement-module identity is a resolution failure. Local-only dependency editing and tidying leave the published dependency description unchanged.

- Callers can publish versioned modules to a configured local OCI registry and fetch those modules for imports, including transitive dependencies. Registry routing can choose destinations by module-path prefix, with the most specific matching prefix taking precedence. Missing versions, unavailable registries and refused registry access remain observable failures.

- For a structurally valid module description without a direct dependency on itself, publication refuses a malformed release version, a release whose major version disagrees with the module identity, or dependency metadata that is not tidy. A publication preview performs validation without creating a published release. Publishing the same version with different contents is refused; an identical republication succeeds.

- A caller can copy a module and its required dependency versions between configured registries, or select only the named module for copying. The copied versions remain usable for subsequent imports from the destination. A required module that cannot be read or written causes the copy operation to fail.

### FP-08: Reusable configuration data operations

- VELNORA expressions can transform supplied strings by concatenating with separators, splitting at a supplied separator, replacing a specified number of matches, repeating content, changing letter case and trimming a caller-supplied set of boundary characters. Unicode-code-point slicing and byte slicing retain their respective units; invalid slice bounds are refused.

- Regular-expression operations test matches, extract matches and captured groups, replace matched text and constrain strings to match or not match a pattern. Malformed patterns are refused as invalid patterns. Length validators measure strings in Unicode code points and accept exactly the caller-specified inclusive minimum or maximum.
  Regular-expression replacement text expands capture references written as `$name` or `${name}`, where the name is a capture number or capture name.

- List operations concatenate, repeat, reverse, select prefixes, drop leading items to obtain a suffix, slice and flatten lists to a caller-selected nesting depth. A negative flattening depth expands all nested lists. A prefix count larger than the list length returns the available list; dropping more leading items than the list contains returns an empty list. Invalid slice bounds are refused.

- Lists can be sorted using a caller-supplied ordering or by increasing string order, retaining the relative order of equal elements. Numeric reductions provide sum, product, minimum and maximum for nonempty numeric lists. List validators enforce caller-supplied item-count bounds, uniqueness and a constraint on the number of elements matching a supplied schema.

- Numeric utilities round finite numbers down, up, toward zero, to the nearest integer with halves away from zero, or to the nearest integer with ties to even. A multiple-of validator accepts exactly integral multiples of a supplied nonzero number; a zero divisor is refused as an arithmetic failure.

- Struct size validators count ordinary present data fields, excluding hidden fields, definitions and optional field constraints, and enforce caller-specified inclusive minimum or maximum field counts.

- Time operations parse and format caller-supplied timestamps and durations, compare instants and add or subtract supplied durations. Valid RFC 3339 timestamps preserve their instant and offset interpretation; an invalid calendar date or unparseable duration is refused as malformed time data. Duration text consists of an optional sign followed by decimal quantities with hour (`h`), minute (`m`), second (`s`), millisecond (`ms`), microsecond (`us`, `µs` or `μs`) or nanosecond (`ns`) units; zero may also be written as `0`. Formatting preserves the supplied duration's value without requiring one particular combination of units.

- Network operations validate textual or byte-list IPv4 and IPv6 addresses, recognize CIDR subnet notation and convert valid addresses between text and byte-list representations without changing the address. Invalid addresses are refused by conversion and rejected by address validators.

- For caller-supplied bytes, digest operations produce MD5 under RFC 1321 and SHA-1, SHA-224, SHA-256, SHA-384, SHA-512, SHA-512/224 and SHA-512/256 under FIPS PUB 180-4. String inputs supply their UTF-8 bytes as the message, in order.

- Message authentication produces HMAC under FIPS PUB 198-1 using the caller-supplied key, message and choice of MD5, SHA-1, SHA-224, SHA-256, SHA-384, SHA-512, SHA-512/224 or SHA-512/256, with digest definitions from RFC 1321 and FIPS PUB 180-4. Strings supply their UTF-8 bytes; an unrecognized digest choice is refused.

- Ed25519 verification under RFC 8032 section 5.1 uses the caller-supplied public key, message and signature, treating strings as UTF-8 bytes. A valid signature is accepted and a signature that does not authenticate the message is rejected. A public key whose byte length is not 32 is refused as an invalid public key.

### FP-09: Data import, composition and export

- Callers can read JSON, JSON Lines, YAML, TOML, INI, plain text and binary data into VELNORA values or VELNORA source. JSON, YAML and TOML retain scalar values, nested objects and ordered arrays that their formats can represent. Text input becomes a string and binary input preserves its bytes. Malformed structured input is refused with source context.

- Imported data can be combined at its root, placed under caller-selected nested labels, grouped into a list, or handled as separate documents. Computed placement labels may use the record data, source filename, record index and total record count. Records grouped at the same list destination retain input order; conflicting records unified at the same destination fail as conflicts.

- Multi-document YAML and JSON Lines expose each document as a separate value. Import can collect them into a list, place them by computed labels or write separate VELNORA documents. A multi-document input without a selected treatment that can represent its separate values is refused as an ambiguous document-composition request.

- Concrete configurations or selected expressions can be exported as JSON, a stream of JSON values, YAML, TOML, INI, text, binary or VELNORA. JSON is the default export representation. JSON value streams retain the selected values and their order without requiring one physical line per value. Text output requires a string, binary output requires a string or bytes, and a format unable to represent the supplied value refuses it as an incompatible value. VELNORA schema output can retain unresolved constraints; data-only output requires concrete values.

- Import can write generated VELNORA documents to caller-selected destinations. Existing destination files are preserved unless overwrite is requested. A write failure remains an operation failure rather than a successful conversion.

- Base64 conversion encodes the supplied byte sequence using the standard padded alphabet in RFC 4648 section 4 and decodes that representation to its bytes. Hexadecimal conversion uses RFC 4648 section 8 on the supplied byte sequence. Malformed encoded input is refused as invalid encoded data.

- The supported XML interpretation converts element nesting into nested values, preserves attributes separately from child elements, and preserves leaf text. Repeated children with the same element name remain grouped in their input order. XML input requires explicit selection of this interpretation, XML output is unsupported, and mixed element content containing both child elements and non-whitespace text is refused.

- Generic INI reads global properties and named sections as strings with surrounding value whitespace removed; quotes, backslashes and comment characters within values remain literal. Repeated section headers reopen a section. Repeated keys, empty keys, empty section names and property lines without a delimiter are refused as malformed INI.

- INI additionally supports the Git, Python, systemd and Windows flavors. Git folds section and key case, retains quoted subsection case, decodes quoted escapes, collects repeated keys and accepts bare keys as Boolean true and assigned values as strings. Python folds key case, preserves section case, keeps values uninterpolated, supports indented continuation lines and refuses repeated keys or sections. systemd preserves case and literal quotes, collects repeated keys and joins backslash continuations with a space. Windows matches names without regard to case, strips enclosing quotes and uses the first duplicate key and first duplicate section.

- INI export writes global properties and section objects so that re-reading with the same flavor preserves the representable values as strings. A nested object or repeated value that the selected flavor cannot represent is refused with the affected value identified, and the refused export delivers no partial INI document.

### FP-10: Data and schema validation

- A caller can validate VELNORA configurations and JSON, JSON Lines, YAML, TOML or plain-text data against a supplied VELNORA schema. Validation succeeds when the resulting value satisfies the schema. Data-document failures identify the conflicting or missing required field. Configuration conflicts identify the affected field; configuration completeness failures identify unresolved or missing required fields when concrete-value diagnostics are explicitly requested.

- Schema selection can identify a nested schema expression, and multiple selected schemas all constrain the data. An unresolved schema selection is a missing-schema failure. Supplying data documents without a schema to the data-validation command is refused.

- Data files and stream documents are validated individually by default, so one invalid document makes the operation fail without merging that document into another. A caller can instead request validation of the combined list of documents from a single stream file against a list schema.

- Configuration validation requires concrete ordinary fields by default and fails for incomplete configurations. The caller can explicitly allow incomplete values to check consistency alone, or explicitly require concreteness to receive the unresolved fields. Data-document validation requires concrete resulting data.

- Data-document validation diagnostics distinguish a type or value conflict, an unfulfilled required field and an unresolved value, and identify the affected nested location and available source locations. Configuration completeness failures may provide only a failure summary by default; explicitly requesting concrete values supplies the affected fields and available source locations. A missing required field has no data-source location when no corresponding data token exists. A successful validation produces no validation error.

### FP-11: JSON Schema interoperability

- A caller can translate a JSON Schema into VELNORA constraints for JSON Schema drafts 4, 6, 7, 2019-09 and 2020-12. For schemas formed from primitive types, constants, enumerations, numeric bounds and multiples, string length and patterns, object properties and required fields, additional-property constraints, a single schema applied to array items, array length constraints, and nonempty schema conjunctions and alternatives, the translated schema preserves acceptance of data under the declared draft. The input schema and instance data determine acceptance; absent a declared or caller-selected draft, draft 2020-12 applies.

- Schema references within the supplied document retain their target constraints, including references among named definitions. A caller can extract the schema at a selected location or a collection of named schemas. A nonexistent selected root or unresolved reference is a schema-resolution failure.

- Ordinary translation can retain usable constraints from a schema containing unknown keywords or unsupported features. Strict keyword checking refuses keywords outside the selected draft vocabulary. Strict feature checking refuses recognized features whose validation meaning cannot be preserved; dynamic reference and dynamic anchor declarations are among these refused features. Combined strict checking applies both refusals.

- A caller can generate JSON Schema draft 7 or draft 2020-12, or the schema dialect used by OpenAPI 3.0, from VELNORA constraints on primitive kinds, numeric bounds, string patterns and lengths, object properties and presence, lists, enums and alternatives that the target dialect can represent. The generated schema preserves acceptance for these representable constraints; draft 2020-12 is the default target. Closed VELNORA objects disallow additional properties unless explicit-open output is requested.

- For generation of constraints outside the target dialect, the generated schema may admit more data but must not reject data satisfying the source VELNORA constraints. Callers can generate multiple schemas with shared referenced definitions while retaining each schema's constraints.

### FP-12: OpenAPI and Kubernetes schema interoperability

- A caller can extract the component schemas of an OpenAPI 3.0 document into named VELNORA definitions and generate an OpenAPI 3.0 schema document from VELNORA definitions. For primitive kinds, numeric bounds, string patterns and lengths, object properties and presence, homogeneous array element constraints, enumerations and schema alternatives, translation preserves the data constraints expressible by the OpenAPI 3.0 Schema Object rules. Extraction also preserves array length and object closedness constraints; component-based generation does not guarantee those two constraints. References among supplied component schemas retain their targets; unresolved targets are refused.

- OpenAPI generation preserves reusable schema relationships, required versus optional properties and supplied descriptive documentation. A caller can request references expanded instead of shared.

- With whole-document OpenAPI conversion explicitly enabled, callers can translate OpenAPI 3.0 and 3.1 documents to and from VELNORA while retaining ordinary document data and translating designated VELNORA schemas at Schema Object positions. OpenAPI 3.0 uses its Schema Object dialect and OpenAPI 3.1 uses JSON Schema draft 2020-12 for those positions. Combining a designated VELNORA schema and ordinary data at the same schema position is refused as an ambiguous schema/data mixture.

- A caller can extract Kubernetes Custom Resource Definitions from supplied resource documents or lists into a VELNORA schema for every declared resource version. Resources of other kinds are ignored. Each extracted schema constrains the resource group, version and kind, its supplied validation schema and required string name metadata. Namespace metadata, when present, is a string; it is required for namespaced resources and optional for cluster-scoped resources.

- Kubernetes schema generation can be restricted to a selected resource group. Without a selected group, resources from multiple groups are refused as an ambiguous group choice. Malformed Custom Resource Definitions and missing required schema information are refused as invalid resource definitions.

### FP-13: Protobuf schema and data interoperability

- A caller can convert Protobuf proto2 and proto3 definitions and their available transitive imports into VELNORA schemas. Messages become object schemas, repeated fields become lists, maps constrain their value types, enums retain named and numeric identities, and one-of groups constrain mutually exclusive field choices. Missing imported definitions and malformed source are refused as schema-import failures.

- Generated scalar constraints retain booleans, strings, bytes and the signed or unsigned ranges of 32-bit and 64-bit integer fields; floating fields retain the range of their declared precision. A caller can choose enum data represented by names or by numbers; imports default to numbers. Values outside the declared type or enum choices are refused by the generated schema.

- VELNORA constraint annotations on Protobuf fields refine the generated field schema, including required-field annotations, for annotation expressions whose Protobuf string representation requires no escape decoding. Invalid annotation expressions and constraints incompatible with the field type are refused rather than discarded.

- Given the corresponding message schema, callers can translate Protobuf JSON data and text-format messages to VELNORA values and back, preserving represented field values, repeated-element order, enum meaning and byte contents. Protobuf JSON interpretation handles the proto3 JSON mapping of integer strings and base64 bytes for message fields declared as present ordinary fields in the bound schema. JSON export is supported for directly selected message definitions. Unknown fields in Protobuf JSON and incompatible known-field values in either input format are refused as invalid message data.

### FP-14: Go data and type interoperability

- Values supplied from Go programs can be converted into VELNORA values, including booleans, strings, byte sequences, numbers, arrays, slices, maps, structs and pointers; Go types can also be converted into constraints. Non-byte fixed-size arrays constrain list length, while byte-array and byte-slice types produce byte constraints without a length bound. Byte values retain their contents and pointer types allow null. Integer type constraints retain their signed or unsigned range; the native signed integer type uses the signed 64-bit range, and the native unsigned integer and pointer-sized unsigned integer types use the unsigned 64-bit range. Floating types produce general numeric constraints. Unsupported Go values are refused as conversion failures.

- Concrete VELNORA data can be decoded into a compatible Go destination while retaining nested field values and collection order. Decoding refuses an incompatible destination type, an unresolved scalar or listed data value, or a number outside the destination range instead of reporting a successful conversion. The refusal guarantee does not extend to an unspecified tail of an open list decoded into a slice.

- Go source type and constant declarations can be imported into a VELNORA module as reusable definitions, with their available type dependencies. JSON, JSON v2, YAML and TOML field-encoding choices govern field names, omission, embedded fields and representable values. The default codec preference is JSON followed by YAML, selecting the first codec with tags on the struct or otherwise the first preference; an explicitly supplied preference overrides it.

- For JSON type conversion, exported fields follow their declared JSON names, ignored fields are omitted, embedded struct fields are promoted according to JSON field conflict rules, and omission follows the selected JSON codec. Under JSON v1, fields marked omit-empty are optional. Under JSON v2, omit-empty follows emptiness of the JSON encoding: null, empty strings, arrays and objects can be omitted, while numeric zero and false remain encoded. Omit-zero makes zero-valued fields optional under either JSON codec. Pointers admit null and a value of the pointed-to type. A type with a custom JSON encoding or decoding method produces an unconstrained generated definition; omitting that method restores constraints from the underlying declared type. A caller can omit selected declarations or serialization methods; omitted referenced types impose no additional type constraint.

- A caller can associate VELNORA constraints with a Go type through field annotations or explicitly supplied constraints and validate existing values against them. Conflicting constraints are refused when associated, and a value violating its associated constraints fails validation without being completed.

- A caller can complete a Go struct when its missing values are uniquely determined by its existing values and associated constraints. Nil pointers and zero-valued fields marked for JSON omission count as missing. Inconsistent or still-incomplete data makes completion fail without changing the struct; success fills the inferred values.

### FP-15: Module file embedding

- An embedding-enabled VELNORA source file can incorporate a module-local JSON, YAML, TOML, INI, text or binary file into a field, decoding the file with its selected interpretation and applying the field's VELNORA constraints. A missing file, invalid encoded content or incompatible field constraint makes evaluation fail.

- A file selection pattern can incorporate each matching file as a separately identifiable field. A pattern with no matches is an embedding failure by default; when empty matches are explicitly permitted it produces an empty object. Matched content remains subject to its decoding and field constraints.

- Embedding requires a module and explicit source-file authorization. An embedding request without either is refused. Absolute paths, parent-directory traversal, paths crossing a nested-module boundary, recursive directory wildcards and embedding VELNORA source as data are refused as invalid embedding requests. Confinement applies to normalized relative path names, without guaranteeing confinement of symbolic-link targets.

- A file whose name does not establish its encoding requires an explicit interpretation. A file containing multiple documents cannot be embedded as one decoded document; it can be embedded as text or bytes for separate data decoding.

### FP-16: VELNORA source formatting

- A caller can format valid VELNORA source files or source supplied directly, obtaining consistently formatted VELNORA with the same value and constraints. Comments remain associated with the source content. Formatting already formatted source again produces no change.

- Formatting can rewrite selected files in place or provide formatted source without a file rewrite. A check-only request does not modify files and succeeds exactly when every selected input already has the formatter's output form; otherwise it fails and identifies the inputs requiring changes.

- A difference-only request shows the changes needed for the selected source without applying them. Syntactically malformed source is refused with a source diagnostic rather than replaced by formatted output.

### FP-17: Configuration consolidation and trimming

- A caller can obtain a consolidated VELNORA document for a configuration or selected expression while retaining its definitions, constraints and relationships needed for the same evaluated value. A conflicting configuration is refused instead of delivered as a valid consolidated document.

- Consolidation can expand references to user-supplied imported schemas so that the result retains their constraints without requiring those user imports. Standard builtin imports needed to express the result may remain.

- For struct fields whose explicit value is implied by a non-disjunctive field or pattern constraint, trimming removes the redundant declaration while preserving the evaluated data. A declaration contributing data not implied by those constraints remains. Trimming does not promise removal based on alternatives containing structs.

- Trimming can update selected source files or deliver rewritten source for directly supplied input. A simulation request leaves the source files unchanged. Loading, source and write failures remain failures of the requested transformation.

### FP-18: Source and language-version migration

- A caller can rewrite legacy list concatenation and list repetition expressions identifiable from their syntax into current VELNORA forms while preserving their list contents. Concatenation is covered when at least one operand is a list literal or an explicit list-concatenation call; repetition is covered when an operand is a list literal. Rewriting adds the declarations needed by the converted source and preserves references to existing declarations.

- Migration to VELNORA language version 0.18.0 converts legacy prefix aliases into accepted alias or enclosing-struct references, and preserves extension of embedded definitions by making the intended opening explicit. A rewrite that requires a human semantic choice identifies the affected source for review rather than claiming that choice preserves behavior.

- Module migration can update its source for a newer supported language version and record that version. The default operation refuses a downgrade or unsupported target and writes neither converted files nor a new version when a parseable file cannot be converted to accepted target source. Explicit partial conversion can write convertible files while retaining an overall failure; explicitly forced module upgrade can also advance the version despite reported unconverted files.

- Module migration excludes nested modules. A source-file symbolic link whose target lies outside the module or within a nested module is a conversion failure and is not written through. Files already malformed at the old language version are reported and skipped. With explicit package selection, loading failures remain migration failures; without package selection, unresolved imports do not prevent conversion of otherwise convertible module source.

- The caller can migrate source without changing the module's declared language version. A requested experimental migration that is unavailable at that version, unknown, or already permanently enabled is refused as an invalid migration request.
  Prefix-alias and explicit-opening migrations are available experimentally from language version 0.15.0 until they become permanent in 0.18.0.

### FP-19: User-defined workflows

- A caller can execute a named workflow declared in the selected package's tool source. Workflow tasks perform their requested external effects and make their results available to later configuration expressions. An unknown workflow, a workflow with no tasks or an unrecognized task type is refused as an invalid workflow.

- A task that consumes another task's result observes that completed result, and caller-declared predecessor constraints order visible task effects. Cyclic task dependencies and task inputs that cannot become concrete are workflow failures; a failed task is identified and dependent tasks do not receive a successful result.

- Process tasks run a caller-selected executable with arguments, working directory, environment and optional input, and expose its output and completion result. A command that cannot start is a process failure. An unsuccessful command fails the task by default; a caller can explicitly request its completion status as data.

- File tasks read, create and append contents, match filenames, create directories and symbolic links, create temporary directories, and remove a selected directory tree. Their results and filesystem effects reflect the requested paths and data. Missing required files, inaccessible paths and incompatible existing objects fail the corresponding task.

- HTTP request tasks use a caller-supplied method, URL, headers and optional body and expose the response status, headers and body. Redirects are followed by default and can be disabled. A supplied positive timeout bounds the entire request; a malformed or non-positive timeout and a network failure are task failures. Server certificates are verified by default; a caller can supply trust certificates.

- Terminal tasks print supplied text or read caller input for use in dependent tasks. Environment tasks read the requested process environment values. File and environment content obtained by these tasks participates in later VELNORA constraints, and incompatible results cause workflow failure.

### FP-20: VELNORA language server

- An editor can open standalone VELNORA documents or a VELNORA module workspace, send unsaved edits and receive source-located syntax diagnostics for the current document contents. Fixing the offending source clears the corresponding diagnostics.

- For a resolvable field or imported declaration, an editor can obtain its definition locations, its references within the containing module with or without declarations, and hover information reflecting its VELNORA constraints and documentation. Nested modules are excluded from the containing module's reference search. An unresolved selection supplies no false declaration target.

- An editor can rename a resolved field and obtain edits to its declarations and references across the module, including imported aliases, while references to unrelated same-spelled fields remain unchanged. Explicit import aliases can also be renamed, updating their declaration and uses in the importing file while leaving the imported package and its fields unchanged. A position that does not identify a renameable declaration is refused as an invalid rename target.

- An editor can request document symbols with their source ranges, format a source document and expand a selected nested-field shorthand into an explicit surrounding struct without changing its value. Syntax errors outside identifiable declarations do not prevent the remaining identifiable symbols from being returned.

- The language service can serve an editor session directly or multiple editor sessions through a caller-selected local shared service. Edits held by one session do not replace a different session's unsaved document contents. A connection failure to a selected shared service is reported as a service-connection failure.
