# Swift source analysis requirements

This library provides facilities for inspecting Swift source as tokens, syntax trees and resolved types. It also provides portable module vocabularies and filesystem-based discovery and analysis of Xcode and SwiftPM projects.

### FP-01: Swift tokenization

- Given Swift source text, standalone tokenization returns the source-ordered identifiers, keywords, integer literals, floating-point literals, string literals, operators and punctuation, with an end-of-input indication. Each token identifies its original source span and location; empty source produces only the end-of-input indication.

- Tokenization recognizes ordinary and backtick-escaped identifiers, decimal, binary, octal and hexadecimal integers, decimal and hexadecimal floating-point literals, ordinary and multiline strings, raw strings and raw multiline strings. These identifier and literal spellings follow the Lexical Structure chapter of The Swift Programming Language, Swift 5.9, applied to the supplied source; octal digits and numeric exponent digits in this requirement have no separators, and raw-string bodies contain no interpolation. An ordinary string containing balanced interpolation remains one string token, including quoted strings inside that interpolation.

- Callers can either retain whitespace, newlines and comments together or omit all three. Line comments and nested block comments are treated as comments, and omitting them does not change the source locations of the remaining tokens. A line feed, a carriage return and a carriage return followed by a line feed each end one line. A token following an omitted newline remains distinguishable from one on the same line as its predecessor.

- An unterminated ordinary string, multiline string or block comment produces a lexical diagnostic identifying the unterminated construct. Tokenization preserves the preceding tokens and reaches an end-of-input indication.

### FP-02: Source analysis and syntax trees

- Analyzing a source buffer returns an inspectable syntax tree, its source and its tokens. The result retains the supplied source and filename independently of subsequent changes to the caller's buffers. Empty source has an empty source-file tree. A missing source buffer is refused; an explicitly supplied source length greater than 4,294,967,295 bytes is refused as too large.

- Both terminated text and explicitly length-counted source are accepted. Length-counted analysis uses exactly the supplied number of bytes, without requiring a terminator, and retains embedded zero bytes in the accessible source.

- The tree distinguishes variable and constant declarations, functions, initializers, deinitializers, subscripts, classes, structures, enumerations, protocols, actors, extensions, imports and type aliases. It retains declared names, nested declarations, parameter labels and types, return types, generic parameters and constraints, attributes and declaration modifiers. Stored properties, computed getters and setters, and property observers remain distinguishable.

- The tree preserves the nesting and operand roles of literals, identifiers, tuples, array and dictionary literals, prefix expressions, binary expressions, assignments, ternary expressions, casts, calls, member access, subscripting, optional chaining, forced unwrapping, closures, capture lists, trailing closures, key paths, error-propagation expressions and suspension expressions. It distinguishes the key and value of each dictionary entry. Parentheses determine grouping; multiplication, division and remainder bind more tightly than addition and subtraction, which bind more tightly than comparisons, then logical conjunction, then logical disjunction, then assignment. Ordinary arithmetic operators associate to the left and assignments to the right. Other operator combinations preserve grouping explicitly supplied through parentheses.

- Conditional statements, guards, sequence loops, precondition and postcondition loops, switches, error-handling blocks, deferred blocks, return, throw, break, continue and fallthrough retain their conditions, bodies and branch relationships in the tree. Enumeration, tuple, wildcard, value-binding, type-check and type-cast patterns remain distinguishable; identifier bindings within tuple patterns retain their optional-binding distinction. The listed constructs use the syntax described in the corresponding Language Reference chapters of The Swift Programming Language, Swift 5.9, applied to the caller's source.

- A custom infix operator declared after its precedence group and before its use groups relative to addition according to a single declared higher-than or lower-than relationship with the addition precedence group. Its operator identity and operands remain inspectable.

- Given an existing analysis result and a bare expression, callers can obtain that expression's syntax tree and tokens without supplying an enclosing declaration. Repeated expression requests preserve the earlier returned expression trees for the lifetime of the owning result. A missing owner or missing expression is refused.

### FP-03: Portable module vocabulary

- Given a module name and textual Swift module interface, vocabulary extraction records public and open structures, classes, enumerations, protocols, actors and type aliases, including nested public declarations. A top-level declaration without public or open access does not itself add a type in ordinary extraction. An extension records its target even without a public primary declaration, using the final type name rather than its module qualifier; a primary declaration establishes its declared kind independently of whether extensions appear before or after it.

- Repeated additions merge into the named module without duplicating a type name. Clients can also add a named type directly with one of the six declaration kinds: structure, class, enumeration, protocol, actor or type alias. Directly adding an existing type name preserves its recorded kind. Module and type queries expose names, kinds and counts and distinguish an absent module or out-of-range entry from a present one. Empty interface text adds no types.

- For recorded types, extraction retains method, property, initializer, subscript and enumeration-case declarations as member signatures without bodies, and records directly declared conformances. Extension members and conformances belong to the extended type. Repeated identical member signatures and conformance names are not duplicated.

- Testable extraction additionally records internal type declarations, including nested declarations; private and file-private declarations do not themselves add types. A caller can restore a module to a previously recorded type count, removing types added after that point without changing other modules. Restoring an absent module or requesting a count no smaller than its current count leaves the vocabulary unchanged.

- Serializing a vocabulary to portable text and loading it again preserves module membership, type names and kinds, member signatures, direct conformances and import dependencies. Names-only, member-bearing and conformance-bearing vocabularies are accepted. Empty text loads as an empty vocabulary; unrecognized text records add no entries, and a missing input buffer is refused.

- Given starting module names, callers can obtain the set of those modules and their transitively imported modules present in the vocabulary. Each reachable module appears once, and absent starting or dependency modules are omitted. A capacity-limited destination receives as many distinct reachable modules as fit, while the reported total remains the size of the complete reachable set.

- For a type name belonging to only one module, a member lookup by type and member name returns a recorded signature and its declaration kind. When both a property and a same-named callable member exist, plain-access lookup prefers the property and callable lookup prefers the callable member; if the preferred kind is absent, the other recorded kind remains available. A missing member is reported as absent.

- Vocabulary extraction records the distinct module names named by actual source imports as dependencies of the supplied module, including modules not present in the vocabulary. Declaration-specific imports identify the containing module. Comment and string contents do not create dependencies.

### FP-04: Type inspection and substitution

- Callers can inspect and describe scalar, named, optional, array, set, dictionary, tuple, function, generic-parameter, generic-instance, associated-type-reference, metatype and protocol-composition types. The scalar categories distinguish no value, Boolean, machine-width signed and unsigned integers, signed and unsigned integers of 8, 16, 32 and 64 bits, single- and double-precision floating point, string, character, substring, binary data, JSON encoder and JSON decoder. Descriptions distinguish component types and their order; function descriptions distinguish parameter and result types and asynchronous and throwing effects, tuple descriptions retain supplied element labels, and metatype descriptions identify the represented type.

- Comparing fully specified types of the same kind, without metatype components, reports equality according to their component types: names distinguish nominal types; a generic instance has its base type and ordered arguments; optionals, arrays and sets have their contained type; dictionary keys and values are distinct roles; and function parameter order, result type, asynchronous effect and throwing effect participate. Tuple element order participates, but tuple labels do not. Associated-type references compare both the enclosing generic parameter name and the associated-type name; protocol compositions compare the ordered protocol types. Ordinary comparison identifies generic parameters by name, while deep comparison also distinguishes their declared positions. Scalar types of the same category compare equal. Two absent types compare equal, and an absent type differs from a present type.

- Given a type and caller-supplied replacements for generic parameter or named-type names, substitution replaces matching occurrences inside optionals, arrays, sets, dictionaries, functions, tuples and generic arguments. Replacements are used as supplied rather than being further substituted, and a generic instance retains its base type. Unmapped components retain their meaning, tuple labels and function effects are preserved, and the original type is unchanged. A replacement collection retains up to 16 distinct names; replacing an existing name updates its value, while additional distinct names beyond that capacity are not retained. Looking up an unmapped name reports absence.

- Backend clients can record and query whether a named type has a named protocol conformance and retrieve a supplied condition for a conditional conformance. Queries distinguish recorded relationships from absent ones. For repeated records of the same type and protocol, the first recorded condition remains the one returned, including absence of a condition when the first record is unconditional.

- Backend clients can record and retrieve concrete associated-type bindings by enclosing type, protocol and associated-type name. An unrecorded combination reports absence. Recording a combination again leaves its first recorded binding as the query result.

- Backend clients can initialize the built-in protocol relationships described below. Initialization replaces previously recorded relationships. Each listed relationship is unconditional, and unlisted type-and-protocol pairs are absent immediately after initialization. The protocol roles are the corresponding Swift 5.9 protocol concepts.

- The default signed integer has built-in relationships for equality, hashing, ordering, numeric operations, binary integers, signed integers, signed numeric operations, fixed-width integers, custom string conversion, sendability, combined encoding and decoding, separate encoding, separate decoding, integer-literal conversion and copyability.

- Signed integers of 8, 16, 32 and 64 bits, and unsigned machine-width integers and unsigned integers of 8, 16, 32 and 64 bits, have the built-in integer-literal conversion relationship.

- Single- and double-precision floating-point types have built-in relationships for equality, hashing, ordering, numeric operations, floating-point operations, binary floating-point operations, custom string conversion, sendability, combined encoding and decoding, integer-literal conversion, floating-point-literal conversion and copyability.

- Strings have built-in relationships for equality, hashing, ordering, custom string conversion, string-literal conversion, sendability, combined encoding and decoding, collection access and copyability.

- Booleans have built-in relationships for equality, hashing, custom string conversion, sendability, combined encoding and decoding, Boolean-literal conversion and copyability.

- Arrays have built-in relationships for collection access, sequence iteration, random-access collection access, mutable collection access, range-replaceable collection access, array-literal conversion and sendability.

- Dictionaries have built-in relationships for collection access, sequence iteration, dictionary-literal conversion and sendability.

### FP-05: Scoped names and type inference

- Source analysis resolves references to declared types and functions even when their declarations occur later in the same file. References within a function or nested block resolve visible declarations, including parameters and local variables, provided ordinary declarations do not reuse a name from an enclosing scope. Names in separate switch cases do not conflict merely because they have the same spelling.

- Unannotated integer, string, Boolean and floating-point literals receive Swift's default integer, string, Boolean and double-precision floating-point types respectively. A declaration with an explicit single-precision or double-precision floating-point annotation gives that type to a compatible floating-point literal initializer. In nonempty homogeneous array and dictionary literals, component types determine the collection type; explicit floating-point element or value annotations also determine the contained literals' types.

- Resolved annotations retain optional wrapping, array and set elements, dictionary keys and values, tuple elements, function parameters and results, named types and generic arguments. Postfix optional annotations use a single optional marker; nested optional wrapping is supported through explicitly nested generic optional annotations. Type aliases resolve to their declared underlying type. A type's generic parameters, nested types and nested aliases are visible in its members, and aliases and nested types declared in extensions are available to other extensions of the same type.

- Arithmetic on two values of the same resolved numeric type retains that type. Comparisons and logical conjunctions and disjunctions produce a Boolean type. A successful conditional cast produces an optional of the target type. Optional binding exposes the wrapped type inside a conditional branch, and a guard binding exposes it in the enclosing scope after the guard. Such a binding may shadow an existing parameter.

- Callers may supply external type names already known to be in scope; unqualified references to those names resolve as named types without requiring their declarations in the submitted source.

### FP-06: Source diagnostics and recovery

- Single-file analysis exposes lexical, syntax and semantic diagnostics together with the recoverable tree. An arithmetic infix operator followed by a separate operator that cannot serve as a prefix expression is diagnosed as malformed syntax. The diagnostic identifies the nature and source location of the problem.

- An incomplete top-level declaration does not discard complete declarations that precede it. A function body missing its closing brace at the end of source still yields an inspectable function declaration. After an arithmetic expression containing an unexpected operator in operand position, a complete top-level declaration starting on the following line remains inspectable.

- An unqualified user-defined type name containing at least two ASCII letters is diagnosed as undeclared when used in an annotation without a visible declaration, supplied external name or active imported or SDK vocabulary entry. This requirement concerns names outside the predefined types, protocols and metatype names of Swift 5.9. Each such diagnostic identifies the offending reference; independent annotations in separate declarations retain separate diagnostics and source ranges.

- Semantic analysis retains up to 99,999 individual diagnostics per analysis. When further semantic diagnostics occur, the result additionally reports how many were suppressed, with at most 100,000 retained entries including that summary. This count measures semantic diagnostics, separately from lexical and syntax diagnostics.

### FP-07: Whole-module analysis

- Callers can analyze multiple source files as one Swift module. Type and function declarations in one file are available to sibling files, including forward references across the supplied file order. Each file retains its own filename, source, tokens and tree, and the caller's input buffers may be changed after the files have been added.

- Module analysis distinguishes a semantically clean module from one with semantic diagnostics. Each located semantic diagnostic identifies its originating file and position within that file.

- An empty module cannot be analyzed. Adding a missing source buffer is refused. Adding source or changing attached vocabularies after analysis is refused, as is analyzing the same module again. A refused file addition does not increase the number of module files. File queries outside the available range report absence.

- Callers can identify the first added file containing top-level executable statements or top-level variable or constant declarations; a module containing only type, function and import declarations has no such entry file. Bare-expression parsing is also available with a module as the owner, retaining the returned expressions for the module's lifetime.

### FP-08: Import-scoped external types

- Single-file or whole-module analysis can use a supplied vocabulary to resolve source imports without an installed Swift SDK or the imported module's compiled binary. Importing a recorded module makes its type names available as named types in the importing analysis. A declaration-specific import identifies its containing module rather than treating the declaration kind as a module name.

- The supplied import vocabulary does not make unrelated modules' type names globally available. Text resembling an import inside a comment or string does not introduce an import.

### FP-09: Supplementary SDK names

- A caller may attach a separate SDK vocabulary to whole-module analysis. A type name found anywhere in that SDK vocabulary resolves even without a corresponding source import. This explicitly broadens import-scoped name resolution only for the separately supplied SDK vocabulary; project-module names held solely in the import vocabulary remain import-scoped.

- Given a vocabulary containing direct conformance or superclass names that lack declarations, callers can materialize those missing names as additional named types. Referenced names from 1 through 127 UTF-8 bytes contribute entries; longer names do not. Names already recorded anywhere in the vocabulary are not added again. The operation reports the number of newly added names.

### FP-10: Calls and member types

- Calls to declared functions expose the function's result type. Among non-generic overloads with fully resolved argument types, no omitted default arguments and no variadic parameters, an exact type match is preferred over conversion of an integer literal to a floating-point parameter. Explicit argument labels distinguish otherwise applicable overloads. If distinct floating-point overload signatures require the same conversion of an integer literal and neither is an exact match, the call is diagnosed as ambiguous.

- A function call may omit trailing parameters with declared defaults and may supply zero or more compatible arguments to a trailing variadic parameter, retaining the function's result type. Among otherwise equally matching non-generic overloads, the candidate requiring fewer omitted default arguments is preferred. For a set of two or more non-generic overloads where every candidate is excluded by argument count, argument labels or concrete argument types, analysis reports that no overload matches and does not assign a successful call result type.

- For a member name declared directly and without a same-name property/method conflict on a source-defined type, accessing a property returns its resolved type and calling a method returns its result type.

- For an imported vocabulary type whose recorded property or method result is an unqualified ASCII type name or one optional wrapping of such a name, member access resolves to the recorded property type and a method call resolves to its recorded result type. Non-optional named results support further member access through the same vocabulary. A method signature without a result annotation gives a no-value result. Plain property access prefers a same-named property over a method, while a call prefers the method. A member absent from the receiver’s recorded type remains without an inferred type and produces no missing-member diagnostic.

- Array element access yields the element type, dictionary key access with a non-optional value type yields an optional of that value type, and access to an optional through forced unwrapping yields its wrapped type. Collection size and emptiness queries on arrays, dictionaries, sets and strings yield integer and Boolean types respectively.

- For arrays with a resolved element type, first-element and last-element queries yield an optional element, and sorted and reversed copies retain the array element type. Dictionary key and value collections are arrays of the key and value types respectively. Membership queries on arrays, sets and strings, string prefix and suffix checks, and set subset, superset and disjointness checks have Boolean results. Uppercase and lowercase string conversions have string results.

- Calling a source-declared structure or class by its type name with arguments compatible with its initializer produces that named type as the call result. Trailing defaulted initializer parameters may be omitted.

### FP-11: Declaration and assignment checks

- Assigning again to an initialized constant is diagnosed as forbidden mutation. Assigning a non-literal value to an explicitly typed variable is diagnosed as a type mismatch when the two types are distinct, fully resolved primitive types, or unrelated source-declared nominal types, or when a superclass value is assigned to a variable of its directly declared subclass type. Assigning a subclass instance to a variable of its directly declared superclass type is accepted, as is assigning a value to an optional variable whose wrapped type equals that value’s type.

- An instance stored property declared directly in an extension is diagnosed as an invalid extension member. Computed properties, static stored properties and local variables inside extension methods are accepted without that diagnostic.

- Two properties with the same name and the same instance-or-static role in one type are diagnosed as a redefinition. Two same-named class declarations in one scope are also diagnosed as a redefinition. A property and a method may share a base name, and an instance property and static property may share a name.

- Inheriting from a final class is diagnosed as forbidden inheritance.

- A public function whose result exposes a private or file-private type is diagnosed as an access-level violation. A public type declaring conformance to a private protocol is diagnosed as an access-level violation, while an internal type may declare that conformance.

- A declaration whose initializer directly refers to itself without an established value is diagnosed as a circular reference.

- Nil coalescing on a known non-optional left operand is diagnosed as invalid; with an optional left operand and a compatible non-optional alternative, its result has the wrapped type.

### FP-12: Generics and protocol requirements

- Generic declarations retain their type parameters. Conformance, superclass and same-type requirements written in a trailing where clause remain inspectable in type information. In such a clause, a conformance-style constraint naming a structure, enumeration or primitive value type instead of a class or protocol is diagnosed as invalid; constraints naming a declared class or protocol are accepted.

- When a generic function declares its protocol constraints in a trailing where clause, an argument whose concrete type or declared generic constraints do not meet a required conformance is diagnosed as a constraint violation; a generic argument already carrying that protocol constraint from a where clause satisfies it.

- A protocol's requirements include those inherited from its parent protocols. A type declaring conformance to a source-defined protocol is diagnosed as nonconforming when a required method or property has no implementation in the type, its extensions, inherited members or protocol-extension defaults. For ordinary non-generic method requirements with concrete types implemented directly in the conforming type, a mismatch in return type, parameter count, parameter type or external argument label is diagnosed as an incompatible implementation; changing only a parameter's local name does not invalidate a match.

- Protocol associated-type names are available within that protocol's member requirements. An associated type declared without a default type has, in its declaration and in those requirements, the generic-parameter type named by that associated type. Declared associated-type aliases and conditional conformance requirements remain inspectable. Within a constrained extension, a generic parameter's declared protocol constraint satisfies uses requiring that same conformance.

### FP-13: Concurrency diagnostics

- A suspension expression inside an ordinary synchronous function or at top level is diagnosed as requiring an asynchronous context. It is accepted inside an asynchronous function. An accepted suspension expression retains the type of its operand. A closure containing a suspension expression is accepted as an asynchronous closure context even without an explicit asynchronous annotation.

- Access to an actor-isolated member from outside its actor, without awaiting that access, is diagnosed as an isolation violation. A main-actor member accessed from a non-main-actor synchronous function likewise produces an isolation diagnostic. Awaited access in an asynchronous function, access from the same main-actor context, and access to a member explicitly declared nonisolated do not produce those isolation diagnostics.

- A sendable closure capturing an instance of a source-defined class with no sendable conformance is diagnosed as capturing a non-sendable value. Capturing a structure whose stored properties are all integers or strings is accepted. The sendable-capture restriction does not apply to a closure without the sendable annotation.

- A source-defined class explicitly declaring sendable conformance is diagnosed when it stores an instance of another source-defined, non-sendable class. An unresolved generic stored-property type alone does not produce that diagnostic.

### FP-14: Property wrapper analysis

- A property-wrapper declaration without a wrapped-value property is diagnosed as an invalid wrapper. A wrapped property retains the distinction between the wrapper and its exposed value. For an explicitly annotated wrapped property, the exposed value follows that annotation.

- When the applied wrapper declares a projected-value property with a concrete type, the wrapped property's projected reference resolves to that type; unrelated members and other wrappers do not supply the projection type. If the wrapper has no projected-value property, a projected reference does not acquire an inferred type from the wrapped value.

### FP-15: Result builder expressions

- For a function explicitly annotated with a declared result builder having a block-combining operation, an expression-only body is represented in the returned tree as an application of that operation to the body expressions in source order. When the builder declares an expression-conversion operation, each body expression is represented as its converted contribution; when it declares a final-result operation, the combined result is represented as that operation's argument.

- A trailing closure nested inside an expression in such a builder body also exposes a block-combination result for its own expression statements. An ordinary unannotated function retains its original statement body. A builder annotation without a declared block-combining operation does not produce a block-combination result.

### FP-16: Syntax tree export

- An analyzed tree can be exported as indented text, JSON or an S-expression, either to a caller-selected output stream or as returned text. Export preserves observable node categories, child order and nesting. Within source declarations, it also presents declared names, operators and literal payloads represented by the tree. Exported finite nonzero floating values differ from the represented values by at most one part in 100,000 relative to their absolute magnitude; zero remains zero. Integer, Boolean and string payloads retain their values. The JSON form is parseable JSON for valid UTF-8 source containing finite numeric literals, including source strings containing quotation marks, backslashes and control characters.

- Exporting a result leaves its source, tree and diagnostics unchanged. A result with recoverable source errors can still be exported, including an empty source-file tree. A returned-text export request without a result reports absence rather than producing a tree.

### FP-17: Project discovery and dependency order

- On a POSIX host with filesystem access, opening a directory recursively discovers Xcode and SwiftPM targets and their Swift source files. Xcode discovery recognizes both synchronized-folder targets and explicit source-build-phase membership. SwiftPM discovery recognizes ordinary, executable and test targets with literal names and conventional source roots. SwiftPM targets and Xcode targets using explicit source-build-phase membership are omitted when they have no discovered Swift source.

- Discovery exposes each module's name, target kind, source root and source-file membership. Directories named .build, build, DerivedData, .git, Pods or Carthage are excluded from ordinary project discovery and recursive source-file membership. Directory symbolic links do not multiply discovered modules or source files. A directory with no recognized project yields an empty project, and queries outside the discovered ranges report absence.

- Actual source imports naming another discovered module create project dependency relationships; other actual imports are reported as distinct external module names. Declaration-specific and attributed imports identify the imported module, while comment and string contents do not create relationships. For an acyclic graph and a destination large enough to hold every module, dependency ordering returns every module after its dependencies. With cycles, every module still appears once, without a dependency-order guarantee within a cycle. A smaller destination receives no more than its capacity, and the returned count is the number of module entries written.

- For a project with one explicitly declared SwiftPM executable target, callers can identify that target as the project entry. A project consisting only of library and test targets has no executable entry. Literal relative local-package dependencies, whether or not the dependency also states a package name, also contribute their source-bearing targets, without repeatedly adding a package reached more than once.

- When a package has no discovered explicitly declared source-bearing targets, its source layout determines the targets. Direct Swift files in a conventional source root produce one target named after the package; that target also contains Swift files in its subdirectories, which do not become separate targets. Without direct Swift files, each immediate source-bearing subdirectory becomes a target named after that directory. Test-root subdirectories similarly become test targets. If these layouts produce no targets, a source-bearing directory named after the package directly beneath the package root supplies a single ordinary target.

### FP-18: Vendored and Objective-C type surfaces

- Given a discovered project and a destination vocabulary, callers can harvest type names from bundled Apple cross-platform frameworks' Objective-C headers. Direct class declarations, forward class declarations, protocol declarations, simple type aliases and Apple ordinary-enumeration, closed-enumeration and option-set declarations contribute names under the containing framework's module. Declaration-like text in comments and strings does not contribute names.

- CocoaPods dependency source, Carthage checked-out source and Carthage prebuilt frameworks can contribute their public Swift types and Objective-C header type names to a vocabulary under their dependency or framework names. Swift source, textual Swift module interfaces and Objective-C headers are supported inputs. Harvesting preserves the discovered project source-file membership.

- A project's own Objective-C headers within a discovered module's source root, for SwiftPM and Xcode modules alike, can contribute type names under their containing project modules. Missing dependency or header directories add no types; repeated harvesting does not duplicate names within a module.

### FP-19: Project-wide resolved analysis

- Callers can analyze a discovered project's selected module containing readable source files and obtain whole-module results. An invalid module selection is refused. If a discovered file becomes unreadable while other source files remain readable, project analysis identifies the unreadable file and continues with the readable files.

- With a shared vocabulary and modules analyzed in dependency order, each analyzed module publishes its public type surface, and subsequent modules resolve imported types from that surface. A separately attached SDK vocabulary applies the supplementary SDK-name rule to these analyses.

- When an analyzed module explicitly re-exports a previously published module, its downstream importers also see the re-exported type names. Re-export chains preserve that visibility. Re-export-like text in comments or strings has no effect.

- A testable import of a discovered project module gives the importing analysis access to that module's internal top-level type declarations as well as its public ones. Private and file-private declarations do not themselves grant that additional visibility. Analyzing that importer does not leave newly exposed internal type names available to a later ordinary importer.
