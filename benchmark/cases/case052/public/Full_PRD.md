# Velnora Full PRD

Velnora converts and bundles JavaScript, TypeScript, JSX, CSS, and supporting assets for applications and libraries. It also provides build diagnostics, development rebuilds, and a local development server.

### FP-01: Diagnostics and configuration validation

- Refuse unknown operation options, unrecognized choices, malformed option values, and values of an inappropriate type as invalid configuration; identify the offending choice separately from errors in source content.

- Distinguish errors from warnings. Errors prevent successful completion; warnings alone permit output. Source diagnostics identify the offending source and position, and unresolved imports identify the requested dependency and its importer.

- Allow diagnostic visibility at verbose, debug, informational, warning, error-only, and silent levels, selected by the designations "verbose", "debug", "info", "warning", "error", and "silent", respectively. Each level includes more severe messages; silent suppresses all printed diagnostics. The default is informational for the command line, warning for JavaScript builds, and silent for JavaScript transformations and Go operations. Suppressing printed diagnostics does not turn a failed operation into a successful one or remove errors from programmatic results.

- Allow callers to change the severity or visibility of a diagnostic category. Promoting a warning category to an error makes an occurrence fail the operation; suppressing that category removes its warning from results.

- Allow a nonnegative limit on printed error and warning messages, with zero meaning unlimited, a command-line default of six, and unlimited messages by default in programmatic operations. When messages are omitted because of the limit, make the omitted-message distinction observable without discarding programmatic diagnostic records.

- Format caller-supplied diagnostics into readable messages while preserving their severity, supplied source context, and explanatory notes. A diagnostic with notes remains distinguishable from the same diagnostic without notes.

### FP-02: JavaScript transformation and compatibility

- Convert a supplied JavaScript source unit into JavaScript without requiring imported files to exist. Declarations, expressions, branching, loops, functions, closures, classes, and module statements are accepted. Preserve arithmetic results, control-flow decisions, property reads and writes, thrown values, and call and argument evaluation order for these constructs according to ECMA-262, 16th edition, using the supplied program and its runtime inputs in program execution order.

- Reject malformed JavaScript as a source syntax failure instead of returning successful transformed code.

- Accept language targets ES5, ES2015, ES2016, ES2017, ES2018, ES2019, ES2020, ES2021, ES2022, ES2023, ES2024, ES2025, ES2026, and ESNext. Their string designations are the corresponding lower-case names; "es6" is equivalent to "es2015". The default is ESNext. Also accept versioned targets for Chrome, Deno, Edge, Firefox, Hermes, Internet Explorer, iOS, Node.js, Opera, Rhino, and Safari, designated by "chrome", "deno", "edge", "firefox", "hermes", "ie", "ios", "node", "opera", "rhino", and "safari" immediately followed by a version number. Version numbers may contain one, two, or three dot-separated nonnegative decimal integer components. Multiple targets require compatibility with every selected environment; repeated versions of the same engine use the oldest requested version.

- For targets lacking the corresponding syntax, convert arrow functions, exponentiation, object rest and spread, optional chaining, nullish coalescing, logical assignment, asynchronous functions, public and private class fields, and class static blocks into compatible JavaScript while preserving their expression and evaluation effects. Caller declarations that a syntax feature is supported or unsupported override target-derived decisions for that feature.

- Refuse syntax requiring an unavailable conversion for the selected target, including block-scoped declarations or classes requested for ES5 and top-level asynchronous evaluation requested for an environment that cannot support it. Target selection does not supply missing runtime library APIs.

- Allow ESM, CommonJS, and IIFE output, selected by the designations "esm", "cjs", and "iife", respectively. Preserve the input module form when no output conversion is requested. ESM output exposes exports as module exports; CommonJS output exposes them to CommonJS consumers; IIFE output can expose exported values through a caller-selected global name, including a nested global name.

- Refuse top-level asynchronous evaluation when converting to CommonJS or IIFE output. ESM output retains top-level asynchronous evaluation when the selected target supports it.

- Single-source JavaScript conversion is also available in a WebAssembly-capable browser supplied with the matching WebAssembly resource, without a host filesystem or native executable. Calls made before browser initialization completes fail as initialization errors; unavailable or invalid resources do not produce successful transformations.

### FP-03: TypeScript transpilation and project configuration

- Convert TypeScript into JavaScript by removing type annotations, interfaces, type aliases, type-only imports and exports, ambient declarations, and other type-only content. Type inconsistencies that do not prevent parsing do not require a type-checking failure.

- Preserve the runtime effects of TypeScript enumerations, namespaces, parameter properties, import assignments, and exported assignments. An enumeration's first implicit numeric member starts at zero; subsequent implicit numeric members increment the preceding numeric value by one. Explicit member values are retained, numeric enumeration members support reverse lookup, and namespace values remain accessible through their namespace. Parameter properties assign constructor arguments to the corresponding instance properties.

- Support TypeScript legacy decorators when requested and JavaScript decorators otherwise. Within each decorated declaration, decorators apply in reverse of their written order. Legacy class decorators receive the class and may replace it; legacy member decorators receive the class or prototype, member identity, and a property description for methods and accessors; legacy parameter decorators additionally identify the parameter position. Legacy decorator metadata that would require type analysis is not generated.

- During file builds, discover the nearest enclosing TypeScript or JavaScript project configuration, preferring TypeScript configuration when both are in the same directory. Do not discover configuration files inside installed-package directories. Apply explicitly inherited configurations, allowing later bases to override earlier bases and the derived configuration to override its bases; a nearer configuration replaces an outer configuration unless it explicitly inherits it. An explicit project configuration replaces discovery; directly supplied configuration replaces discovered files. Refuse an explicit file configuration combined with directly supplied configuration as conflicting configuration, and refuse an explicitly requested missing or malformed configuration. Missing inherited configurations and inheritance cycles produce warnings rather than preventing otherwise valid conversion.

- Apply project choices for JSX translation, import preservation, and class-field semantics. Type-only imports remain erased, and imports used only as types or not used at all are removed by default. In independent TypeScript conversion without identifier shortening, callers can retain value imports that would otherwise be removed as unused, or retain a dependency's side-effect import after its unused imported names are removed. The side-effect-only import-retention choice is designated "preserve". By default class fields use property-definition semantics; an explicit legacy choice, or a project target before ES2022 without an explicit class-field choice, selects assignment semantics. Explicit class-field choices take precedence over the project target. For an ordinary public TypeScript field without an initializer, the definition policy creates an own property with value undefined; the legacy assignment policy emits no initialization for that field.

- A project language target controls the implicit class-field choice rather than the JavaScript compatibility target. Project language targets accept ES3 in addition to the ECMAScript-edition targets accepted for JavaScript compatibility; an unrecognized project target produces a warning and does not select a class-field policy. Single-source transformation uses directly supplied project choices without reading configuration files or following configuration inheritance.

- A project choice requiring strict execution makes otherwise non-module source execute in strict mode under ECMA-262, 16th edition, for the supplied program and runtime inputs. General project strictness enables this choice unless a more specific strict-execution choice explicitly disables it. Without either choice, source does not acquire strict execution from project configuration alone.

- JavaScript decorators receive the decorated value and context distinguishing the declaration's kind, name, static or instance status, and public or private status. They can replace classes and callable members, transform field initialization values, and register additional initialization effects. Those effects run for the corresponding class or each constructed instance, with access to that class or instance. Support the decorator behavior documented for TypeScript 5.0, using the supplied class declarations, decorator expressions, and runtime inputs; parameter decorators are confined to legacy mode.

### FP-04: JSX and TSX translation

- Accept JSX and TypeScript combined with JSX. Preserve element nesting, text children, expression children, attributes, attribute spreads, component references, and fragments in the translated result.

- Provide classic translation, automatic runtime translation, and JSX preservation, selected by the designations "transform", "automatic", and "preserve", respectively. Classic translation is the default and uses React's classic element and fragment behavior; callers can select different element and fragment factories. Preservation retains JSX while still removing TypeScript-only content from TSX.

- Automatic translation supplies runtime imports for elements and fragments from React by default or from a caller-selected runtime source. Automatic translation preserves explicitly supplied element keys. Development translation additionally identifies each element's opening delimiter in the original source. Within an ordinary render function, its development context carries that function's receiver.

- In file builds, explicitly supplied project choices for the element factory, fragment factory, runtime source, and classic or automatic runtime selection override the corresponding operation choices; an operation choice applies when the corresponding project choice is absent. Project runtime selections use "react" for classic translation and "react-jsx" for automatic translation. Per-file directives take precedence over both. Source-comment directives are "@jsx" for the element factory, "@jsxFrag" for the fragment factory, "@jsxRuntime" with "classic" or "automatic" for runtime selection, and "@jsxImportSource" for the runtime source. Malformed JSX and invalid explicitly configured factory descriptions fail as source or configuration errors, respectively.

- Plain element tags beginning with a lowercase letter denote element-name strings; other plain tags denote component values, and member-qualified tags denote the referenced component value. Attributes without values supply true, expression attributes supply their expression values, and later attributes or spreads override earlier properties with the same name. Translated children retain their source order, and fragments group children without adding a named element.

### FP-05: CSS transformation and browser compatibility

- Accept CSS source and return CSS retaining rule order, selectors, declarations, custom properties, and unknown declarations or at-rules that can be preserved. Single-source CSS transformation leaves external stylesheet and asset references unresolved.

- Adapt CSS nesting, alpha-channel hexadecimal colors, modern RGB and HSL notation, hue-whiteness-blackness colors, inset declarations, media range comparisons, and gradient double-position stops for browser targets lacking those constructs. Converted colors preserve each red, green, blue, and alpha component within 1/255 of its source value when components are normalized to the interval from zero to one. For declarations whose unprefixed property is unsupported but a prefixed form is supported by a selected browser, include the supported prefixed declaration. Language-edition and Node.js targets do not impose CSS browser restrictions.

- Preserve CSS constructs supported by the selected targets instead of requiring older equivalents. Caller declarations about support for individual CSS syntax features override browser-derived compatibility choices.

- For nested class-selector lists targeting a browser without selector-list pseudo-class support, refuse expansion when it increases a rule beyond 65,280 selector alternatives or 65,280 class-selector occurrences across those alternatives. Expansion within both bounds succeeds when the stylesheet has no other errors.

- When a class selector's class marker is not followed by an identifier, recover by returning CSS and emit a syntax warning.

### FP-06: Build inputs and output delivery

- Build from filesystem entry points, caller-supplied source content, or both. Resolve relative entry paths from the caller-selected working directory. Without bundling, transform each entry independently and retain its dependency references; bundling is disabled by default. Missing entry files and unreadable inputs fail as input-access errors.

- Select the content interpretation from the input's recognized file type unless the caller overrides that association. Recognized source types are JavaScript, JSX, TypeScript, TSX, CSS, CSS modules, JSON, and text; extensionless files are JavaScript by default. The interpretation designations are "js", "jsx", "ts", "tsx", "css", "local-css", "global-css", "json", and "text" for those source types, with the two CSS-module designations selecting local and global default scope, respectively. Asset interpretations use "base64", "binary", "dataurl", "file", "copy", and "empty" for Base64, binary, data URL, emitted-file, copied-file, and empty interpretation, respectively. A caller can choose interpretation for supplied source content and can disable an extension association, making use of that file type an unsupported-content failure.

- Expand entry-point wildcards over local files. A recursive directory wildcard includes descendant directories; an ordinary wildcard does not cross directory separators. An unmatched valid pattern whose starting directory can be resolved produces a distinguishable no-match warning. A pattern whose starting directory does not exist fails as an input-resolution error.

- Support one output file for a single entry and an output directory for multiple entries, with caller-assigned entry output names and configurable JavaScript and CSS output extensions. Refuse simultaneous file and directory destinations, and refuse multiple entries or wildcard entries without an output directory.

- Preserve entry directory structure relative to a caller-selected base directory; otherwise use the lowest common ancestor of entry directories. Allow output naming to incorporate the entry's relative directory, source basename, and a content-derived fingerprint. Unchanged build inputs retain their fingerprint-derived output names.

- Deliver generated files either to the filesystem or as programmatic file contents. Node.js builds write output by default; Go and browser builds return output without writing by default. Filesystem delivery creates missing parent directories; programmatic delivery exposes generated paths and exact bytes without writing them. A single-entry command-line build without an output destination delivers its main output directly to the caller. A build with source, resolution, conversion, or output-conflict errors does not write generated files. Refuse overwriting an input file unless the caller explicitly permits it, and refuse different generated contents assigned the same output path.

- Allow caller-supplied introductory and trailing text separately for JavaScript and CSS outputs, placing it before and after the generated content respectively.

### FP-07: JavaScript dependency resolution and bundling

- Bundle reachable ESM and CommonJS dependencies from each entry, including mixed module graphs, re-exports, namespace imports, and literal dynamic imports. Imported values and externally visible side effects remain usable in the resulting program; repeated loading of one resolved module shares that module's state. Cycles with initialized-before-use bindings are supported without requiring the original dependency files at execution time.

- Resolve relative dependencies from their importer, absolute dependencies from their supplied location, directory entry files, and installed packages. Search installed-package directories from the importing directory outward through its ancestors, preferring nearer packages. For an omitted extension, the default preference is TSX, TypeScript, JSX, JavaScript, CSS, then JSON; callers can replace this ordered preference. An exact existing filename takes precedence over implicit extension candidates.

- Support browser, Node.js, and neutral platforms, with browser as the default. When bundling without an explicit output format, these platforms select IIFE, CommonJS, and ESM output respectively. Node.js built-in dependencies remain external on the Node.js platform.

- Honor package export maps, package import maps, subpath patterns, and conditional destinations. Exact subpath matches precede wildcard patterns; among wildcard patterns prefer the longest matching prefix, then the longest matching suffix, substituting the matched fragment into the destination. Within a conditional destination choose the first declared active condition; the default condition is always active, import and CommonJS conditions follow the importing form, and the browser or Node.js condition follows the platform. Caller-supplied conditions add active conditions. Unless a custom condition list is supplied, browser and Node.js builds also activate the module condition; neutral builds do not. A package export map takes precedence over legacy package entry fields. Unexported subpaths, explicitly blocked destinations, and conditional destinations without an active match are refused as inaccessible.

- Without explicit package-entry preferences, browser ESM imports prefer a browser-specific entry, then an ES module entry, then a legacy main entry. If a legacy main entry is available, CommonJS loading uses it instead of an ES module entry and other imports of that package share the CommonJS selection. Node.js prefers legacy main then ES module entries. Neutral builds do not supply implicit legacy entry-field preferences. Caller-supplied ordered preferences replace these defaults. Browser-specific package replacements apply only on the browser platform and can replace or disable individual dependencies.

- Allow caller-selected aliases to replace matching package paths before ordinary resolution or explicit external exclusion. An alias matches the complete package path or a prefix ending at a directory separator; prefer the longest matching alias, preserve the unmatched suffix, and resolve replacements from the build working directory. External exclusion applies to the rewritten dependency. Additional package search directories are searched after local installed-package locations. Follow symbolic links for module identity by default; caller-selected symbolic-link preservation instead gives different symbolic paths distinct module identities.

- Apply configured project base directories and import-path mappings to bundled JavaScript and TypeScript dependencies before searching installed packages. Exact mappings take precedence over wildcard mappings; among wildcard mappings prefer the longest matching prefix, then the longest matching suffix, substitute the matched fragment into each destination, and try alternative mapped destinations in their declared order. Relative base directories are interpreted from their configuration's directory; mappings use that base, or their defining configuration's directory when no base is supplied. If no mapping resolves, a configured base directory is tried before installed packages.

- Allow specific dependencies, wildcard-matched dependencies, or all package dependencies to remain external. Their references remain available for runtime resolution instead of contributing bundled code. Excluding a package also excludes its subpaths. A filesystem exclusion also matches the resolved file when its import spelling is relative to a different importer. Refuse explicit external exclusions or aliases when bundling is disabled; external wildcard exclusions allow at most one wildcard.

- Resolve Yarn Plug'n'Play installations from their local installation metadata, including dependencies stored in ZIP archives and virtual package locations. Package availability and dependency selection follow that metadata without requiring a running package manager.

- Bundle dynamic local dependency expressions whose path is a concatenation or template containing a fixed relative directory prefix and runtime-selected fragments. Include matching files below that directory and select the corresponding module at runtime; a runtime path without a matching module fails as a missing-module request. Other nonliteral dependency expressions remain runtime references.

- Fail for an unresolved dependency or a requested named ESM export that the dependency does not provide. Refuse CommonJS loading of a dependency graph with top-level asynchronous evaluation when producing CommonJS output, and when producing ESM output if the requiring module itself has live top-level asynchronous evaluation or an ESM import dependency with such evaluation. Source-phase and deferred imports can remain external with ESM output; bundling their targets, or using them with CommonJS or IIFE output, is refused as unsupported import behavior.

- For a single entry importing independent, uniformly sized modules retained for side effects, increasing the number of imported modules tenfold while keeping per-module source complexity fixed increases median elapsed full-build time by less than fiftyfold. Measure repeated successful builds from request submission through complete output availability on the same Linux host, with CPU availability, memory availability, output delivery, and build choices unchanged.

### FP-08: Plugin-defined sources and build participation

- Allow build plugins to provide dependency destinations and source contents, including entirely virtual entries and modules. A supplied content interpretation determines how plugin source is transformed; a supplied resolution directory determines how its relative dependencies are interpreted. Separate plugin namespaces keep otherwise identical paths distinct.

- Restrict dependency and content handlers by caller-supplied regular-expression path filters and optional namespace. Filters do not support backreferences or look-around assertions. For a matching request, consult handlers in registration order until one handles the request. A JavaScript handler declines by returning no description; returning a description ends consultation. Declining handlers do not prevent later handlers or ordinary handling. Accept both immediate and asynchronously supplied JavaScript plugin results.

- Provide plugins with the dependency's importer, importing form, namespace, and import attributes. Carry caller-supplied plugin data between dependency resolution and content provision, and allow a plugin to request ordinary resolution using the build's configured resolution rules. Plugins can mark a resolved dependency external or declare it free of side effects.

- Notify plugins when a build starts, when its result is available, and when its resources are disposed. Each rebuild receives start and completion notifications. Completion handlers run in registration order and can add errors or warnings to the result; start handlers can also contribute diagnostics.

- Surface plugin-reported errors and thrown or rejected plugin failures as build failures attributed to the responsible plugin. Plugin warnings alone allow a result. Invalid plugin registration, unsupported handler filters, and invalid returned paths or content descriptions fail explicitly.

- Plugins are available to asynchronous JavaScript builds and Go builds, including initialized browser builds whose complete inputs and dependencies are supplied as caller content or plugin sources. Refuse plugins supplied to synchronous JavaScript builds or to single-source transformation as unsupported combinations.

### FP-09: Structured data and asset loading

- Interpret JSON input under RFC 8259, December 2017, as a module exposing its parsed value as the default export and top-level object properties with valid identifier names as named exports. Use the complete input text and ECMA-262, 16th edition, numeric and string value semantics. Preserve nested values and primitive types. Malformed JSON fails as invalid structured content.

- Provide text, Base64, binary, data URL, emitted-file, copied-file, and empty content interpretations in addition to source-language interpretations. Text yields the input text as a string after removing a leading UTF-8 byte-order mark, if present; binary yields the input bytes as a byte array; empty input interpretation contributes an empty module instead of reading source semantics.

- Base64 interpretation yields the RFC 4648 Base 64 encoding of the complete original asset bytes in their original order, using the standard alphabet and padding. Data URL interpretation yields a self-contained URL whose decoded payload reproduces those bytes; recognized filename types for CSS, JavaScript, HTML, JSON, Markdown, XHTML, XML, AVIF, GIF, JPEG, PNG, SVG, WebP, MP3, Embedded OpenType, OpenType, SFNT, TrueType, WOFF, WOFF2, PDF, WebAssembly, and Web App Manifest identify the corresponding content format. MP3 filenames are always identified as MPEG audio.

- Emitted-file interpretation produces an unchanged copy of an asset and exposes its generated URL as the importing module's value. Copied-file interpretation also preserves original bytes but leaves an import of the copied file for the runtime or a later tool instead of converting that file into a JavaScript value.

- Allow asset output naming to use source-relative directory, basename, extension, and content-derived identity, and allow a public URL prefix for generated asset references. Repeated references to the same emitted asset share its generated file. Identical asset contents may share a destination, but different contents at one destination fail as an output collision.

- Emitted-file and copied-file interpretations require an output destination and are refused by single-source transformation. Unsupported file types without a configured interpretation fail as unsupported content rather than being treated as JavaScript.

### FP-10: CSS bundling and CSS modules

- Bundle CSS entries and their stylesheet imports into CSS output, retaining stylesheet ordering and the media, feature-support, and cascade-layer conditions attached to imports. Explicitly external stylesheet imports remain external. Missing local imports fail as unresolved stylesheet dependencies.

- Resolve CSS asset URLs and apply their selected content interpretation. Emitted and copied assets receive generated references, embedded assets become self-contained URLs, and external URLs retain their external meaning. Refuse importing JavaScript or JSON as a stylesheet, or interpreting a CSS asset URL as executable JavaScript.

- Importing a stylesheet from JavaScript produces an associated CSS output. Global CSS contributes styles without a class-name mapping; CSS modules expose mappings from original local class names to the names used in generated CSS. Refuse a build needing companion CSS output when no output destination is supplied.

- CSS modules scope local class names, ID selectors, and keyframe animation names to avoid collisions between modules. Support both local-by-default and global-by-default interpretation, with explicit local and global selector scopes overriding that default. Global names remain unchanged and local name mappings match the selectors and animation references in the generated stylesheet.

- Support class composition from the same CSS module, another CSS module, or explicitly global class names. The exported class value contains the generated name together with composed names. Missing classes imported for composition from another CSS source, and composition from a non-CSS source, fail as invalid composition.

### FP-11: Shared and deferred code splitting

- When code splitting is requested for multiple ESM entries, emit shared dependencies as separately referenced chunks instead of duplicating their code in each entry. Entries accessing the same shared module observe one shared module state.

- With code splitting enabled, literal dynamic imports can load separate generated chunks and preserve deferred execution. Without splitting, bundled literal dynamic imports remain usable without requiring the original source file and still defer execution of modules not otherwise statically imported until requested.

- Allow generated chunk names to incorporate a basename and content-derived identity, and allow a public URL prefix for cross-output references. References remain resolvable when entry outputs occupy different directories.

- Refuse code splitting without an output directory or with output other than ESM. Refuse distinct code chunks assigned the same path even if their generated contents happen to be identical.

### FP-12: Compile-time substitutions and deliberate removals

- Replace caller-designated global references and dotted global accesses with supplied primitive constants, arrays, objects, or another global reference. Local bindings that shadow the designated global are unaffected. Refuse malformed replacement targets and values that are neither accepted constants nor global references.

- Allow caller-supplied modules to provide otherwise unbound global references, including dotted global references. Matching local bindings remain local, and the injected module's needed exports and side effects are included unless the caller or input annotations explicitly declare those effects removable. When bundling, omit unused initializers annotated pure and omit entirely unused injected modules declared side-effect-free, while keeping needed injected exports usable.

- Allow independent removal of debugger statements, console calls, and statements with caller-selected labels. Removing console calls also removes evaluation of their arguments; removing a labeled statement removes its body.

- In browser builds, replace an otherwise undefined Node.js environment-mode reference with production when all three minification dimensions are enabled and development otherwise. An explicit caller definition of the complete environment-mode reference or its root global, an existing relevant binding, or a different platform prevents this automatic replacement.

### FP-13: Tree shaking and side-effect declarations

- Remove unreferenced top-level declarations and unused ESM exports when tree shaking is enabled, while retaining entry exports and reachable side effects. Declarations referenced by retained code remain present or retain an equivalent effect. Tree shaking is enabled by default for bundled builds and IIFE output, disabled by default for other single-source output, and can be explicitly enabled or disabled.

- A package-wide side-effect-free declaration permits removing unused imports throughout the package. A per-file side-effect list instead identifies files whose side effects must be retained; unmatched files are treated as side-effect-free. Listed paths are relative to the package directory; patterns without a directory separator match at any depth, ordinary wildcards stay within a path component, and recursive directory wildcards span zero or more directory components. Imports used only for side effects are removed when their destination is declared side-effect-free; files identified as having side effects retain those effects.

- When syntax minification is enabled, remove calls and constructions preceded by a source comment containing "@__PURE__", and caller-designated pure calls, whose results are unused. Retain argument evaluation that has observable side effects. Caller-designated purity does not remove calls whose return values are required.

- Allow callers to ignore package side-effect declarations and input purity annotations, retaining the operations those declarations would otherwise allow to disappear. This choice also overrides default JSX purity and retains otherwise unused JSX creation. Ordinary removal of demonstrably unused, side-effect-free code still applies.

- When syntax minification is enabled, remove unused JSX creation by default while retaining effects from evaluating its component, attributes, and children. A caller can instead declare JSX creation to have side effects, retaining unused element creation calls.

### FP-14: Minification and controlled renaming

- Provide independently selectable whitespace reduction, identifier shortening, and shorter equivalent syntax, together with a combined mode enabling all three. For source containing removable spacing, long local identifiers, or reducible constant expressions respectively, the selected dimension reduces the corresponding representation while preserving retained execution effects or CSS meaning. Minification is disabled by default.

- Identifier shortening respects lexical scope, avoids collisions with retained bindings, and leaves exported access usable. A name-preservation choice retains the original observable names of named functions and classes even when their bindings are renamed; targets without configurable function names refuse that choice.

- Rename properties selected by a caller-supplied regular expression consistently across property definitions and accesses, while leaving reserved properties unchanged. Quoted property names are excluded by default and participate only when explicitly enabled; the reservation rule takes precedence over the selection rule.

- Accept caller-supplied property-name assignments to keep renaming consistent across separate operations, return the resulting assignments, and retain names explicitly marked as reserved. Refuse malformed regular expressions and assignments with invalid value types as configuration failures.

### FP-15: Source maps and original-source attribution

- Generate JavaScript and CSS source maps compatible with Source Map Revision 3 for transformed or bundled output. Given the generated source, the original source units, and their supplied or filesystem identities, decoded mapped locations identify the corresponding original source locations; renaming retains original identifier attribution where a name is mapped.

- Support source maps embedded in generated content, separate source maps with a generated-content link, separate source maps without a link, and simultaneous embedded and separate maps, selected by "inline", "linked", "external", and "both", respectively. Source maps are disabled by default. A true selection requests separate linked maps for builds with an output destination and separate unlinked maps for programmatic single-source transformation. Single-source transformation supports embedded, separate unlinked, or simultaneous delivery but refuses linked delivery; command-line transformation supports embedded delivery only.

- Include original source contents in maps by default and allow callers to omit them. A supplied original-source name labels in-memory source, and a supplied source root changes the base used to interpret original-source references. Anonymous in-memory input receives a distinguishable source identity.

- Incorporate valid embedded input source maps and, for filesystem inputs, locally linked input source maps so generated locations lead back to the earlier original sources. An existing referenced map that cannot be read, or invalid mapping data in an otherwise valid Revision-3 map document, produces a source-map warning; usable source conversion can still succeed. A map document with invalid JSON syntax instead rejects conversion with an error. A missing local map is instead distinguishable in debug diagnostics without producing a warning.

- Refuse build requests for separate source maps when no output destination exists. Generated map references and source identities remain usable when output directories differ from input directories.

### FP-16: Legal comment retention

- Recognize legal comments at JavaScript statement level in line and block comments and at CSS rule level in block comments when they contain "@license" or "@preserve", or have "!" immediately after the comment opener. Retention applies to comments belonging to included code and styles.

- Provide five legal-comment treatments: discard, retain in place, collect at the end of output, collect separately with an output reference, and collect separately without a reference, selected by "none", "inline", "eof", "linked", and "external", respectively. The default is end-of-output collection when bundling and in-place retention otherwise. Collection at the end or in a separate result removes duplicate identical legal comments within that result.

- Single-source programmatic transformation can return legal comments separately without a link but refuses separate linked comments. Command-line single-source transformation refuses both forms of separate comment delivery. Builds requesting separate comments without an output destination fail as invalid output configuration.

### FP-17: Build metadata and size analysis

- When requested, describe each build input's byte size and dependencies, and each generated output's byte size, imports, exports, originating entry, and contributing inputs. Distinguish external dependencies from included dependencies, and associate JavaScript outputs with their companion CSS outputs. Source and output sizes count actual bytes rather than characters.

- Report the number of generated bytes attributed to each contributing input. Contributions are nonnegative and no greater than the output's byte size; generated overhead need not be attributed to an input. Removed source code does not claim a positive generated-code contribution.

- Produce a readable size analysis from supplied build metadata, identifying output sizes and input contributions. Each displayed size represents its byte count rounded to the displayed precision, with an error no greater than half the value of its last displayed digit; no particular size unit or decimal precision is required. Detailed analysis additionally identifies import relationships explaining how contributing inputs are reached.

### FP-18: Rebuild sessions and filesystem watching

- Allow a persistent build session to perform explicit builds repeatedly with the same configuration. Each completed rebuild reflects changed source contents and changed resolution-relevant files. Source errors fail that rebuild while leaving the session usable after the source is repaired; invalid session configuration prevents creating a usable session.

- Allow cancellation of an active build. When cancellation interrupts work, return a cancellation failure; after cancellation completes, the session remains usable for a later rebuild. Concurrent requests for the same session's active rebuild receive the result of that rebuild rather than conflicting partial outputs.

- Watch mode performs an initial build and automatically rebuilds after relevant input edits, dependency creation or deletion, and resolution-affecting directory changes. Newly added or repaired dependencies can turn an earlier failed build into a successful one without restarting the session.

- Include plugin-declared files and directories among watched inputs. A declared file-content change or a change to entries in a declared directory causes a subsequent rebuild. Allow a caller-selected nonnegative watch delay in milliseconds before starting the automatic rebuild, with zero additional delay by default.

- Disposing a session stops watching and its local server, releases its active work, and refuses subsequent manual rebuilds as use of a disposed session. Repeated disposal is harmless. Command-line watch mode ends when its input closes unless the caller explicitly requests continued watching.

### FP-19: Local development serving and change notifications

- Serve generated build outputs through a local development server without requiring filesystem output delivery. Serving build entries requires an output destination, even when output is not written to disk; when also serving a static directory, that destination must be within the static directory. The initial request can obtain generated output without a separate explicit build, and requests after a successful completed rebuild receive that rebuild's output. Resource requests made during an active rebuild wait for that rebuild and use its result. A build failure produces a distinguishable build-error response instead of presenting stale generated content as a successful build.

- Allow callers to select a listening host and port, and return the bound addresses. Selecting port zero requests automatic allocation; the returned port identifies the allocated listener. Also serve a selected local directory without build entries. Unavailable ports and invalid serving configuration fail explicitly; starting a second server for the same session is refused.

- Give generated outputs precedence over static files at the same served location. For static directories, serve an index page when present or a directory listing otherwise, and redirect a directory request missing its trailing separator. Missing resources are distinguishable from build failures. A caller-selected HTML fallback, when enabled, replaces directory listings and missing-resource responses; existing files and directory index pages take precedence over that fallback.

- Support content requests, metadata-only requests, and single byte-range requests with explicit nonnegative start and end positions for served files. For a nonempty file, a start no greater than the end and an end below the file's byte length return exactly those bytes, including both endpoints, as a partial response. Metadata-only requests omit the body. Response media types distinguish JavaScript, CSS, HTML, and binary resources.

- Parent-directory components in request paths are confined to the served URL root. Refuse paths containing backslashes and host identities outside the server's accepted listening addresses and the localhost name. Cross-origin access is not granted by default; explicitly allowed origins can be exact origins, patterns containing one wildcard matching any substring, or all origins. Patterns with more than one wildcard fail as serving configuration errors. An unmatched origin receives no cross-origin permission even when the underlying resource can be delivered.

- Allow HTTPS serving with a caller-supplied certificate and private key. Missing halves of the pair and unreadable or invalid credentials fail as serving-configuration errors. Serving does not require an external certificate service.

- Provide request observations that distinguish requested resource, request method, success or failure outcome, client address, and response-generation duration. With watch mode enabled, provide a long-lived change subscription distinguishing generated files added, removed, and updated after successful rebuilds.
