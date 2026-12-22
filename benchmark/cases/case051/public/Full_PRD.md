# Embedded Analytical Database Product Requirements

An in-process analytical database for applications and command-line users, combining relational SQL, typed and nested data, transactional local databases, and direct analysis of local data files.

### FP-01: Database sessions, configuration, and SQL execution

- An application can open an independent in-memory database and establish multiple connections to it without running a database server. Independently opened in-memory databases do not expose one another's objects.

- A connection accepts SQL statements and returns query rows with their column names, column order, logical types, and nullness. An empty result retains its column description and is distinguishable from execution failure.

- The command-line application executes SQL supplied interactively, as command-line input, through standard input, or from a local script, retaining session state across statements in the same session.

- Command-line script execution supports both stopping after a failed statement and continuing with subsequent statements. A failed batch remains distinguishable from a wholly successful batch even when continuation is selected.

- Malformed SQL is refused as a syntax error; an unresolved relation or column is refused as an invalid reference; an operation without a compatible operand type is refused as a type error. Each failure identifies the offending input or reference sufficiently to distinguish it from a successful empty result.

- Closing a connection leaves other connections to the same open database usable. Closing an independent in-memory database discards its contents.

- For the configuration choices specified in these requirements, callers can inspect current values, accepted input types, and the scope supplying the current value. For writable settings, explicitly scoped changes and resets accept supported scopes and refuse unsupported ones. For a setting supporting both scopes, a connection-local override takes precedence over the global value and does not change another connection's override; resetting it restores the global value. Resetting a global or solely local setting restores its product default. Unknown settings, invalid values, and unsupported scopes fail as invalid configuration.

- External access is initially enabled with no predeclared path or directory allowances. It can be disabled to refuse new caller-requested local-file reads and writes, database attachments, extension installation, and first-time loading of external extension files, while existing permitted in-database computations remain usable. Databases attached before disabling external access remain readable and writable. Predeclared file and directory permissions remain effective for local data access, including descendants for directory permissions. While external access is disabled, new caller-requested data access to normalized paths outside the effective permissions is refused as a permission violation. Once external access is disabled, attempts to change or reset the allowances or re-enable access within that database instance fail as invalid configuration.

- Configuration starts unlocked. Locking it refuses subsequent setting changes except for schema selection, search-path selection, and settings explicitly allowed before locking. The lock and its allowance list cannot be changed or reset while locked; unknown allowed-setting names and an allowance for changing the lock or its allowance list are refused as invalid configuration.

- A connection can store, replace, inspect, and remove named SQL variables containing typed scalar or nested values, including null, obtained from a scalar expression or a single-value query. Other connections do not see these variables. Looking up an unset stored variable returns null; using an unset variable as a required statement value fails as a missing value. An assignment requiring more than one query row is refused as invalid cardinality under the default cardinality-checking behavior and preserves the prior variable value.

- Caller-selected default ordering and null placement apply when an ordering operation omits that choice. Initially the direction is ascending and nulls sort last in either direction. The supported direction choices are ascending and descending; null placement can be always first, always last, first for ascending and last for descending, or the reverse. Explicit choices for an operation take precedence.

- Ordering defaults, view-dependency protection, integer-division selection, zero-divisor treatment, floating-point exceptional behavior, and query execution-time allowances support both database-wide and connection-local settings. An omitted scope selects database-wide for ordering and view-dependency protection, and connection-local for the other listed choices. External-access permission and its allowances, configuration locking and its exceptions, and unsigned-extension permission are database-wide only; schema and search-path selection are connection-local only.

### FP-02: Scalar values and computation

- Scalar values include booleans; signed and unsigned integers of 8, 16, 32, 64, and 128 bits; variable-length integers; single- and double-precision floating numbers; fixed-precision decimals; Unicode text; binary values; bit strings; dates; times with and without a time-zone offset; timestamps with and without time-zone interpretation; intervals; and UUIDs. Null values retain a logical type and remain distinguishable from non-null values of that type.

- Fixed-width integers accept their full signed or unsigned mathematical range. Addition, subtraction, multiplication, and negation produce the mathematical result when representable in the selected fixed width and refuse overflow as out of range, except that negating a constant signed minimum of 8, 16, 32, or 64 bits may instead produce its mathematical negation in a wider signed type. Explicit integer division truncates toward zero, and its remainder has the dividend's sign or is zero; an unrepresentable quotient is refused as out of range. Ordinary division of integers returns a double-precision quotient unless integer division has been selected as the session default. Integer division and remainder by zero fail as invalid arithmetic by default and return null when zero-divisor null treatment is explicitly selected. Variable-length integers preserve integral values beyond the fixed-width ranges through decimal-text conversion, comparison, addition, subtraction, and multiplication.

- A decimal's precision is its maximum total number of decimal digits and its scale is its fractional digit count. Precision ranges from 1 through 38, and scale ranges from zero through precision. Omitting both selects precision 18 and scale 3; supplying precision alone selects scale zero. Invalid declarations are refused as invalid types.

- Decimal addition, subtraction, and multiplication preserve exact decimal values when the result fits the resulting decimal type. Reducing fractional precision during decimal conversion rounds to the nearest retained value, with halfway cases rounded away from zero; an unrepresentable integral part is refused as out of range. Decimal division returns a double-precision floating-point result.

- Single- and double-precision values have the finite ranges and precisions of IEEE 754-2019 binary32 and binary64, respectively. Positive infinity, negative infinity, and not-a-number remain distinguishable; the database compares not-a-number equal to itself and greater than every other floating-point value.

- By default, floating-point division of a nonzero value by zero produces signed infinity, zero divided by zero produces not-a-number, and floating-point remainder with a zero divisor produces not-a-number. Disabling IEEE floating-point behavior makes these zero-divisor operations fail as invalid arithmetic unless the caller explicitly selects null results for division by zero, in which case they return null.

- Explicit conversion between numeric types, text, booleans, and temporal values produces a value of the requested type when the source has a valid representation within its range. Converting a finite floating-point value to a fixed-width integer rounds to the nearest integer with ties to even; decimal-to-integer conversion rounds ties away from zero, as does decimal-number text conversion to a signed integer or nonnegative decimal-number text conversion to an unsigned integer. The rounded result must fit the destination range. Numeric zero converts to false and other finite numeric values to true; booleans convert to numeric zero or one. Malformed representations and out-of-range conversions fail as conversion errors, except that numeric text exceeding a floating destination’s finite range may convert to signed infinity with IEEE floating-point behavior enabled. Explicitly requested non-throwing conversion returns null for an unconvertible value while retaining convertible values in the same result.

- Ordinary comparisons involving null yield unknown. Boolean conjunction, disjunction, and negation use three-valued logic; a filter retains only true conditions. Null testing, null-safe equality, conditional selection, first-non-null selection, and replacement of equal values with null let callers distinguish and handle missing values explicitly.

- Text operations provide concatenation, character length, byte length, substring extraction, trimming, case conversion, replacement, splitting, and pattern matching. Character positions count Unicode code points rather than UTF-8 bytes; byte length counts encoded bytes. Binary values preserve zero bytes and other non-text bytes through storage and binary-to-text encoding round trips.

- Regular-expression operations provide whole-text matching, substring matching, capture extraction, replacement, and splitting for literal characters, character classes, grouping, alternation, and repetition. An invalid expression is refused as a malformed pattern. A capture extraction with no match returns an empty text value.

- Numeric transformations provide absolute value, sign, floor, ceiling, truncation, rounding to a requested decimal place, powers, square and cube roots, natural and base-ten logarithms, sine, cosine, tangent, and their inverses. Ordinary decimal-place rounding chooses the nearest value and rounds ties away from zero; the separately requested even-rounding operation rounds ties to an even retained digit. For double-precision powers, roots, logarithms, and trigonometric operations with finite arguments in their mathematical domains and finite mathematical results, the absolute numerical error is at most the larger of 0.000000000001 and 0.000000000001 times the magnitude of the mathematical result. Negative square-root and negative logarithm arguments produce not-a-number with IEEE behavior enabled and fail as invalid arithmetic when it is disabled.

- Text digests compute MD5 according to RFC 1321, and SHA-1 and SHA-256 according to FIPS PUB 180-4 (2015), over the UTF-8 encoding of the caller's supplied text in its original byte order.

- Date, time, timestamp, and interval operations support construction, conversion, comparison, component extraction, truncation to a requested calendar unit, interval addition and subtraction, and differences in requested units. Calendar units include year, quarter, month, week, day, hour, minute, second, millisecond, and microsecond. Adding calendar months to a date clamps a day that does not exist in the destination month to that month's last day; calendar months remain distinguishable from fixed day counts. Millisecond and microsecond component extraction counts elapsed whole units within the current minute.

- Unzoned timestamps preserve second, millisecond, microsecond, or nanosecond precision according to the selected type; zoned timestamps represent instants at microsecond precision. When converting timestamp text to microsecond precision, fractional-second digits beyond that precision are discarded. For a supplied instant and named time zone, Gregorian civil-time conversion uses the offsets in the IANA Time Zone Database release 2026e. Local civil times with a unique mapping in the selected zone convert to that instant; changing the session time zone changes the civil rendering of a zoned timestamp without changing the instant.

- Text comparison is case-sensitive by default and supports case-insensitive comparison of ASCII letters, accent-insensitive comparison of Latin letters with combining diacritics, and their combination. Canonical-normalization comparison equates two supplied texts whose NFC forms are equal under The Unicode Standard, Version 15.1.0. An unknown collation is refused as an invalid collation, and applying a text collation to a non-text column is refused as an invalid type declaration.

- For two decimal operands, addition and subtraction retain the larger scale and provide the larger declared integral-digit capacity plus one carry digit, with total precision capped at 38. Multiplication retains the sum of the scales and refuses a sum greater than 38 as out of range. Its result precision is the sum of the operand precisions capped at 38, except that operands each having precision at most 18 use a cap of 18 when their summed scale is less than 18. Results outside the resulting decimal range are refused as out of range.

- Substring extraction counts the first character as position one and negative positions backward from the end. With a nonnegative supplied length, it returns at most that many characters starting there; without a length it returns the remaining suffix. A start beyond the text returns empty text, and a null text, start, or supplied length returns null.

- Regular-expression matching is case-sensitive by default and can explicitly ignore case. Capture extraction selects the first matching substring and returns its entire match unless a capture group is selected. Replacement changes the first match by default and all nonoverlapping matches when global replacement is selected; text without a match remains unchanged.

- Text wildcard matching compares the entire text against literal characters, a wildcard for any character sequence including empty, and a wildcard for one character. It is case-sensitive by default, with an explicit case-insensitive choice for ASCII letters. A caller-selected escape character makes the following wildcard literal; an escape without a following character is refused as a malformed pattern. Null text or pattern yields unknown.

### FP-03: Nested, heterogeneous, and spatial values

- Values can be variable-length lists, fixed-length arrays, named-field structs, maps, tagged unions, and heterogeneous variants, including combinations nested within one another. An empty collection, a null collection, and a collection containing null elements remain distinguishable.

- List and array construction preserves element order and a compatible common element type. Element access is one-based, negative positions count backward from the end, and zero or out-of-range positions return null. Fixed-length array conversion refuses a source whose element count differs from the declared length.

- List operations provide slicing, concatenation, membership, sorting, reversal, distinct elements, flattening of one list level, and caller-supplied element transformation, filtering, and reduction. Transformations retain source element order, filtering retains elements for which the supplied condition is true, sorting applies the selected direction and null placement, and reduction combines elements in list order with the supplied expression. Slicing includes both supplied endpoints, using one-based element positions.

- Structs preserve named fields and their individual types, support field extraction and replacement, and allow null fields independently of a null struct. Referring to a field absent from the declared struct is refused as an invalid field reference.

- Maps preserve typed keys and values and support retrieving keys, values, entries, and values selected by a key. Missing-key scalar lookup returns null. Null keys, duplicate keys, and unequal key and value counts are refused as invalid maps.

- A tagged union retains both its active member and that member's typed value. Callers can inspect the active tag and extract a declared member; extracting an inactive member returns null, while naming an undeclared member is refused as an invalid member reference.

- A heterogeneous variant retains scalar, list, or object content without requiring one content type for every row. Nested fields and list elements can be extracted and converted to an explicitly requested type; absent content yields null, and strict conversion of incompatible content fails as a conversion error. Text conversion accepts at most 127 nested list or object containers on any root-to-leaf path and refuses deeper content as too deeply nested.

- Geometry values represent points, linestrings, polygons, multipoints, multilinestrings, multipolygons, and geometry collections, with empty values and optional elevation, measure, or both. Conversion through Well-Known Text and Well-Known Binary preserves geometry kind, coordinates, dimensionality, and component order. Malformed geometry, truncated binary input, and trailing binary material beyond one root geometry are refused as malformed geometry. Binary geometry input accepts at most 16 geometry objects along a root-to-leaf nesting path and refuses deeper collections as too deeply nested.

- A geometry's coordinate reference system can be assigned and inspected without changing its coordinate values. Conversion between geometry types bearing different nonempty coordinate reference systems is refused as incompatible; an unspecified system can adopt the destination's declared system.

- Point-coordinate extraction returns the requested horizontal, vertical, elevation, or measure value, returning null for an absent ordinate, an empty point, or a non-point geometry. Geometry bounding-box overlap compares the two horizontal dimensions, including touching boundaries, without considering elevation or measure.

- List distinct-value selection excludes null elements and retains one occurrence of each non-null value. Membership returns true for a matching non-null element and false when no such element exists; a null sought value or null list yields null.

- Reduction without an initial value starts with the first element and combines each subsequent element in order; an empty list without an initial value is refused as an invalid reduction. With an initial value, reduction combines it with every list element in order. A null input list yields null in either form.

### FP-04: Schemas, tables, types, and sequences

- Callers can create, select, and drop schemas and create named tables with declared column names and types in a selected schema. Schema-qualified references distinguish objects with the same local name in different schemas. Creating an existing object or referring to a missing object fails as an object conflict or missing-object error. Conditional creation leaves an existing object unchanged, and conditional deletion succeeds when the object is absent.

- A session's selected schema and ordered search path determine resolution of an unqualified object name, using the first matching visible schema. Explicit qualification selects the named schema even when an earlier search-path schema contains the same local name. Unknown schema selections fail as invalid schema references.

- Temporary tables belong to their creating connection, can hide persistent tables of the same unqualified name in that connection, and are removed when that connection closes. Other connections do not gain access to another connection's temporary table.

- User-defined types can name an existing type or declare an enumeration of distinct non-null text labels, including an enumeration with no labels. Enumeration labels are case-sensitive, and enumeration values preserve the declared label order for comparison and ordering; an undeclared label is refused as an invalid enumeration value. Null or repeated labels are refused as invalid declarations.

- Sequences supply consecutive allocations according to the caller's start, nonzero increment, minimum, maximum, and cycling choice. Without overrides, an ascending sequence starts at 1, increments by 1, and ranges from 1 through the largest signed 64-bit integer; a descending sequence starts at minus 1 and ranges from the smallest signed 64-bit integer through minus 1. With an overridden bound and no start, allocation starts at the minimum for ascending sequences or maximum for descending sequences. For a noncycling sequence, an allocation is supported when its counter is within the bounds and the counter plus increment is representable as a signed 64-bit integer; exhaustion fails as a sequence-limit error. Cycling sequences resume at the opposite bound when advancing would cross a bound or overflow signed 64-bit arithmetic.

- Reading a sequence's current value returns its latest successful allocation without advancing it. Before any successful allocation or counter assignment marked as already allocated has established a value, reading the current value fails as an uninitialized sequence. An increment of zero, inverted bounds, or a start outside the bounds is refused as an invalid sequence definition.

- A sequence counter can be assigned a value within its bounds. By default the assigned value becomes its current allocated value and the next allocation advances by the increment; for noncycling sequences this allocated assignment requires the assigned value plus increment to be representable as a signed 64-bit integer. If the caller marks the assigned value as not yet allocated, it becomes the pending counter and leaves the current allocated value unchanged; allocating it is subject to the same bounds and representable-advance conditions as other allocations. An assignment outside the bounds is refused as a sequence-limit error.

- Dropping a nonempty schema without cascading removal is refused because it contains objects. Explicit cascading removal removes that schema and its contained objects, making them unavailable for subsequent references.

- Unquoted and quoted object identifiers are both case-insensitive for ASCII letters. Quoting permits identifiers containing spaces or punctuation. This identifier rule does not change the case sensitivity of text values or enumeration labels.

### FP-05: Relational query composition

- Queries read declared tables, explicit rows, and derived relations; evaluate selected expressions for each retained row; filter rows; rename outputs; and remove duplicates when requested. Selecting all columns preserves source column order. Column exclusion, replacement, renaming, and name-pattern selection apply to the selected set of source columns. Unresolved ordinary column references and unresolved exclusion or replacement requests are refused as invalid references.

- Ordering applies the caller's ordered sort expressions and directions and selected null placement. Row limits and offsets select the requested consecutive portion of the ordered relation; negative limits or offsets are refused as invalid bounds.

- Inner joins return matching combinations; left, right, and full outer joins also retain the corresponding unmatched rows with nulls for the absent side; cross joins return every combination. Conditions can use equality, inequalities, or compound predicates. A join explicitly selecting shared-name matching exposes those join columns once, and an ambiguous unqualified column is refused as an ambiguous reference.

- Semi joins retain each left row having a matching right row without multiplying it by the number of matches; anti joins retain left rows without a match. Temporal as-of joins match an equality-key group and the nearest qualifying right-side ordering value in the requested inequality direction; an outer as-of join retains a left row with no qualifying match using null right-side values. Positional joins align rows by their input position and retain excess rows with nulls for the absent side.

- Union, intersection, and difference combine compatible relations, with distinct forms removing duplicates. Multiplicity-preserving union adds the occurrence counts, intersection takes their minimum, and difference subtracts the right count from the left with a minimum of zero. Nulls compare as equal for duplicate elimination and occurrence counting. Name-aligned union matches columns by name and supplies nulls for columns missing from an input. Incompatible column counts or types in positional combinations fail as incompatible relations.

- Scalar subqueries return their sole value, return null for no rows, and fail as an invalid cardinality when they return multiple rows under the default cardinality-checking behavior. Existence and membership subqueries report existence and membership with null-aware comparison. Correlated and lateral subqueries use values from the corresponding enclosing row, including through multiple enclosing query levels.

- Named common table expressions can be reused within a statement with their declared column aliases and lexical scope. A terminating recursive expression starts with its nonrecursive relation and continues applying its recursive relation until it contributes no further rows; the multiplicity-preserving form keeps contributed duplicates and the distinct form suppresses rows already contributed. Missing references and incompatible recursive column types are refused as invalid recursive relations.

- Keyed recursion retains one result row per caller-selected key, replacing a key's prior row with a later contributed row. For contributions containing at most one row per key in each recursive step, the final row for that key is its latest contribution. The recursive expression can refer both to the preceding contribution and to the accumulated keyed relation. In the distinct form, reproducing an existing key with unchanged values does not extend the recursion.

- Integer range generation produces an ordered relation from a start, end, and nonzero step, with either an exclusive or inclusive endpoint as selected. Supplying only the endpoint selects start zero; omitting the step selects one. A step directed away from the endpoint gives an empty relation. Zero steps are refused as invalid ranges. Date and timestamp series likewise advance by the supplied interval toward the endpoint.

- A fixed-size sample returns the requested number of input row occurrences without replacement, capped by the number available. For populations of at least ten distinct rows and requested sizes from two through half the population, no individual subset has selection probability greater than one half across independent requests. Row-independent percentage sampling includes each row with the requested probability. Percentages outside zero through 100 and negative sample sizes are refused as invalid sample bounds.

- A table-producing input can expose an additional position for each of its rows, counting from one in its produced order before outer filtering. For a table-producing input evaluated separately for each enclosing row, position counting restarts for that enclosing row.

### FP-06: Grouped and statistical analysis

- Grouped queries produce one result for each distinct combination of grouping values, treating null grouping values as equal. Without grouping expressions, an aggregate query produces one result even for empty input. Filtering by an aggregate condition retains only groups satisfying that condition; selecting a nongrouped source expression outside an aggregate is refused as an invalid grouped query.

- Row count counts every input row, while value count counts non-null values. Sum, minimum, maximum, mean, and product operate on non-null values. On empty input, both counts return zero and the other listed aggregates return null.

- Distinct aggregation considers each distinct argument value once; an aggregate-specific filter restricts the rows contributing to that aggregate independently of other aggregates in the same query. An explicit ordering inside an order-sensitive aggregate determines the order of its contributing values.

- List collection preserves contributing values, including nulls; text concatenation combines non-null texts using the supplied separator; first and last select the respective ordered value, including null; first-non-null selects the first non-null ordered value. Empty input gives null for these aggregates.

- Statistical aggregation provides population and sample variance and standard deviation, covariance, correlation, median, continuous quantiles, and discrete quantiles. Population statistics use the contributing population count, while sample variance and covariance use one fewer; population variance, standard deviation, and covariance return null for no contributing rows and zero for a singleton, while sample variance, standard deviation, and covariance return null for fewer than two contributing rows. Correlation returns null without contributing pairs and not-a-number when either input has zero variance. Paired statistics exclude a row when either paired input is null. For populations of at most 100 contributing rows whose non-null inputs are integers between −100 and 100, finite variance, standard-deviation, covariance, and correlation results have absolute numerical error at most the larger of 0.0000000001 and 0.0000000001 times the magnitude of the mathematical result.

- For floating-point inputs and a quantile fraction between zero and one, continuous quantiles use linear interpolation at the fraction's position between the first and last ordered non-null values, measuring the first row's position as zero and the last row's position as one; discrete quantiles choose the first ordered value whose cumulative proportion reaches the fraction, using the minimum at zero. Negative fractions down to minus one select the corresponding fraction in descending order. Null fractions or fractions outside minus one through one fail as invalid quantiles. Without non-null input values, either quantile returns null.

- Explicit grouping sets, rollups, and cubes produce the requested subtotal combinations. Omitted grouping dimensions are null in a subtotal row, and grouping indicators distinguish such omissions from null values present in the source. Automatic grouping uses all selected nonaggregate expressions as grouping expressions.

- Keyed recursion can additionally combine contributed non-key values using caller-selected aggregates for each key, including contributions from earlier recursive steps. The result exposes the aggregate's result type and value. In the distinct form, a contribution whose final aggregate values equal the current values for that key does not extend the recursion.

- Median returns the middle ordered non-null value for an odd population. For an even numeric population it returns the mean of the two middle values; for text it returns the lower middle value. A population without non-null values returns null.

### FP-07: Analytic windows

- Window expressions preserve the input rows and compute a value for each row using its partition, ordering, and selected frame. Aggregate windows apply the aggregate's value rules to that frame. Without window ordering the default frame is the whole partition; with ordering it extends from the start of the partition through all peers of the current row.

- Row numbering counts from one within a partition. Rank gives peers the same position and leaves gaps after ties; dense rank gives peers the same position without those gaps. Cumulative distribution includes every peer of the current row, and percent rank is zero for a singleton partition and otherwise scales the rank's distance from one across the partition's size minus one. Cumulative distribution and percent rank have absolute numerical error at most 0.000000000001.

- Leading and lagging values select a row at the supplied offset in partition order, using an offset of one when omitted and null when the selected row is absent unless an explicit default is supplied. First, last, and ordinal value selection use the selected frame; the caller can request ignoring null values for these navigation operations.

- Frames can be bounded by row offsets, ordering-value distances, or peer-group offsets, with preceding, current, following, and unbounded boundaries. Frame exclusion can remove the current row, its peer group, or its other peers. A frame cannot start at unbounded following or end at unbounded preceding; a following start cannot have a preceding or current-row end, and a current-row start cannot have a preceding end. An ordering-value distance requires exactly one ordering expression with a type compatible with that distance. Violations are refused as invalid window specifications.

- Partition tiling assigns rows to a positive requested number of ordered buckets, with sizes differing by at most one and larger buckets preceding smaller ones; excess buckets are empty. A nonpositive bucket count is refused as an invalid window argument.

- Named window specifications can be reused within a query, and filtering by window results retains rows meeting the supplied condition. An unknown named window, a window nested inside another window, or a window used in a row filter preceding window results is refused as an invalid window query.

- For double-precision values ordered by one distinct, finite numeric position per row, missing-value filling preserves existing values and linearly interpolates a null between its nearest non-null neighbors using their positions. Outside the known positions it extends the line through the nearest two non-null values; with one non-null value it uses that value throughout, and with none it retains nulls. For supplied positions and known values between minus 100 and 100, with distinct positions at least one apart, a filled value's absolute numerical error is at most 0.0000000001. More than one position expression or a value or position type without subtraction support is refused as an invalid window argument.

### FP-08: Relational reshaping

- Pivoting groups source rows by the retained grouping columns and produces an aggregate column for each selected pivot value or combination of values. Pivot values can be supplied explicitly or discovered from the source. A group without contributing rows for a selected value receives that aggregate's empty-input result.

- Pivoting can compute multiple aggregates and use multiple pivot dimensions. Duplicate explicitly selected pivot values, a pivot expression without an aggregate, or a pivot aggregate containing a subquery or window expression is refused as an invalid pivot.

- Unpivoting converts selected columns or aligned groups of columns into rows containing their source-column identity and values, retaining unselected identifying columns. A reshaped row with null in any of its value columns is excluded by default and retained when null inclusion is requested. Unequal column-group lengths and value columns without a compatible common type are refused as invalid unpivots.

- List expansion produces one row per element and repeats accompanying scalar values. A null or empty list produces no rows when expanded alone. Multiple lists expanded side by side produce as many rows as the longest list and pad shorter lists with nulls. Struct expansion exposes its fields as separate columns; recursive expansion supports outer nested lists followed by nested struct fields, up to the caller's selected depth. Struct expansion emits fields in their declared order.

### FP-09: Ordered row-pattern recognition

- For a supplied relation, partition expressions, total row ordering, pattern-variable predicates, pattern, measures, output choice, and resumption choice, row-pattern recognition follows the corresponding deterministic row-pattern rules of ISO/IEC 9075-2:2016, SQL/Foundation. Supported pattern constructs are concatenation, alternation, grouping, optionality, bounded and unbounded repetition, greedy and reluctant repetition, partition-start and partition-end anchors, exclusions, and permutations. A variable without a predicate matches any row.

- Callers can request one row per match or rows for the individual matched rows, choose inclusion or omission of empty matches, and request unmatched input rows. The default is one row per match and resumption after the last matched row; when individual matched rows are requested, empty matches are shown by default. Unmatched rows have null match measures. Exclusions cannot be combined with a request to include unmatched rows and are refused as an incompatible output choice.

- Measures can expose match number, each matched row's classifier, first and last values for a variable, previous and next physical-row values, and aggregates over a match or a variable's rows. Running measures use the match prefix through the current row, and final measures use the complete match. A subset names the union of its declared pattern variables for measure selection.

- Resumption choices include advancing past the match, advancing one row from its start, and resuming at the first or last occurrence of a named pattern variable. Resuming at a variable without a matched occurrence, or resuming without advancing beyond the prior start, fails as an invalid resumption.

- A repetition's minimum cannot exceed its maximum. Duplicate variable definitions, duplicate output-measure names, unknown subset variables, subqueries in variable predicates, and final-value evaluation in variable predicates are refused as invalid pattern specifications. A predicate referring to a variable with no row yet yields no value for that reference and cannot satisfy an ordinary comparison using it.

### FP-10: Reusable SQL relations and expressions

- A view stores a named query that can be read as a relation, applying its query to the data visible to the reading transaction. Callers can assign output names, replace the definition, and drop the view. A view is not a writable base table, and attempts to modify it as a table are refused as an invalid target.

- Scalar and table macros accept supplied arguments and return the result of their declared expression or relation. Positional arguments, named arguments, and declared default arguments are supported; a caller-supplied argument overrides its default. Missing required arguments, unknown named arguments, duplicate assignments, and incompatible argument counts fail as invalid macro calls.

- Views and macros can use other visible views and macros. A view's unqualified source names prefer its containing database and schema over its reader's selected default schema. View-dependency protection is disabled by default. With it disabled, a view selecting all source columns reflects changes to the source's column names, count, and types, while a view explicitly requiring a missing column fails as an invalid reference. With view-dependency protection enabled, a source change or noncascading drop that would invalidate a dependent view is refused as a dependency conflict, and a cascading drop also removes that view.

- Temporary views and macros are confined to their creating connection and disappear with it. Replacing or dropping a reusable object's definition changes subsequent references to that object; a dropped object is refused as a missing reference.

- Ordinary view creation requires its source references to resolve. Explicitly deferred view creation permits an absent source, but reading that view fails as a missing reference until its source becomes available and satisfies the stored query.

### FP-11: Data modification and immediate integrity

- Insertion accepts explicit rows or query results, maps values positionally or by the caller's chosen column names, and converts values to the destination column types. Omitted columns receive their declared default or null when no default exists. Unknown destination columns, mismatched row widths, and unconvertible values fail as invalid writes without changing the destination rows.

- A table can be created from a query with inferred column names and types, either containing its query rows or containing no rows when schema-only creation is selected. Replacing a table with a query result replaces its prior contents and definition.

- Updates change only rows satisfying the supplied condition and use each qualifying row's pre-update values to evaluate assignments. Deletion removes only qualifying rows, and truncation removes all rows. Updates and deletes may use additional source relations, with source-derived update values defined for a target row having one matching source row; for modifications without row triggers, a returning projection exposes the values of inserted, updated, or deleted rows. The affected-row count counts rows acted upon.

- Table changes can rename tables and columns, add or remove columns, change a column's type through a supplied conversion, and set or remove defaults. Retained columns preserve their values. Adding a column supplies its declared default to existing rows, or null without one; conversion failure or removal of a column required by an index or constraint refuses the change without applying it.

- Generated columns derive their values from declared expressions over the row's other columns and reflect changes to those source values. They can be read with stored columns, but an attempt to supply a stored value directly for a generated column is refused as an invalid write.

- Non-null constraints refuse null values, and check constraints refuse rows for which their expression is false while permitting an unknown result. Check expressions referring to nonexistent columns, other tables, aggregates, or subqueries are refused as invalid constraints.

- Immediate uniqueness constraints and unique indexes refuse repeated non-null keys, including repeated composite keys, while permitting multiple null-containing keys. Primary keys additionally refuse any null key component. Immediate checking is the default. A failed immediate constraint operation leaves the statement's table changes unapplied.

- A foreign key references an immediate primary or unique key with matching column count and the same corresponding logical column types. Inserting or changing a fully non-null foreign key requires a matching referenced key; deleting or changing a referenced key while dependent rows remain is refused as a referential-integrity violation. A foreign key containing null does not require a referenced row. Missing referenced objects and ineligible referenced keys are refused as invalid foreign-key declarations.

- Conflict-handling insertion can ignore a conflict or update the conflicting row using existing and proposed values, with an optional condition restricting that update. An explicit conflict target must identify an immediate primary or unique key. Without an explicit target, conflict-ignore handles all immediate unique keys, while conflict-update requires exactly one such key. Omitting a target when any deferred key exists, having no eligible key, or supplying an ineligible target is refused as an invalid conflict specification. Conflicts not handled by the selected action still fail as integrity violations.

- Source-to-target merging uses the supplied match condition and ordered conditional actions to update or delete matched targets and insert unmatched source rows; it can also act on targets with no matching source. Each applicable row takes the first satisfied action in its category. More than one modifying matched action on the same target row fails as an invalid cardinality and leaves the statement's changes unapplied.

- Statement triggers on insertion, update, or deletion can perform additional inserts, updates, or deletes before or after the triggering modification. Each statement trigger acts once per triggering statement, including a statement affecting no rows. A before trigger observes the target before modification and an after trigger observes it after modification. A trigger-body failure leaves both its changes and the triggering statement's changes unapplied.

- After-statement triggers can read transition relations containing just the inserted, deleted, or pre-update and post-update rows affected by the statement. Empty modifications provide empty transition relations. Transition relations on before triggers, and conflict-update insertion combined with an inserted-row transition relation, are refused as unsupported trigger combinations.

- After-row insertion and deletion triggers can insert into or delete from other tables using the corresponding inserted or deleted row's values. Insert bodies produce their declared effects for every affected row occurrence, including identical duplicates. Before-row triggers, after-row update events, row-trigger update bodies, and row-trigger bodies without a corresponding row-value reference are refused as unsupported trigger definitions.

- Row triggers cannot be combined with a returning projection, generated columns on the triggering table, transition relations, or statement triggers on that table; those combinations are refused as unsupported. A trigger chain that writes back to an earlier triggering table, or a row-trigger body writing to a table that has its own row trigger, is refused as unsupported recursion or cascading.

- Callers can create and drop named indexes on table columns or scalar expressions over those columns. A unique index also enforces immediate uniqueness of its non-null key values; creating one over existing duplicate non-null keys fails as an integrity violation. Non-unique indexes permit repeated keys. Index creation or removal does not change the table's query rows, and subsequent inserts, updates, and deletes remain reflected in queries over indexed values. Referring to missing indexed columns or creating an already named index without conditional creation is refused as an invalid index definition or object conflict.

### FP-12: Transactions and concurrent connections

- Statements outside an explicit transaction commit their successful changes automatically. In an explicit transaction, a connection reads its own table and catalog changes; commit publishes those changes together, while rollback discards them. A nested transaction start and a commit or rollback with no active transaction are refused as invalid transaction operations.

- By default, an explicit transaction's first read or write against each database fixes the committed state visible from that database. Subsequent reads in the transaction retain that state together with its own changes and exclude other connections' later commits. Another connection's uncommitted changes are never visible.

- Callers can instead explicitly choose to fix the visible committed state of already attached databases when the transaction begins, including a database not read until after another connection commits a change to it.

- Concurrent updates to the same column values, competing deletions of the same rows, and incompatible changes to catalog definitions are refused as transaction conflicts rather than silently overwriting the competing change.

- An immediate integrity-constraint failure in an explicit transaction aborts that transaction; further ordinary statements are refused as operating on an aborted transaction until it is ended. Rollback discards its changes, and committing an already aborted transaction also discards them. Sequence allocations are not reclaimed by transaction rollback.

- A read-only transaction refuses changes to persistent tables, persistent catalog objects, and persistent sequence counters. It permits creating and changing connection-local temporary tables, views, indexes, triggers, and sequences, and committing their temporary changes.

- A key explicitly declared deferred refines immediate uniqueness checking: duplicate primary or unique keys may be read and repaired within an explicit transaction, but commit succeeds only if the final keys are unique. A deferred-key violation at commit refuses the commit and discards the transaction's changes. Without an explicit transaction, a violating statement fails and retains no changes; primary-key nulls remain immediately invalid.

- Deferred uniqueness is checked against competing committed keys as well as the transaction's final rows, so concurrent transactions cannot both commit the same unique key. If both deferred and immediate constraints cover a key, the immediate rule still refuses a duplicate statement.

### FP-13: Durable local databases

- A file-backed database retains committed tables, schemas, values, user-defined types, views, macros, sequences, indexes, constraints, and triggers across database close and reopen. Temporary objects do not become persistent. Opening an unreadable location or a non-database file fails with a diagnostic.

- After abrupt process termination, reopening a database recovers committed transactions and excludes unfinished table and catalog changes. The recovered database remains readable and accepts subsequent valid transactions.

- A checkpoint preserves the committed database state across reopen and does not publish another connection's unfinished transaction. A checkpoint requested from a transaction containing its own uncommitted changes is refused as an invalid transaction operation. A checkpoint may also refuse as an invalid transaction operation while another connection has an active write transaction.

- A file-backed database can be opened read-only for querying existing data; attempts to change persistent objects or values fail as read-only violations. A read-only open of a missing file or a purely in-memory database fails with a diagnostic.

- A database file can be owned for read-write access by one process, or shared for read-only access by multiple processes. An incompatible concurrent process open fails with a diagnostic without changing the stored database.

### FP-14: Multiple attached databases

- A connection can attach existing or newly created local databases and additional in-memory databases under distinct database names, then qualify table references by database and schema. A read-only attachment exposes existing data and refuses persistent modification. Duplicate attachment names and missing read-only database files fail as attachment conflicts or missing databases.

- Queries can join and combine relations across attached databases and copy selected query results into a table in another attached database. Selecting a default database changes resolution of subsequent unqualified names; an explicit database qualifier selects that database independently of the default. Unknown database names fail as invalid references.

- Detaching an attached database removes its name and objects from subsequent resolution while retaining its committed file contents. A detached file can be attached again and exposes those contents. Detaching the currently selected default database is refused until another default is selected.

- A transaction may read multiple attached databases but may persist changes to only one of them. Attempting a persistent write to a second attached database in the same transaction fails as a multi-database write conflict. Writes to connection-local temporary objects do not count toward that restriction.

- Database-to-database copying between distinct attached databases can copy definitions, table data, or both. Definition copying preserves schemas, table columns, defaults, generated expressions, constraints, user-defined types, indexes, sequences, views, and macros; data copying into corresponding existing tables preserves their row occurrences. Missing source or destination databases, a read-only destination, identical source and destination, and conflicting destination objects other than already existing schemas are refused as invalid copy targets. Existing destination schemas are reused. Database copying defaults to copying both definitions and data.

### FP-15: CSV and logical database transfer

- Local CSV data can be queried directly or imported into an existing table. Callers can supply the column names and types, delimiter, quote and escape treatment, header choice, null markers, skipped leading rows, and date or timestamp interpretation. Quoted delimiters, escaped quotes, embedded newlines, empty text, and null values retain the distinctions selected by those choices. CSV uses empty text as its default null marker for reading and writing; an explicit marker replaces it.

- For delimiter inference, the choices are comma, vertical bar, semicolon, and tab; quote inference recognizes single quotes, double quotes, or no quoting, with quote escaping by either quote character or backslash, or no escaping. When these choices yield a unique consistent field separation into at least two fields for every record, automatic interpretation uses that separation. A leading record of distinct nonempty text fields is recognized as a header when its fields cannot convert to the inferred non-text types of their respective columns, with at least one such non-text column present in the remaining records. An explicit delimiter, quoting treatment, header choice, or column declaration overrides inference. With caller-supplied dialect and header choices, whole-file type inspection and a single selected non-text candidate type, a column whose non-null fields all pass strict CSV inference conversion for that candidate uses it; otherwise it remains text. For integer candidates, this conversion rule covers canonical decimal fields with an optional minus sign and without redundant leading zeros. Selecting text-only reading preserves decoded fields without scalar conversion.

- With default type candidates and whole-file type inspection, a column containing only non-null case-insensitive words true and false is boolean; integral decimal fields in canonical notation, with an optional minus sign and no redundant leading zeros, use signed 64-bit integers when they fit, then signed 128-bit integers, then variable-length integers. A column of finite fractional numbers uses double precision. Null fields do not invalidate the type inferred from non-null fields. These rules apply with the dialect and header correctly declared or detected.

- Strict CSV reading refuses malformed quoting other than an unterminated quoted final record at end of input during sequential reading, a row inconsistent with the declared column count, and a value unconvertible to its declared type as invalid input, identifying its source file and offending row or column. An input path with no matching file fails as missing input.

- Explicit row-rejection reading can omit rows with conversion or column-count errors while returning valid rows; when reject recording is selected, callers can inspect the rejected source locations and error categories. These choices do not make invalid rows appear as successfully converted values. Optional null padding fills missing trailing columns with nulls when that treatment is selected.

- CSV reading accepts a local file list or matching path pattern as one relation. Position-aligned reading requires compatible columns; name-aligned reading aligns same-named columns, chooses compatible common types, and fills absent columns with nulls. Callers can retain each row's source-file identity.

- CSV export writes selected table or query rows with caller-selected headers, delimiter, quote and escape treatment, null markers, and temporal formatting so that reading with the matching declarations preserves representable values and nullness. Uncompressed, gzip-compressed, and Zstandard-compressed CSV input and output are supported. An unwritable destination fails as an output-access error.

- Logical database export produces reusable definitions and CSV table data for persistent schemas, tables, types, constraints, indexes, sequences, views, and macros. Import into a compatible empty database recreates their definitions and values, including empty tables; temporary tables are excluded. Missing export material, invalid definitions, and destination-name conflicts fail as invalid imports.

- A caller-supplied CSV delimiter may contain up to four UTF-8 bytes; an empty delimiter selects a single field per record. Quote and escape choices each contain at most one byte or are empty to disable that treatment. Longer choices are refused as invalid CSV options.

### FP-16: Parquet data exchange

- Local Parquet files can be queried directly or imported into tables, preserving compatible scalar values, decimal scale, temporal precision, lists, structs, maps, and nulls from the file's declared schema. Selecting columns and applying predicates return the corresponding values and rows without requiring a prior database-table import.

- A list or pattern of Parquet files forms one relation. Name-aligned reading unifies same-named compatible fields and fills missing fields with nulls, including compatible nested structs. Conflicting incompatible field types fail as schema incompatibilities. Callers can retain source-file identity and row position within each source file.

- Parquet export writes table or query rows with logical types and nested nullness that survive a read-back for representable types. Supported output compression choices are uncompressed, Snappy, gzip, Zstandard, Brotli, and raw LZ4; the default is Snappy. Unknown codecs fail as invalid export choices. An explicitly supplied compression level is accepted only for Zstandard, from minus 131072 through 22 inclusive; a level outside that range is refused as out of range, and a level supplied for another codec is refused as an incompatible option.

- Partitioned Parquet export groups rows by the selected partition columns. Reading the resulting Hive-partitioned dataset exposes the partition values as columns and returns all exported row occurrences, including rows with null partition values. Existing output data is preserved unless the caller selects an overwrite or append treatment; conflicting existing output fails as an output conflict.

- Parquet inspection exposes file schema, row and row-group counts, column types, compression choices, and stored column statistics, distinguishing a statistic absent from the file from a present statistic. Invalid or truncated files, inconsistent required metadata, and inaccessible inputs are refused as malformed or inaccessible Parquet data.

- Logical database export can use Parquet for table data while retaining the persistent object definitions needed for import. Import recreates those tables and values from the exported material; a mismatch between declared definitions and available table data fails as an invalid import.

### FP-17: JSON processing and data exchange

- JSON values retain objects, arrays, strings, numbers, booleans, and JSON null. Validation distinguishes valid from malformed JSON, strict conversion refuses malformed input, and conversion from scalar and nested SQL values preserves the corresponding JSON content. JSON null remains distinguishable from SQL null. Converting a SQL null produces SQL null.

- Extraction accepts a supplied JSON document with unique object member names and a plain-form JSON Pointer as defined by RFC 6901 (2013), returning the selected JSON value. A missing member or out-of-range array position returns SQL null. Text extraction returns the selected scalar's text content, with JSON null yielding SQL null.

- The database's JSON path selection additionally supports object-member selection, zero-based array positions, negative positions counting from the end, and constant wildcard paths selecting object or array contents as a list. Malformed paths fail as invalid paths; wildcard selection with a row-varying path is refused as an unsupported path. An unmatched wildcard yields an empty list.

- JSON inspection exposes value kind, object keys, array length, and nested structure. Transformation to caller-declared SQL structs, maps, and lists converts matching content. Non-strict transformation supplies null for absent fields and returns null for an unconvertible field; strict transformation refuses incompatible content and may refuse a missing declared field.

- Merge patch applies RFC 7396 (2014) to the caller's first JSON document as the target and each subsequent supplied JSON document as a patch in argument order. For non-null documents, each patch operates on the preceding result. For SQL nulls, a SQL-null patch resets the result to SQL null, and a later non-null patch establishes a new result.

- Coalescing deep merge starts with the first supplied document and applies subsequent patches in argument order. A JSON-null patch leaves the target unchanged. Otherwise two objects combine members recursively, omitting a JSON-null patch member even when its key is absent from the target; a non-object target or a non-object patch is replaced by the patch. A SQL-null patch resets the result to SQL null, and a later non-null patch establishes a new result.

- Local JSON reading accepts newline-delimited documents, a top-level array of records, and consecutive standalone documents, with explicit or automatically recognized framing. A caller-supplied column schema takes precedence over inferred types; missing object members yield null. Disabling schema inference without supplying columns is refused as a missing schema, and framing inconsistent with an explicitly selected format is refused as malformed input.

- JSON files supplied as a list or path pattern can form one relation, with compatible inferred fields combined and absent fields filled with null. Export writes table or query rows as JSON records with selected array or newline-delimited framing. Uncompressed, gzip-compressed, and Zstandard-compressed local JSON input and output are supported. JSON input detects gzip and Zstandard compression from the .gz and .zst filename suffixes by default. Missing input files, malformed records under strict reading, and unwritable output locations fail as input or output errors.

- With whole-file schema inspection and object-to-map inference disabled for both large and sparsely populated objects, object-record fields containing non-null booleans infer boolean values, integral JSON numbers within the signed 64-bit range infer signed 64-bit integers when all non-null values in the field are nonnegative or all are negative, and finite numeric fields containing fractional values infer double precision. Fields containing only text that does not represent a temporal value infer text. Absent members and JSON nulls do not prevent inference from the other values. Compatible nested objects infer named fields and homogeneous arrays infer lists of their inferred element type.

### FP-18: Application data integration

- Applications can prepare a parameterized SQL statement, inspect its parameter and output descriptions, bind typed positional or named values including nulls, and execute it repeatedly with replacement bindings. Bound values are data rather than SQL syntax. An unknown parameter, a required parameter with neither an explicit binding nor an available named SQL variable, or an unconvertible binding fails as an invalid binding.

- Prepared statements use current visible data on each execution. After a compatible schema change they remain executable; removal of an object or an incompatible schema change needed by the statement fails as an invalid prepared statement rather than returning an earlier result.

- Applications can read complete results or consume successive batches of rows with their types, names, and validity. Ordered queries retain their order across batches, and completion is distinguishable from a fetch failure. A live streamed result occupies its connection: another query on that connection is refused as a resource-in-use conflict until the stream is exhausted or released.

- Typed application appending accepts rows or column batches for a chosen table, including nested values, nulls, explicit defaults given by constant expressions, and a selected destination-column subset. Successfully completed appends become table rows under the connection's transaction rules. Wrong column counts, incompatible values, incomplete rows, and integrity violations fail as invalid appends.

- Apache Arrow data can be consumed with its complete field set into a SQL relation, whose fields can then be selected in queries, and query results can be exported as Arrow data, preserving row count, field order, compatible scalar and nested types, values, and nullness through a round trip. Input arrays inconsistent with their schema or declared lengths, and decreasing variable-length element offsets, are refused as malformed Arrow input.

- An application can cancel a running query through its connection and observe an interruption rather than a successful complete result. Ending the interrupted operation leaves the connection usable for subsequent valid operations after any required transaction rollback.

- A query execution time allowance is measured in milliseconds, with zero meaning no time limit and zero as the default. For long-running range expansion, relational joins, grouping, ordering, and window analysis, exceeding a positive allowance causes an interruption with a diagnostic.

- For named statement parameters whose names do not begin with a digit, an explicitly supplied binding takes precedence over a same-named SQL variable; otherwise the connection's current variable supplies the value on each execution. Positional parameters require supplied bindings.

### FP-19: Extensions and custom computations

- A compatible locally available database extension can be installed and loaded without a remote service, making its additional functions, types, or data readers available to SQL. Loading an already loaded extension is harmless. A missing binary is refused as an input/output failure with a diagnostic. An extension incompatible with the running database version or platform is refused as invalid input with a diagnostic.

- Signature verification is enabled by default. With it enabled, an extension without a valid trusted signature is refused as an input/output failure with a diagnostic. A caller can trust a supplied repository public key. Extension authentication uses RSA-2048 RSASSA-PKCS1-v1_5 as specified by RFC 8017 (2016), with SHA-256 as specified by FIPS PUB 180-4 (2015). The authenticated digest is the SHA-256 digest of the concatenated binary SHA-256 digests of consecutive 1,048,576-byte blocks of the uncompressed artifact, excluding its final signature bytes; the final block may be shorter. The signature must verify against the trusted key for that digest. Explicit permission to load unsigned extensions disables that signature requirement while preserving the ordinary version and platform compatibility requirements.

- Applications can register scalar computations with declared input and output types and use their returned values in SQL expressions. Registered overloads select a compatible declared signature; incompatible arguments fail as an unmatched computation. Default null handling returns null for constant null arguments; an explicit special-null declaration allows the computation to determine that result. For row-varying null inputs, application vector computations can return caller-defined null or non-null results independently of the input nullness.

- Applications can register aggregate computations and table-producing computations. An aggregate produces the caller-defined result for each contributing group, and a table computation exposes its declared columns and generated rows as a relation that can be filtered and joined. A computation's explicitly reported error fails the query with that cause rather than returning a successful partial result.

### FP-20: Catalog inspection and query diagnostics

- Catalog inspection exposes visible databases, schemas, tables, columns, views, types, functions, macros, sequences, indexes, constraints, and triggers with their identities and owning objects. It provides declarative definitions for tables, views, indexes, and triggers; expressions and parameters for macros; labels for enumeration types; bounds, increments, and cycling attributes for sequences; and the kind and participating columns of constraints. Databases and schemas provide identity and ownership metadata, while built-in functions provide their kind and input signatures, with declared result types for scalar and aggregate functions. It distinguishes temporary from persistent objects, nullable from non-nullable columns, and immediate from deferred keys. Constraint inspection reports each primary-key column's non-null requirement as a separate non-null constraint. Creation, alteration, and deletion are reflected according to the inspecting transaction's visibility.

- A query description exposes the output column names, order, types, and nullability without returning its data rows. A column summary exposes the relation's row count and each column's minimum and maximum non-null values, with absent extrema for columns containing no non-null values. For a nonempty relation it also exposes the percentage of rows whose column value is null.

- Explaining a query describes its relational operations without applying its data modifications. Execution analysis runs the operation and exposes actual row counts and elapsed durations for the executed work. Total query elapsed duration measures wall-clock time, including time spent executing caller-registered computations. It is no shorter than an independently observed interval wholly within execution and no longer than the complete query call, allowing 0.005 seconds of measurement error at each boundary. A scan, filter, join, aggregation, and ordering remain distinguishable in diagnostics when present in the described operation; estimates are distinguishable from measured row counts.
