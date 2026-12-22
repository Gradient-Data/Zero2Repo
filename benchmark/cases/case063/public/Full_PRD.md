# Quorvex Full Product Requirements

Quorvex is a parser generator and an incremental parsing library for language tools. It provides concrete syntax trees, structural queries, syntax highlighting, code navigation, and tools for developing grammars.

### FP-01: Parser building and language loading

- Given generated parser sources and a working local C toolchain, build a native parser library that applications can load as the requested language. Include a supplied external scanner in the resulting parser; unreadable sources and compilation or linking failures produce a build failure.

- With a local WebAssembly compiler toolchain available, build a Wasm parser module from the parser sources and supplied external scanner. Wasm scanners used by native applications must not request scanner diagnostic logging. The resulting module can supply its language to Web and to native applications with WebAssembly execution enabled.

- Load a caller-supplied native parser library or Wasm parser module by its language identity. An unreadable library, malformed module, or module lacking the requested language is refused as a language-loading failure.

- Accept parseable languages with parser ABI versions 13, 14, and 15 for assignment to a parser. Refuse languages outside that range as incompatible.

- Native applications can load several Wasm languages and select among them for successive parses. A Wasm language requires WebAssembly execution support associated with the parser; assigning one without that support is refused as unavailable execution support.

### FP-02: Language inspection and lookahead

- For a loaded language, enumerate its node kinds and field names and resolve field identities and visible or supertype node-kind identities in both directions. Ordinary hidden kinds can be enumerated and classified but are not resolved by name. Node-kind inspection distinguishes named, anonymous, hidden, and supertype kinds; an unknown name or out-of-range identity returns an absent result.

- Expose the language's parser ABI version. For ABI 15 languages carrying a language name and a release version whose three numeric components are each between 0 and 255 inclusive, expose that name and those components. Metadata unavailable in an older parser is represented as absent.

- For ABI 15 languages, enumerate the supertypes recorded by the language and the subtype kinds belonging to each. Requesting subtypes of a kind that is not a recorded supertype yields no subtypes.

- Expose the number of parsing states in a language. Given that language and one of its parsing states, enumerate the grammar symbols valid as lookahead in that state and resolve their names. Invalid states are refused; exhausted enumeration remains exhausted until reset, and resetting to a valid state restores its symbols.

- Given a valid exposed parsing state and a grammar-symbol identity, expose the successor parsing state for that symbol. This operation uses the original grammar identity of an aliased node rather than its displayed alias.

### FP-03: Language discovery and selection

- Discover grammar repositories from caller-configured search directories and read all grammar declarations in each discovered repository, including repositories containing several grammars. Listing discovered languages distinguishes their identities, source locations, scopes, and filename associations.

- For command-line parsing and structural querying, an explicitly supplied parser library takes precedence over a requested scope. Otherwise, a requested scope selects its registered language; an unknown scope is refused as an unknown-language selection.

- Without an explicit library or scope, select a grammar associated with the complete source filename before one associated with a filename extension. Among matching extension associations, prefer the longest compound extension. A filename association takes precedence over the current grammar project.

- When several grammars share a filename association, compare the length of each content pattern's first match in the source. A unique longest nonempty match selects its grammar. If no pattern matches and exactly one candidate has no content pattern, select that candidate.

- When no filename association selects a language, use the current grammar project; for a project declaring several grammars, its first declaration is the default. If there is no applicable current grammar and exactly one grammar declares a first-line recognition pattern, a match against the source's first line selects its grammar. With no selectable language, refuse the operation as missing a language.

- Command-line users can create an editable user configuration for grammar search locations and highlighting styles and select an alternative configuration for an operation. A supplied configuration that cannot be read or parsed produces a configuration failure.

- After a grammar has been selected, command-line consumers use changes to its generated parser, external scanner, and explicitly declared additional source dependencies on subsequent invocations when the modified files are newer than the previously built parser library. A requested rebuild uses the current sources; a failed rebuild produces a build failure.

### FP-04: Source parsing and syntax-error recovery

- Given an assigned language and a source document, an uncancelled parse produces a concrete syntax tree governed by that language's grammar, including its punctuation tokens and named constructs. Parsing without an assigned language produces no tree and is reported as unavailable parsing.

- Accept source supplied as a contiguous text buffer or through a caller-provided source reader. The reader receives the requested location in the original document, may supply bounded portions of the document, and signals its end; the resulting syntax tree represents the supplied source.

- For well-formed input, interpret caller-supplied text bytes as UTF-8 under RFC 3629, November 2003, or UTF-16 under RFC 2781, February 2000, with the caller's selected little-endian or big-endian byte order for UTF-16. Grammar matching operates on the characters represented by those bytes, including supplementary characters.

- Accept a caller-provided character decoder for source in another encoding. The tree's grammar interpretation follows the characters that decoder supplies, while source locations continue to refer to the supplied document.

- Source that violates the assigned grammar still produces a syntax tree identifying the presence and locations of syntax errors. Distinguish unrecognized source regions from missing tokens introduced by recovery; missing tokens occupy an empty source span. For an otherwise well-formed document with its final required closing delimiter or statement terminator omitted, recovery represents the omitted token as missing. Recognized constructs outside an erroneous region remain accessible in the tree.

- For a language using a supplied external scanner, parsing accepts the scanner's recognized tokens in the grammar contexts permitting them, with the scanner-selected source spans. Scanner recognition takes precedence over an ordinary token at the same permitted position.

- Command-line parsing accepts source files, filename patterns, and a supplied list of source paths, and parses standard input when no source paths are supplied. It reports the tree for each parsed input and an unsuccessful overall parse result if any parsed input contains syntax errors; unreadable inputs produce an input-reading failure.

- Command-line parsing accepts explicit UTF-8 and little-endian UTF-16 source encodings. Without an explicit encoding, a little-endian UTF-16 byte-order mark selects that encoding, and input without a UTF-16 byte-order mark is treated as UTF-8.

- Source spans include their start and exclude their end. Native callers measure source offsets and columns in bytes of the supplied encoding; Web callers measure them in UTF-16 code units. Offsets, rows, and columns start at zero. A line feed advances the row and resets the column; other characters advance only the column by their encoded width.

### FP-05: Parsing selected document ranges

- A caller can select one or more disjoint source ranges for a parse. Only text in those ranges contributes to the language's syntax, and the returned nodes retain locations in the original full document. An empty selection restores whole-document parsing.

- Selected ranges must be in increasing source order, must not overlap, and must not end before they start. A selection violating these byte-position rules is refused as an invalid range selection and leaves the previous selection unchanged.

- A caller can retrieve a parser's selected ranges and the ranges used to produce a tree. Changing the parser's selection does not alter the recorded selection of an already-produced tree.

### FP-06: Syntax-tree inspection and traversal

- A caller can inspect a tree's root and every visible descendant, including each node's kind, source span, language, named or anonymous status, extra-token status, whether the node itself is a syntax error, whether its subtree contains a syntax error, and missing-token status. For aliased nodes, both the displayed kind and original grammar kind remain available. Nodes expose the parsing states immediately before and after their grammar construct for language lookahead and transition inspection.

- Navigate the immediate parent, children in source order, and preceding or following siblings. Child and sibling navigation also offer a view restricted to named nodes. Counts expose immediate children, immediate named children, and all visible nodes in the selected subtree including its root. Requests for nonexistent relatives or children produce an absent result. A node reached through different navigation paths compares as the same occurrence.

- Retrieve children by their grammar-assigned fields and inspect the field associated with a child. Field access follows the visible tree through hidden grammar rules; a field absent from the node produces an absent result.

- Given a source span within a node, retrieve the smallest visible node spanning that range within its subtree, including the supplied node itself, either among all nodes or among named nodes only. A reversed span produces an absent result. Given a source location, retrieve the first child whose end lies after that location, either among all children or named children only; a location at or beyond all child ends produces an absent result.

- Walk a subtree with an independently movable traversal position, exposing its current node, field, relative depth, and descendant position. The traversal field is relative to the starting subtree, so the starting node has no traversal field. Depth counts visible parent links back to the starting node. Descendant positions start at zero for that node, place a parent before its children, and place an earlier sibling's descendants before a later sibling. Movement can visit the first or last child, either adjacent sibling, or the parent; movement outside the starting subtree fails without changing the current position.

- A traversal position can be copied, reset to another subtree, or repositioned to a descendant or a child at a supplied source location. Moving one copied traversal position does not move another, and a reset establishes the newly selected traversal bounds.

- Produce a textual representation of a node's named structure, with its child relationships and assigned fields. A tree can also be presented as a concrete syntax tree or XML, preserving represented node relationships and source spans. A diagnostic DOT graph preserves visible node relationships and the whole-source root range.

### FP-07: Incremental editing and structural changes

- Given an edit described by its start, former end, and replacement end in consistent source coordinates, adjust a tree's source spans to the edited document without changing its existing syntax kinds. Separately retained nodes, standalone points, and standalone ranges can receive that same edit. For standalone points and range endpoints, positions before or at the edit start stay unchanged unless the edit is an insertion; positions at or after its former end shift to retain their distance through the surviving suffix from the replacement end. A standalone point or retained node start strictly inside replaced text moves to the replacement end; an endpoint of a standalone range strictly inside replaced text moves to the edit start. For these standalone positions and retained node starts, a position at an insertion site follows the inserted text.

- Given the edited document and the previous tree adjusted for exactly those edits, produce an updated tree with the grammar interpretation and source locations of the new document.

- Using a grammar consisting of independently terminated alphabetic-identifier statements and delimited alphabetic text-block statements, with optional spacing between statements, keep the number of statements fixed. For well-formed native source, lengthening one unchanged text-block token by a factor of ten must increase median time to reparse a fixed-size edit within an identifier in a different statement by less than a factor of five, once that unchanged token is at least 100,000 bytes long. The token keeps its kind and contains no line breaks. Parsing time excludes source preparation and tree-position adjustment; the host, language, source-delivery method, edit, and parser controls remain the same as token length changes.

- Comparing an adjusted old tree with its updated tree returns ranges covering source positions whose enclosing sequence of syntax kinds has changed; outside those ranges, that sequence is unchanged. An edit that only shifts existing syntax without changing its kinds or relationships yields no changed ranges. Returned ranges may extend beyond the smallest changed span.

- A copied tree can be inspected, edited, reparsed, or released independently of the original. Editing or releasing one copy leaves the other copy's structure and source spans intact, including when separate copies are used by separate application threads.

- Command-line parsing can apply caller-supplied source edits after the initial parse and present the resulting updated trees. Each successive edit applies to the document produced by the preceding edit; a malformed edit description is refused as an invalid edit.

### FP-08: Parse cancellation and reuse

- A caller can observe parsing progress, including the current source location and whether a syntax error has been encountered, and request cancellation from the progress observer. A cancelled parse returns no completed tree.

- After cancellation, continuing with the same source and language can complete the interrupted parse. An explicit reset abandons the interrupted parse so that the parser can parse a different document without carrying over that document's syntax.

- The same parser can be used for successive complete documents and can change its assigned language between them. A later successful parse reflects its own source and selected language, independently of previously completed documents.

### FP-09: Structural queries

- Given a language and structural query patterns, produce a query usable on that language's trees. Refuse malformed query syntax, unknown node kinds, unknown fields, references to undeclared captures, and child relationships impossible under the grammar, identifying both the problem category and its location in the supplied query.

- Patterns can constrain named kinds, anonymous tokens, nested children, required child fields, and absence of specified fields. Unspecified children do not prevent a match, and specified child patterns preserve their sibling order.

- Patterns support a wildcard for all nodes and a wildcard limited to named nodes. They can target syntax-error nodes, all missing tokens or a specified missing-token kind, and declared supertypes or a specified subtype within a supertype context.

- Support alternatives, grouped sibling sequences, optional patterns, zero-or-more repetitions, and one-or-more repetitions. Captures associate caller-chosen names with the nodes matched at their declared positions, including every occurrence captured by a repeated pattern.

- Child anchors constrain a match to the first named child, the last named child, or adjacent named siblings according to their placement; anonymous siblings do not break adjacency. An edge anchor beside an empty optional or repeated element constrains the nearest element that did match. Between two matched siblings, anchors separated only by empty elements still require adjacency.

- Refuse anchors at the beginning or end of a sibling group or an alternative group as invalid query structure.

- Query execution on a supplied subtree returns each completed match with its matching pattern and named captured nodes. Callers can instead consume captures in source order, distinguish exhaustion from another result, and reuse a query execution position for a new subtree or query.

- Restrict query results by source ranges expressed as source offsets or document positions. An intersecting-range restriction admits matches overlapping that range; a containing-range restriction admits only matches whose pattern root and captured nodes are fully inside it. Both restrictions can apply together. Without a restriction, the entire supplied subtree is searched. An all-zero end position means unbounded, and a start beyond a bounded end is refused as an invalid search range without replacing the previous restriction.

- A caller-supplied maximum starting depth limits where a pattern's root can match relative to the supplied subtree.

- Disabling a pattern prevents its matches, and disabling a capture removes that capture from subsequent results without suppressing other captures. A caller can remove a current match from further capture delivery.

- Query inspection exposes each pattern's location in the supplied query, capture names, literal values, capture repetition requirements, and whether a pattern has one root. A copied query can be used independently of the original. Patterns are identified in source order, and capture identities follow the order of their first declaration.

- Query execution returns all matches by default. Results reported as incomplete under a caller-requested search budget contain only valid matches and are distinguishable from ordinary complete exhaustion.

- A query progress observer can cancel execution. Already-completed matches remain deliverable, incomplete matches are discarded, and the stopped execution yields no further results after completed matches are consumed until explicitly started again.

- Command-line users can apply a supplied structural query to source files and receive matches or source-ordered captures with their source locations. Captured text is reported for single-line captures in either mode and for multiline captures in capture mode. Query errors are reported as query failures rather than successful empty results.

### FP-10: Query text conditions and pattern metadata

- Native low-level query inspection exposes a pattern's supplied predicates and directives, distinguishing capture references from literal arguments and preserving argument order. It makes those conditions available to the caller without evaluating text conditions itself.

- Rust, Web, and command-line query consumers evaluate text equality and inequality between a capture and a literal, or between two captures that each contribute one node. For a literal comparison over a nonempty repeated capture, the default requires every captured value to satisfy the selected relation. Web consumers additionally support requiring at least one captured value to satisfy it.

- Rust, Web, and command-line query consumers support regular-expression search and its negation on nonempty captured text collections. The default requires every captured value to satisfy the selected positive or negative condition; Web consumers additionally support requiring at least one. For a capture contributing one node, these consumers also support membership and non-membership in a caller-supplied set of literal strings.

- A text equality or inequality condition takes a capture followed by one capture or literal. A regular-expression condition takes a capture followed by one literal pattern. A set-membership condition takes a capture followed by zero or more literal strings. Refuse recognized text conditions violating these argument rules, and invalid regular expressions, as invalid predicates.

- Higher-level query inspection exposes caller-supplied property assignments, positive or negative property conditions, and unrecognized predicates with their arguments. Property conditions and unrecognized predicates remain available for application interpretation rather than acting as built-in text filters.

- A match is delivered by higher-level query consumers only when every built-in text condition attached to its pattern is satisfied. Text comparison uses the complete source text of the captured node, with no trimming or case folding.

### FP-11: Syntax highlighting

- Given source, a language, a highlighting query, and recognized highlight categories, produce source regions annotated with the categories selected by matching captures. Preserve source ordering and unhighlighted text so the whole supplied document remains representable; malformed queries and incompatible languages produce configuration failures.

- Map a captured highlight category to a configured category when every component of the configured category occurs in the captured category. Prefer the applicable category with the greatest number of components; if equally specific categories apply, prefer the earlier configured category. Captures without a recognized category add no highlight.

- With a local-variable query declaring scopes, definitions, and references, references to an earlier same-name definition in their visible scope receive that definition's highlight. A definition is not visible inside its captured initializing value. Within the nearest containing scope, the latest preceding visible same-name definition wins. Scopes inherit enclosing definitions by default; a scope explicitly disabling inheritance prevents their use. Highlight patterns restricted to nonlocal names do not apply to names resolved as local references.

- With an injection query and an available injected-language configuration, highlight captured embedded source using the language named by captured text or an explicit language assignment. A captured language name takes precedence over language-setting directives. Without a captured name, the first applicable language-setting directive in query order selects an explicit language name, the current language, or its enclosing language. Nested injections retain their positions within the original document.

- By default, an injection excludes the text of the captured content node's children. An explicit inclusion request includes that text; a combined-injection request treats the matching content regions as one embedded document. An unresolved injected language contributes no embedded highlights and leaves the surrounding source available to the enclosing highlighting.

- Render highlighted source for a terminal or as HTML using caller-configured colors and text emphasis. HTML rendering protects source text from interpretation as markup, supports a complete document, a document with line numbers, and an embeddable fragment, and can carry styles through generated classes, inline styling, or classes without generated colors.

- A caller can cancel highlighting; the operation reports cancellation instead of a successfully completed highlighted document.

- When several highlighting patterns assign categories to the same node, the later applicable pattern takes precedence, subject to the local-reference inheritance rule. For highlights covering exactly the same span in an injected language and its enclosing language, the injected-language highlight takes precedence.

### FP-12: Code navigation tags

- Given source, a language, and a tagging query, return tags for captured named entities. Each tag distinguishes definition from reference, carries the query-declared entity kind, locates both its name and enclosing entity, and supplies source-line context excluding the line terminator. Entity kinds are chosen by the query rather than restricted to a built-in language vocabulary.

- Tagging queries can associate captured documentation with an entity and remove every match of a supplied documentation-cleaning pattern from each captured block. Multiple blocks are combined in source order separated by line breaks. When adjacency to a captured target is requested, retain only the trailing chain of documentation blocks whose last block ends on the target's starting line or the immediately preceding line, and whose successive blocks have no intervening blank line. Earlier blocks separated by a blank line are excluded.

- With local-scope and definition information, tagging patterns restricted to nonlocal names exclude references whose exact text matches an earlier definition in the same or an enclosing visible scope. Scopes inherit enclosing definitions by default; a scope explicitly disabling inheritance prevents their use. If several entity-role tagging patterns target the same name span, the earliest matching pattern takes precedence. A matching pattern with an entity role produces its tag even if it also captures an exclusion.

- A tagging query using a capture outside the tagging roles, entity names, documentation, exclusions, local scopes, local definitions, and local references is refused as an invalid tagging capture. Malformed queries and invalid documentation-cleaning expressions produce configuration failures.

- Source syntax errors do not prevent tags from recognized entities elsewhere in the tree; tagging exposes whether the source had a parse error. Caller-requested cancellation is reported as cancellation rather than completed tagging.

### FP-13: Grammar project management

- From supplied grammar identity and project metadata, initialize a grammar project with a starter grammar, language configuration, and the support files needed for the enabled language bindings. When required metadata is absent, interactive initialization requests it rather than silently inventing the project's identity.

- Support generated binding projects for C/C++, Go, Java, Node.js, Python, Rust, Swift, and Zig according to the project's enabled targets. C/C++, Go, Node.js, Python, Rust, and Swift are enabled by default; Java and Zig are disabled by default. For Zig, binding usability is required after the caller supplies a valid package identity.

- Ordinary initialization creates missing project files while preserving existing user files. An update request converts the module export form of an existing CommonJS grammar to ECMAScript modules.

- Reading a project's release version without requesting a change reports that version without changing project content. A supplied replacement version conforming to Semantic Versioning 2.0.0 updates the project configuration and existing generated project-version declarations for C/C++, Node.js, Python, Rust, and Zig; for the CMake declaration, this update applies when its existing version is a plain major.minor.patch version. A replacement that cannot be parsed as that version form is refused as an invalid version without changing project content.

- For release versions without prerelease or build suffixes, a requested patch increment increases the patch component; a minor increment increases the minor component and resets patch to zero; a major increment increases the major component and resets minor and patch to zero. Missing or unreadable project configuration prevents version management with a configuration-reading failure.

### FP-14: Grammar definition and parser generation

- Given a grammar expressed in JavaScript or its structured JSON representation, generate compilable C parser sources recognizing the described language. JavaScript grammars may use CommonJS or ECMAScript modules; the structured form can regenerate a parser without a JavaScript runtime. JavaScript evaluation failures and unreadable or malformed grammar inputs produce generation failures.

- Grammar rules can compose literal tokens, pattern tokens, references to other rules, ordered sequences, alternatives, optional occurrences, zero-or-more repetitions, and one-or-more repetitions. The first declared rule is the document's starting rule, and alternatives express language choices rather than priority by their listed order.

- Token patterns support character classes, character ranges, character-set union, intersection and subtraction, grouping, alternation, repetition, Unicode character escapes and Unicode property escapes, and case-insensitive matching of ASCII letters. Unsupported lookaround assertions, backreferences, and start or end assertions in token patterns are refused as unsupported token expressions.

- A grammar can combine terminal expressions into one token. A token declared immediate accepts no intervening extra text before it. By default, spaces, horizontal tabs, carriage returns, and line feeds may separate tokens; explicit extra rules replace that default and can admit named extra nodes such as comments.

- For ordinary token choices permitted by the grammar at a source position, select higher lexical precedence first, using zero for unspecified lexical precedence, then longer matched text, then a literal token over a pattern token. If these criteria tie, prefer the token declared earlier in the grammar.

- A declared word token establishes complete-word boundaries for keywords matched by that token, preventing a keyword prefix from being accepted inside a longer word. Reserved-word sets prevent their members from acting as ordinary words in the applicable grammar context; a context-specific set replaces the global set, including an explicitly empty set.

- Parsing precedence resolves competing grammatical interpretations in favor of the higher declared precedence; unspecified numeric precedence is zero. Named precedence declarations list names from higher to lower precedence within each group.

- For competing interpretations at equal parsing precedence, left associativity prefers the interpretation ending earlier and right associativity the one ending later. A declared intentional conflict permits competing interpretations; among successful interpretations with different total dynamic precedence, choose the one with the greater total.

- An unresolved grammar conflict prevents parser generation and produces a conflict failure identifying the conflicting grammar rules. Undefined rule references, recursively self-referencing inlined rules, and named ordinary extra rules that can match empty input are refused as invalid grammars. An ordinary syntactic rule referenced within another rule must not match empty text unless that match explicitly requires end of input; violating this rule produces an invalid-grammar failure. The document starting rule may accept empty input when it is not referenced within other rules.

- Visible grammar rules explicitly named by the author are named nodes, while literal and pattern tokens used directly within rules are anonymous unless aliased. Grammars control visible tree structure through hidden rules, inlined rules, aliases, fields, and supertypes. Unless an alias makes a matched construct visible, hidden, inlined, and supertype rules do not add their own visible wrapper nodes; their visible children remain at the surrounding level in source order. Aliases determine the displayed node kind: a literal-label alias is anonymous, and a grammar-reference alias is named. Fields identify the resulting visible children.

- Grammar inheritance can extend a supplied base grammar, preserve unchanged rules, and replace or extend selected inherited rules and declarations. The generated parser follows the resulting combined grammar.


- An explicit end-of-input condition matches without consuming characters. It may terminate a rule; choice branches placing further symbols after that condition cannot recognize input. An end-of-input condition inside a token expression is refused as an invalid token definition.

- Generate parsers targeting ABI 14 or ABI 15, using ABI 15 by default. A requested generation target outside those two versions is refused as an unsupported target.

- The first declared reserved-word set is the global set. A reserved-word declaration referring to an undefined rule is refused as an invalid grammar.

### FP-15: Static node-type descriptions

- From a grammar, produce structured descriptions of its possible visible node kinds, distinguishing a kind's name and named status. Each distinct pair has one description, and aliases are reflected in the kinds visible to tree consumers.

- For each kind with children, describe possible kinds for each assigned field and for unassigned named children, distinguishing required from optional presence and single from repeated occurrences according to the grammar.

- Describe declared supertypes and their possible subtypes even though the supertype wrappers do not appear in trees. If a rule is declared both inline and a supertype, inline takes precedence and that rule is omitted from the supertype descriptions. A supertype member must resolve to one visible node; a hidden member that can produce multiple visible nodes is refused as an invalid supertype.

- Node-type descriptions can be generated without generating C parser sources.

### FP-16: Grammar and highlighting regression testing

- Run a grammar project's corpus of named source examples and expected trees, including nested corpus groups. A case passes when the parsed tree has the expected named structure and, when supplied, expected fields; a concrete-tree expectation also checks its represented anonymous tokens and source content. Tree mismatches produce a failed case identifying the case and the structural differences.

- Corpus selection can include or exclude case names by regular expression and restrict execution to a corpus file. Without selection controls, all corpus cases are selected. When inclusion and exclusion filters are both supplied, the inclusion filter governs name selection. A skip annotation or restriction to another platform prevents execution even when an inclusion matches. An example annotated to require a syntax error is judged by the presence of a parse error rather than an expected tree; a failing example marked to stop the run prevents later examples from executing.

- A corpus example can request one or more of the project's declared languages. The example's expected result is evaluated for each requested language; an example without an explicit language uses the project's first declared grammar when no earlier example has explicitly selected a language.

- An update request replaces mismatching corpus expectations with current error-free parse results while retaining the example's source and identity. A result containing syntax-error nodes or missing tokens is not written as an updated expectation.

- Run positive source-comment assertions for highlighting at their indicated source positions. Each assertion requires the named highlight category to overlap its indicated source span; a mismatch identifies the assertion and makes the highlighting assertion run unsuccessful.

### FP-17: Incremental parsing fuzzing

- Fuzz a grammar using selected corpus examples. A selected example whose initial parse disagrees with its expected tree is reported as an initial-expectation failure. Otherwise, mutation-and-undo trials report a failed case when the restored tree disagrees with that expectation.

- A zero iteration request checks initial expectations without mutation-and-undo trials. A positive iteration request enables trials, as does omitting the iteration request; after a trial reports failure for an example, that example has no further trial-failure reports in that run. An inclusion name filter takes precedence over an exclusion name filter when both are supplied; explicit skips still prevent execution. Reports distinguish skipped examples, exercised examples, and failures.

- A caller can supply a reproducibility seed. For a fixed corpus, language, and fuzzing controls, repeating the seed repeats the reported identity of a failing trial. Changing the seed changes the identity reported for the corresponding trial. A trial-failure report identifies the affected case and its trial seed.
