# Velnora Full PRD

Velnora provides static type checking for Python projects, editor assistance through a language server, and direct analysis queries through the Velnora Type Server.

### FP-01: Project configuration and analysis scope

- A user can analyze explicitly selected Python source files, type stub files, or directories, or analyze the project discovered from the working directory. Explicit command-line file selections replace configured inclusion selections while preserving other project settings. With no inclusion selection, the project root is the inclusion root. With no discovered configuration, the working directory is the command-line project root.

- Project settings can come from a JSON configuration or the product section of a TOML project configuration. For command-line discovery without an explicitly selected configuration, the nearest JSON configuration in the working directory or its ancestors wins; only if none exists is a TOML project configuration sought in those directories. A TOML project file without product settings does not prevent discovery of applicable settings in ancestor directories. The directory containing the discovered configuration becomes the project root. An explicitly selected configuration file is used directly; selecting a configuration directory searches that directory. A selected configuration that cannot be read or parsed produces a configuration failure. JSON configurations accept comments and trailing commas.

- A project can inherit settings from another configuration, including through multiple inheritance levels. Settings explicitly supplied by a derived configuration replace the corresponding top-level settings of its base. Relative paths are interpreted relative to the configuration that supplies them.

- Inclusion and exclusion selections support literal relative paths and wildcards. A single-character wildcard matches one character within a path component; a component wildcard matches zero or more characters within one component; a recursive directory wildcard matches zero or more directory levels. A selected directory includes Python source and type stub files beneath it. Exclusions win over inclusions for initial source selection. An excluded file remains available when imported by selected source files.

- By default, source selection excludes hidden directories, Python bytecode-cache directories, Node.js dependency directories, editable-install shadow directories, and automatically detected virtual environments. These exclusions remain effective when users add their own exclusions or explicitly include an automatically excluded directory. Disabling default exclusions removes these automatic exclusions while retaining user exclusions.

- Each source file uses the first configured execution environment whose root contains it, or the project defaults if none matches. An environment can override the Python version, target platform, additional import search paths, and diagnostic severities; its additional search paths replace the project list. Files imported across environment roots retain their own environment selection.

- Users can select a Python 3 target version and one of Windows, Darwin, Linux, iOS, Android, or All as the platform target. Version-dependent syntax is diagnosed against the Python language reference for that target version, and version- or platform-conditional type declarations use that target. Without an explicit version, an available selected Python interpreter supplies the version; without an available interpreter the target is Python 3.14. The platform defaults to the host platform. All leaves platform alternatives available rather than selecting one platform branch.

- Configured boolean or string constants determine the reachable alternatives of conditions that test those constants, including qualified references to them. Selecting a different constant value changes which guarded definitions and imports contribute to analysis.

### FP-02: Diagnostics and reporting controls

- Analysis identifies malformed Python syntax and invalid uses of Python scopes, including unresolved names and access to local names before assignment, under the effective diagnostic controls. Each reported issue identifies the affected file and source range and explains the kind of problem. A source diagnostic does not prevent reporting independent issues in other selected files.

- The checking modes are off, basic, standard, and strict; standard is the default for command-line and language-server analysis. Off suppresses assignment, call, operator, and override type violations but retains syntax errors and warnings for unresolved names, unresolved imports, and invalid annotation forms. Basic, standard, and strict treat the type violations specified below as errors unless a requirement assigns another default or a diagnostic override applies.

- Standard additionally checks incompatible method and variable overrides, overlapping overloads, nonstandard function-member access, and possibly unbound variables; basic leaves these checks disabled. Strict additionally reports missing parameter annotations and generic arguments, unknown types of variables, members, parameters, anonymous-function parameters and results, and arguments, untyped decorators and base classes, unused imports, unused private classes and functions, unused local variables, unnecessary casts, and use of deprecated declarations as errors. Variables whose names begin with an underscore are exempt from unused-variable reporting; method receivers are exempt from missing-parameter-annotation reporting.

- Users can independently suppress a diagnostic category or assign it information, warning, or error severity. These controls apply to assignment, argument, return, member-access, call, indexing, operator, annotation, generic-argument, override, optional-value, missing-import, missing-source, missing-stub, unknown-type, unused-symbol, deprecation, unreachable-code, nonexhaustive-pattern, and unnecessary-suppression diagnostics. Syntax errors remain errors. Explicit project category overrides take precedence over project checking-mode defaults, including strict defaults. An execution environment's category overrides take precedence over corresponding project category overrides.

- File-level controls can select basic, standard, or strict checking and override individual diagnostic categories. A file-level basic or standard selection resets that file to that mode's defaults rather than retaining project category overrides. A project can designate included paths for strict checking. Strict file or path selection enables strict checks and raises severities to at least their strict defaults while preserving an explicitly configured missing-implementation-source severity. Individual controls in the file then override its effective settings.

- Line-level suppression can suppress all diagnostics on the annotated line or only specified product-specific diagnostic categories. General Python type-ignore suppression is enabled by default and can be disabled without disabling product-specific suppression. Unnecessary-suppression reporting is disabled by default; when enabled, a suppression that removes no diagnostic is itself reported. Ignored file paths suppress diagnostics from those files without removing their type information from imports.

- A command-line analysis reports diagnostic totals and the number of initially selected source and stub files after exclusions; files loaded only to supply imported type information do not increase that file count. In machine-readable reports, severity totals count diagnostics before minimum-severity display filtering. Analysis distinguishes a clean result from one containing errors. Warnings alone do not make the ordinary command fail; users can request that warnings also cause failure. A minimum severity selection can omit information diagnostics or omit both information and warning diagnostics from the displayed diagnostics.

- Users can receive the analysis report in human-readable or machine-readable form, with diagnostic locations, severities, explanations, and applicable diagnostic categories preserved. Invalid command-line options produce a usage failure distinct from configuration failure and source-analysis errors. Import dependency reporting identifies which analyzed modules import which other modules; verbose import reporting identifies the effective search locations.

### FP-03: Import resolution and library type information

- Relative imports resolve from the importing file's package context. Absolute imports prefer custom stubs, then standard-library typeshed stubs, then the execution environment's workspace root and additional search locations, then installed packages, then third-party typeshed stubs. Additional search locations retain user-specified order. Without configured execution environments, automatic source-directory discovery is enabled by default and adds the directory named src at the project root only when that directory exists and has no package initializer. For command-line analysis, an explicitly configured additional-search-path list replaces automatic discovery, including when the list is empty.

- For a package available at an installed-package search location, a stub distribution takes priority over inline stubs, which take priority over inline annotated source. Using the importing source, the available package files, and their declared typing markers, Velnora recognizes typed and partial-stub packages as defined by PEP 561, including filling missing portions of partial stub packages from the corresponding package. Within a resolved module location, an adjacent type stub takes precedence over Python implementation source.

- Python standard-library type information is available from bundled typeshed without installing those Python modules in the project. A user-selected typeshed replaces the bundled type information. Custom project stubs can supply or override library interfaces. Library source is used for type information in the absence of stubs by default; disabling this behavior leaves untyped library exports unknown rather than inferring their implementation types.

- A named virtual environment supplies installed-package search locations in preference to a selected Python interpreter; absent either, the default Python environment is used. Imports resolvable entirely through project files and stubs do not require an interpreter. Path-based editable installations are usable, but import hooks that require executing package code do not provide static module locations.

- Additional local filesystem search paths can contain the directory wildcards used for source selection. Each wildcard expands in place to matching directories; files and unmatched patterns contribute no search location. For search paths composed entirely of ASCII characters, matching directories are ordered by ascending, case-sensitive character code. Literal duplicates retain their first position, literal entries take precedence over duplicate wildcard matches, and earlier wildcard entries take precedence over later wildcard duplicates. Empty or whitespace-only entries are ignored. Symbolic-link spellings remain distinct search locations, and cycles do not cause unending expansion.

- Imports support regular packages, namespace packages, submodules, explicit imported aliases, wildcard exports, and declared re-exports. A statically declared export list determines wildcard-visible names. A module alias and its original module expose the same declared members. If normal absolute-import search fails, a sibling module or a module in an ancestor below the workspace root can satisfy the import.

- A missing module is distinguishable from a module with type stubs but no implementation source, and from an available untyped module without stubs. Unresolved imports are errors in basic, standard, and strict modes; missing implementation source is a warning in all modes. Missing-stub diagnostics default to disabled outside strict and to errors in strict. Importing a module does not execute the imported application code.

### FP-04: Expression typing and assignment compatibility

- Given Python source and its annotations, Velnora checks assignment compatibility using PEP 484 type hints and PEP 526 variable annotations. Compatible assignments are accepted; incompatible values and incompatible redeclarations of an annotated variable are diagnosed. Union destinations accept a value belonging to an allowed alternative. Explicitly dynamic types permit operations without requiring a statically known concrete type; unknown types remain distinguishable from explicitly dynamic annotations. Mutable byte arrays and memory views are not accepted as immutable byte-string values solely by legacy byte promotion unless the user enables that compatibility behavior.

- For an unannotated binding assigned a known expression, its type reflects that expression; bindings assigned different types on different reachable paths can have a union of those types. Iteration and comprehensions expose the iterable's element type. Destructuring checks element counts for fixed-length inputs and gives each target its corresponding element type. When reachable alternatives initialize a list or dictionary with empty and nonempty forms, the empty form does not introduce unknown components into otherwise known inferred component types.

- An annotated assignment or typed call argument supplies an expected type for an otherwise ambiguous collection expression. Compatible elements use that context, while incompatible elements are diagnosed. Without context, a homogeneous list, set, or dictionary retains its known element, key, and value types with ordinary literal values broadened to their value types; an empty collection leaves unspecified component types unknown.

- Strict collection inference independently controls lists, sets, and dictionaries. When enabled, heterogeneous components retain the union of their element, key, or value types. When disabled, heterogeneous list and set elements are unknown, and heterogeneous dictionary keys and values are unknown independently. These controls are disabled in off, basic, and standard modes and enabled in strict mode unless explicitly overridden.

- A tuple expression without an expected type retains its fixed length and individual element types, including literal values. Nesting such a tuple within another tuple, list, set, or dictionary broadens its literal elements to their ordinary value types. Literal annotations constrain accepted values as specified by PEP 586, using the annotated source and the supplied literal values. Generic annotations on built-in collections follow PEP 585 and union annotations follow PEP 604 for the supplied annotations and assigned expressions.

- Attribute access, indexing, slicing, arithmetic, comparisons, iteration, context management, and awaiting use the operand types' declared operations and their declared result types. These operations use the corresponding special-method contracts in the Python language reference for the selected target version, with the source operands and declared operations as inputs. An absent operation or incompatible operand is diagnosed. Operations on an optional value that are invalid for the null alternative are diagnosed unless the value has been narrowed to a compatible type.

- Type aliases, including explicitly declared aliases under PEP 613 and type-alias declarations under PEP 695, stand for their declared target types when checking the supplied annotated source. Recursive aliases support finite nested values satisfying the recursive definition. Quoted forward annotations and postponed annotations can refer to declarations that occur later; unresolved references or expressions that cannot denote types are diagnosed.

- A source-level type-revelation request reports the inferred type at that expression, and a source-level type assertion diagnoses a mismatch between the inferred type and the asserted type. Under PEP 675, arbitrary-literal-string annotations distinguish strings whose contents originate entirely in literals from general runtime strings, using the source expressions and their annotations.

- Annotations for values that represent type expressions follow PEP 747, using the supplied type-form annotation and assigned type expression. Valid represented type forms are accepted; values incompatible with that annotation are diagnosed.

### FP-05: Functions, calls, and overloads

- Calls validate positional, keyword, positional-only, keyword-only, defaulted, and variadic arguments against the callable declaration. Missing required arguments, repeated bindings, unexpected keywords, excess arguments, and incompatible argument types are diagnosed. Known tuple and dictionary argument unpacking contribute their known arguments.

- Return statements must satisfy a declared result type, and a reachable implicit null return must also be compatible. Without a result annotation, the result includes the types of reachable returned values and an implicit null value when execution can fall through. A function with no returning path has a nonreturning result, except that an abstract method body does not acquire this result solely because its placeholder body raises an exception.

- Unannotated functions are analyzed by default, and users can skip their body type analysis. An unannotated parameter can obtain its type from a default value; a null default leaves both null and an unknown component. By default, a null default value for an explicitly annotated parameter requires the annotation to allow null; users can enable legacy implicit optionality for this case.

- For a function whose parameters are all unannotated and whose return expression directly uses them, a call supplies argument types for the inferred result. Anonymous functions use a supplied expected callable signature for their parameter types. An ordinary function parameter without an annotation or default remains unknown outside a contextually typed anonymous function.

- Overloaded declarations expose the applicable result for the supplied argument types and argument bindings. A unique compatible overload determines the result; for an ordinary call with several compatible overloads, declaration order selects the first, except for the directly dynamic or unknown ambiguity rule and retained alternatives described below; an unpacked positional argument matching a variadic positional parameter takes precedence. A call matching no overload is diagnosed.

- When an argument is a union and no overload accepts it as a whole, successful overload matches for its alternatives contribute a union of results. Union-argument calls support up to 64 combinations of alternatives. Where a directly dynamic or unknown argument makes several overloads ambiguous, the result is the broadest matching declared return type if one of those return types includes every other matching return; otherwise the result is unknown.

- Overload declarations are checked for compatibility with their implementation's accepted arguments and result. With overlap checking enabled, overlapping overloads that promise incompatible results are diagnosed. An implementation is required for overloaded functions in implementation source, but not in type stubs.

- Generators expose the types of values they yield, accept through resumption, and return, as given by their annotations or inferred yield and return expressions. Asynchronous functions produce awaitable results carrying their declared or inferred result type; asynchronous generators expose their yielded element type. Incompatible yielded, sent, returned, or awaited values are diagnosed.

- Applying a typed decorator makes the decorated declaration expose the decorator's declared result type.

### FP-06: Classes, inheritance, and object contracts

- Class instances expose declared and inherited members with their types. Instance, class, and static methods use their corresponding binding behavior when accessed through a class or instance. Constructor calls validate the arguments accepted by the class's construction declarations and produce the corresponding instance type; incompatible arguments are diagnosed. When the selected construction overload declares its receiver as an explicit specialization of the class, that specialization determines the constructed instance type.

- Property reads use the getter's return type and writes use the setter's accepted type. Writing a read-only property, accessing an absent member, or assigning an incompatible member value is diagnosed. Descriptor declarations determine the type observed through the owning class or instance.

- Class-only, regular class, and instance-only variables are distinguished using their declarations. Class-only declarations follow PEP 526 for the supplied annotated class body.

- With override checks enabled, a derived method must accept the calls permitted by the base declaration and return a compatible result; mutable variable overrides must preserve the base variable's type. Incompatible overrides are diagnosed. Multiple inheritance exposes members according to the base-class precedence defined by the Python 3 language reference for the selected target version, using the supplied ordered bases and their declarations.

- Abstract members must be implemented before a class can be instantiated. Instantiating an abstract class or protocol is diagnosed. Final declarations follow PEP 591 using the supplied declarations and assignments. Explicit override declarations under PEP 698 are diagnosed when no corresponding base member exists.

- Self-referential result and receiver annotations follow PEP 673 for the supplied class hierarchy and receiver type. Without an explicit receiver annotation, instance and class receivers likewise retain their containing class relationship.

- For an omitted method parameter annotation, a non-overloaded base method with the same parameter count and names supplies its declared parameter type before default-based inference. The base return annotation does not replace inference of the derived method's result.

### FP-07: Generic specialization and type relationships

- Generic specialization extends ordinary class and callable checking: generic classes, functions, and aliases support explicit type arguments and inference from supplied argument and expected-result types. For the supplied declarations, specialization and variance follow PEP 484 and PEP 695. Wrong type-argument counts and violations of declared upper bounds or constraints are diagnosed.

- Repeated occurrences of a constrained type parameter must select a consistent declared constraint throughout a call. A generic implementation whose result does not preserve the declared relationship between input and output types is diagnosed. Generic inheritance retains the substitutions declared by each base, rather than replacing specialized members with unconstrained types.

- Callable parameter specifications and concatenated leading parameters preserve a wrapped callable's accepted arguments and result, following PEP 612 for the supplied callable annotations and wrapper declarations.

- Variadic type parameters retain the ordered types of tuple elements and variadic generic arguments, following PEP 646 for the supplied annotations and tuple or generic arguments. Incompatible pack lengths or element relationships are diagnosed when their lengths and types are statically known.

- Omitted type arguments use declared type-parameter defaults under PEP 696, using the supplied parameter declarations and earlier argument substitutions. An omitted argument with no default remains gradual rather than acquiring an unrelated concrete type. Invalid default ordering and defaults inconsistent with their bound or constraints are diagnosed.

### FP-08: Retained ambiguous overload alternatives

- A positional call to a directly named function declared in the same module with two overloads retains their distinct fully known return alternatives when its sole argument is an enclosing-function parameter whose nested invariant generic arguments contain explicitly dynamic types, and replacing those dynamic components with the overloads' concrete parameter substitutions makes multiple overloads applicable. Both overloads must declare one required, nonvariadic positional parameter with a fully specialized annotation, a declared result, and no decorators other than their overload markers. The corresponding argument and parameter types must use the same nominal classes and invariant generic structure; return types must be fully specialized nominal instance types, with no dynamic, unknown, union, literal, or unresolved type-parameter components. The result is assigned to a local name in a straight-line function body containing one such producing call. That value and its aliases are used only in unannotated name-to-name aliases, annotated local assignments, direct member calls, inline member-call chains, and source-level type inspection of local names within the same body.

- Unannotated local aliases retain the complete alternatives. An annotated assignment or member call is accepted when at least one complete alternative makes that entire operation valid. Different operations may use different alternatives. A single operation cannot combine partial successes from different alternatives: a member call whose arguments fit only by mixing alternatives is diagnosed. Annotated local assignments from member access or inline member-call chains expose the results of their successful alternatives; a member absent from every alternative is diagnosed.

- The same retention applies to explicitly specialized instance-method overloads called on an enclosing-function parameter, including zero-argument calls. The receiver and the overloads' declared receiver types must share the same invariant nominal class structure; a sole explicit argument must be a positional reference to an enclosing-function parameter. Inline member-call chains and direct source-level type inspection of these method results retain the alternatives. Constructors, class methods, static methods, and inherited receiver adaptation retain ordinary overload behavior.

- Type inspection of an assigned result or alias by its name distinguishes retained alternatives from an ordinary union, a single selected result, and a dynamic or unknown type. This capability handles up to two levels of invariant generic nesting and a straight-line caller containing up to eight local assignment, member-call, or type-inspection statements. A fully concrete argument retains ordinary overload selection. Returning the ambiguous value, storing it in a container or attribute, capturing it in a nested function, or merging different reaching assignments across branches retains ordinary overload behavior throughout the affected local uses. Source-level inspection of member-call expressions rooted in an assigned result or alias is outside this retention capability.

### FP-09: Structural interfaces and declarative data types

- Structural interfaces follow PEP 544 for the supplied protocol members and candidate type declarations: candidates need not inherit the protocol but must supply compatible required members. Missing members, incompatible member types, and incompatible callable signatures are diagnosed, including when requirements are inherited, generic, or recursively refer to the interface.

- Callable values can satisfy a structural callback interface through their call signatures, but a function does not thereby acquire unrelated attributes or collection operations. Functions, overloaded functions, and bound methods satisfy a non-callable structural requirement only when their actual declared capabilities supply the required members.

- Typed dictionaries check declared key names and value types under PEP 589, required and optional keys under PEP 655, read-only items under PEP 705, and declared extra-item types under PEP 728, using the supplied dictionary declarations and constructed, indexed, assigned, or deleted items. Missing required keys, invalid value types, forbidden extra keys, and writes to read-only items are diagnosed. Reading an optional key without established presence produces an optional-key diagnostic. Typed keyword-argument dictionaries extend ordinary call binding under PEP 692, using the supplied callable and dictionary annotations to validate required keywords, permitted names, and their value types.

- Data classes expose constructors and fields derived from their annotated fields, inherited fields, defaults, and field options under PEP 557. Classes using declared data-class transforms follow PEP 681 for those supplied declarations and options. Constructor argument mismatches, invalid field-default ordering, and forbidden writes to frozen fields are diagnosed.

- Named tuples follow the Python standard-library reference for the selected target version, using the supplied ordered field declarations, annotations, and defaults. They expose a fixed ordered set of typed fields through construction, attribute access, and indexing; incompatible constructor arguments and writes to immutable fields are diagnosed. Enumerations follow PEP 435 for the supplied enumeration and member declarations, distinguish members as values of their enumeration and retain individual member identity in literal typing and branch discrimination.

- Annotated metadata does not replace the underlying annotated type when checking assignment compatibility, as specified by PEP 593 for the supplied annotation and assigned value. Explicit nominal aliases follow PEP 484 for the supplied nominal declaration and assigned value. With deprecation reporting enabled, use of a declaration marked deprecated under PEP 702 is diagnosed.

### FP-10: Flow-sensitive types and reachability

- A compatible assignment narrows a binding to the assigned value's type at subsequent uses. Local and module bindings assigned integer, boolean, or string literals retain the literal value in their narrowed type at subsequent uses within that scope. Conditions that test null identity, runtime instance or subclass membership, literal equality, discriminating literal fields, or tuple length narrow the remaining alternatives where the test establishes them. Negated conditions reverse the branches, and branch joins retain the alternatives that can still reach the use.

- Truth tests remove alternatives that are always false from the true branch and alternatives that are always true from the false branch. A type that can have both true and false values remains possible on both branches. Assertions and early exits retain the narrowing established on the path that continues.

- User-defined guards follow PEP 647 and PEP 742 for the supplied guard return annotation, guarded argument, and surrounding condition. Invalid guard annotations are diagnosed.

- A local boolean alias of a truth test, null-identity test, or runtime instance or subclass test on a simple local name retains its narrowing when both the alias and guarded local name are assigned only once in their scope. Narrowing of a captured local remains available in an inner function when no later path or outer-scope reassignment can modify that local.

- Structural pattern matching narrows the subject and capture types from the supplied subject type, cases, and guard expressions, following the matching semantics in the Python 3.10 language reference. Class-pattern positional captures use the pattern class's declared positional matching fields. With exhaustiveness diagnostics enabled, a match that leaves a known subject alternative uncovered is diagnosed; strict mode enables this diagnostic by default.

- When every branch of a conditional assigns a local before its use, the use is bound. A local unassigned on every incoming path is diagnosed; a local assigned on only some paths is diagnosed when possibly-unbound checking is enabled. An exhaustive sequence of tests over an annotated local union or enumeration can establish that a following unhandled alternative is unreachable.

- A literal-key membership guard on a typed dictionary permits a subsequent read of that same key within the guarded path. Reassigning the dictionary or key, or deleting the checked item before the read, removes the corresponding presence guarantee.

- Version and platform comparisons and configured constants can make branches statically unreachable without producing unreachable-code diagnostics. When unreachable-code diagnostics are enabled, structurally unreachable statements and statements excluded by type narrowing are reported; this diagnostic is disabled by default. Type-derived editor reachability hints are disabled by default in off mode and enabled by default in basic, standard, and strict modes. They can be disabled independently without suppressing ordinary errors, and the command-line report does not emit editor-only hints.

### FP-11: Live workspace analysis

- Command-line watch mode stays available after an analysis and reports revised diagnostics when selected source files or their imported dependencies within the configured watched source locations change. Correcting an error removes the obsolete diagnostic; introducing an error makes the new diagnostic observable.

- The language server accepts opened Python documents and subsequent text changes and reports diagnostics for their current unsaved contents. Closing a document returns subsequent analysis to the saved file when one exists. An unsaved new Python document can receive type information and diagnostics without first being written to disk.

- The editor analysis scope can be open documents only or the configured workspace and defaults to open documents only. Open-document scope limits published file diagnostics to open files while retaining imported information needed to analyze them. Workspace scope includes selected closed files. Separate workspace roots retain their applicable configurations.

- Changes to an imported declaration affect dependent diagnostics and type information. Saved backing-file changes also update dependents when the imported file and its importers use different symbolic-link spellings of the same file. Project configuration changes update the affected workspace's analysis. Restarting analysis makes newly installed libraries or stubs available without restarting the editor.

- Editor language assistance can be disabled while type-checking diagnostics remain available. Disabling tagged editor hints suppresses the special unreachable, unused, and deprecated visual annotations while leaving ordinary diagnostic severities effective.

### FP-12: Type information and completion assistance

- Hovering over a resolved symbol provides its inferred or declared type and available declaration documentation. Imported symbols and inherited members retain available documentation from source or stubs. An unresolved location does not produce information for an unrelated symbol.

- Completion suggestions reflect the cursor's syntactic context and visible types: visible names and keywords in code, declared members after attribute access, available modules in imports, and declared literal alternatives or typed-dictionary keys in a corresponding expected-value context. Inherited members and imported aliases remain discoverable.

- Auto-import completion can offer accessible symbols outside the current scope and supplies the import edit needed to use the accepted suggestion. Existing compatible imports are reused rather than duplicated. Auto-import completion is enabled by default. Disabling it removes these suggestions while retaining ordinary in-scope completion.

- Signature assistance within a call presents available callable signatures and identifies the parameter corresponding to the cursor's argument, including keyword, positional-only, keyword-only, and overloaded calls. Available parameter documentation accompanies the signature. Locations outside a call do not receive an unrelated call signature.

### FP-13: Symbol navigation and discovery

- Definition navigation from a resolved name, member, parameter, or import identifies its declaration location. Type-definition navigation identifies the declaration of its resulting class type. Where both an implementation and stub declaration are available, clients can request source-oriented or stub-oriented definition results. An unresolved target yields no unrelated destination.

- Reference discovery identifies declarations and uses belonging to the selected symbol across project files, imports, and quoted annotations. A renamed import can form a separate local binding: selecting that binding locates its declaration and uses, while selecting the exported declaration need not include uses of the renamed binding. Discovery distinguishes unrelated symbols that share a spelling. Document highlighting marks the selected symbol's occurrences within the current document.

- Document symbol discovery exposes named declarations and their containment within a Python document. Parameters named self or cls are omitted from document symbol discovery. For a nonempty ASCII name query, workspace symbol search returns project declarations whose names contain the query characters in order, allowing intervening characters and ignoring case, with locations that allow navigation. An empty query returns no symbols. Imported aliases do not introduce additional workspace declarations.

- Call hierarchy discovery identifies incoming call sites using the selected callable name and outgoing call sites within its body, with their source locations. Incoming calls through a renamed import are discoverable by selecting that local alias. Outgoing calls through a resolved function alias identify the aliased declaration. A location that does not denote a callable has no callable hierarchy target.

### FP-14: Symbol rename

- Renaming a project symbol to a supplied valid Python identifier produces edits for its declaration and resolved references across the project, including imports and quoted type references. The edits preserve unrelated symbols with the same spelling. Renaming through an imported reference targets the corresponding project declaration rather than only changing that occurrence.

- Rename preserves the relationship between corresponding project implementation and stub declarations when both are present. A symbol defined in an external library is not rewritten by project rename, and a position without a renameable symbol produces no rename edits.

### FP-15: Import organization

- In a project with one Python target environment, import organization produces edits that order module-level imports by standard-library, third-party, and local groups, then alphabetically within each group, using the supplied file and its resolved import classifications. Names imported together from one module are alphabetized as well. Nested imports are outside this operation's scope.

- Organization retains imported names and aliases and leaves non-import statements intact. A document with no applicable imports produces no edits. Users can disable import organization independently of the remaining language assistance.

### FP-16: Draft type stub generation

- A user can request draft type stubs for a resolvable Python module or package through command-line generation or the editor's missing-stub action. The result contains declarations for available classes, functions, class-level members, and annotations with implementation bodies omitted, so the generated artifacts can provide type information for later analysis. Attributes declared only inside an initializer body are outside the retained member declarations.

- Generation uses the effective project import environment and writes drafts to the configured destination, or to the conventional draft directory beneath the project root when no destination is supplied. A top-level single-module request generates that module; a package request includes its submodules. A nested-target request covers the topmost concrete containing package and its descendants, including siblings within that package, while excluding unrelated top-level packages.

- Generated drafts retain declared signatures and annotations. Imports unused by the generated declarations are omitted from ordinary modules, while package initializers retain imports that may be re-exports. Exception-handling statements are omitted from the draft.

- An unresolved generation target and an unwritable destination each cause a fatal generation failure with an explanation. These conditions use the same outward failure form and neither is reported as successful generation. Missing-stub editor actions are offered for the corresponding missing-stub diagnostic rather than for unrelated source errors.

### FP-17: Published package type completeness

- A library author can analyze an installed package declared typed under PEP 561 and obtain a report of its public type surface. Package discovery for completeness verification uses the process's default Python environment, independently of an explicitly selected analysis interpreter or project import settings. Modules whose names begin with an underscore, and their descendants, are private. Symbols whose names begin with an underscore are private except for Python special names delimited by double underscores. Imported symbols are private unless explicitly re-exported through a repeated alias, a relative module import, a wildcard import, or a declared export list. Names classified as private by their leading underscore remain excluded from completeness assessment even if an export list names them. Function-local declarations are private. Public modules and exported symbols contribute to the report; private modules and private declarations do not. A package that cannot be resolved or lacks its required typing marker produces an unsuccessful completeness verification.

- Public functions require known input and result types; public classes require known visible members and specialized generic bases; aliases require known target types; variables require known declared types. Except for the obvious-type exemptions, function results require explicit annotations for completeness. Missing information and types that are only partially known or ambiguously inferred are identified by the affected symbol. Inherited members overridden by the public class are assessed through their visible overrides.

- Obvious types do not require redundant annotations: simple literal assignments, single simple assignments from an unambiguously known name, enumeration members, implicit method receivers, and initializer null results do not count as unknown solely because an annotation is absent. Module metadata named `__all__`, `__author__`, `__copyright__`, `__email__`, `__license__`, `__title__`, `__uri__`, or `__version__`, and class metadata named `__class__`, `__dict__`, `__doc__`, `__module__`, `__qualname__`, `__slots__`, `__all__`, or `__weakref__`, are excluded from the assessment: they are neither reported as symbols nor counted. A mutable collection inferred from its contents without an annotation remains ambiguous for the published variable. An unannotated override of an inherited variable remains ambiguous when its inferred type differs from the inherited declared type.

- The completeness score is the percentage of exported symbols whose types are fully known, counting each reported exported symbol once, with an empty assessed surface assigned a zero score. Verification succeeds only for a score of one hundred percent; lower scores make verification unsuccessful. The report distinguishes fully known, ambiguous, and unknown types and identifies missing public function or class documentation and missing default-value information. Users can request expanded symbol details and a machine-readable report.

- Users can ignore incomplete types originating in external dependencies while retaining diagnostics for incomplete declarations owned by the selected package.

### FP-18: Direct Type Server queries

- A client can initialize the Velnora Type Server, discover its supported Type Server Protocol version, and query computed, declared, and contextual expected types for a supplied source expression or declaration. Results preserve meaningful distinctions between classes and instances, call signatures, generic arguments, unions, literals, dynamic types, unknown types, and retained ambiguous overload alternatives. An expression or declaration with no corresponding type returns no type result.

- Type Server clients can obtain an analysis snapshot identity and receive notification when that identity changes. Type and import queries tied to an obsolete snapshot are refused as stale analysis requests instead of returning results from an incompatible document state. Type information obtained for one snapshot is usable for queries against that snapshot.

- A Type Server client can resolve an absolute or relative import from a supplied source location to its module location and obtain the Python search locations for a supplied workspace location. Unresolved imports yield no module location. The selected project's version, platform, stubs, and installed or virtual library contents determine the returned type and import information.

### FP-19: Notebook analysis

- The Type Server accepts Jupyter notebooks with ordered Python code cells. Definitions from an earlier cell are available to later cells; later-cell definitions do not retroactively become available in earlier cells. Type queries and diagnostics refer to the corresponding cell documents.

- Editing, inserting, deleting, and reordering code cells updates the definitions and types visible in subsequent cells. Removing a defining cell removes that definition from later cells unless another preceding cell supplies it. After a notebook is closed, fresh queries of its unsaved cells no longer expose notebook-only definitions; an unavailable-document outcome is permitted, while independent open-document queries remain usable.

- A notebook within nested workspace roots uses the nearest containing workspace's analysis environment. Registered cells retain their association with their notebook even when their document identifiers do not resemble ordinary Python file paths.

### FP-20: Virtual document substitution

- A Type Server client can redirect a real file's analyzed contents to a supplied virtual document. Imports of the real file and queries involving its declarations then reflect the virtual contents, including when the real file is already open. The real file's saved contents need not be changed. Redirections of distinct real files operate independently.

- Removing a redirection restores analysis of the real file's contents. Adding or removing a redirection updates dependent types and invalidates the preceding analysis snapshot so clients can obtain results for the changed document state.
