# Velora Full PRD

Velora bundles JavaScript modules into distributable libraries and applications. It offers a JavaScript API, a command line interface, plugins, and a browser build.

### FP-01: JavaScript source parsing

- Accept JavaScript source using the language constructs of ECMA-262, 13th edition, independently of a bundle and return a syntax tree describing its declarations, statements, expressions, imports and exports, with identifiers and literal values corresponding to the supplied source. Support both immediate and asynchronous requests.

- Syntax-tree source ranges identify the corresponding portions of the supplied text using zero-based UTF-16 code-unit offsets, with the end excluded.

- Refuse malformed JavaScript as a syntax failure that identifies the offending source position in zero-based UTF-16 code units. By default, refuse a return statement outside a function; an explicit permissive parsing choice accepts it.

- JSX is refused by default and accepted as JSX syntax in the returned tree when JSX parsing is enabled.

### FP-02: ES module bundling

- Bundle a supplied JavaScript entry module and its reachable local dependencies into executable JavaScript. Support named, default, namespace and side-effect-only imports, named and default exports, renamed exports, and reexports, including reexports of all named exports.

- For acyclic graphs of caller-supplied ES2015 modules that do not evaluate strings as code in module-local scope, preserve import evaluation order and live-binding behavior defined by ECMA-262, 6th edition. For these modules, evaluate retained expressions and statements according to ECMA-262, 13th edition, using the supplied source and runtime values. The selected receiver replacements, missing-export compatibility and tree-shaking assumptions take precedence over these language-semantic guarantees.

- Resolve relative local imports from the importing file and entry paths from the working directory. For an extensionless local reference, prefer an existing exact file, then the corresponding file with the ES module extension, then the JavaScript extension. By default, resolve symbolic links to their targets; when preserving links is selected, resolve a linked module's relative dependencies from the link's location.

- Keep same-named bindings from different modules distinct and preserve references to unbound globals when combining modules.

- Accept circular dependencies and issue a warning identifying the participating module cycle. Support live references in cycles where the referenced bindings have been initialized before use.

- Refuse an unresolved entry, an unresolved relative import, an unreadable bundled module, or malformed module source as a build failure identifying the offending module or reference. Refuse an entry designated as external.

- Refuse importing a named or default binding absent from the bundled source module when the importing code references that binding, identifying the binding and source module as a missing-export failure. An absent imported binding that the importing code never references produces a warning instead. An explicit missing-export compatibility choice instead supplies the JavaScript undefined value for missing bindings.

- By default, the top-level receiver in a bundled module has the JavaScript undefined value. Allow replacing it with a caller-selected expression, either for all modules or for individually selected modules; an individual selection overrides the shared selection.

- For bundled modules, resolve explicit exports and star reexports according to ECMA-262, 6th edition, using the supplied module declarations. Warn when distinct bindings compete for the same name solely through star reexports, identifying the name and contributing modules. Refuse assignment to an imported binding as an illegal-binding modification.

### FP-03: External dependencies

- Let callers select dependencies to remain external by exact module identity, regular-expression matching, or a decision based on the dependency identity, its importer and whether the identity has been resolved. Keep external dependency code outside the bundle and retain the runtime dependency needed by the retained imports and reexports. A caller declaration that the unresolved dependency identity is external takes precedence over plugin resolution of that reference.

- When an import that is neither relative nor absolute cannot be resolved, retain it as an external dependency and warn with the unresolved dependency and its importer.

- Apply caller-supplied external dependency path replacements to generated references. For absolute external identities, allow retaining absolute paths, converting all to relative paths, or converting only those originating from relative imports; the last choice is the default. For ordinary bundled output, relative conversions use the common parent of the entry modules and account for the generated chunk's nesting.

- Preserve external source-phase imports in ES module output when their bindings are used by bundled expressions, and refuse these retained imports in CommonJS, AMD, IIFE, UMD and SystemJS output. Direct reexports of source-phase bindings are excluded from these preservation and output-format guarantees. Refuse source-phase imports of bundled modules.

- Preserve supplied external import attributes in ES module output and external dynamic-import attributes in CommonJS output that retains native dynamic imports by default, and allow callers to suppress them. Warn when imports of the same dependency specify inconsistent attributes.

- By default, CommonJS output retains native dynamic imports of external dependencies, allowing those dependencies to be ES modules. Allow choosing asynchronous loading through the CommonJS loader instead; the resulting namespace follows the selected external interoperability interpretation.

### FP-04: Programmatic build results and output delivery

- Let a caller obtain a build result and request multiple outputs from it with different output settings. Return generated JavaScript and associated output descriptions without requiring a disk destination; generating an output alone does not write its files.

- Return information identifying each generated chunk's exports, static and dynamic dependencies, and included source modules, distinguishing each included module's retained exported bindings from its removed exports.

- Write requested outputs to a chosen file or directory and return descriptions of the delivered outputs. Create required destination directories. Refuse writing without a destination, simultaneous file and directory destinations, or a single-file destination for a result containing multiple chunks. Named-entry builds require a directory destination rather than a single output file.

- Accept a caller-provided filesystem for source access and output delivery, and make that filesystem available to plugins. Source reads and output writes use that filesystem when supplied.

- Closing a build result makes it observably closed and prevents subsequent output requests, which fail as use of a closed build. Repeated closing succeeds and leaves the build closed.

- Refuse a build request without build settings, an output request without output settings, or a build with no supplied or plugin-provided entry as missing required input.

- Return reusable build state unless the caller disables it. When that state is supplied to a later build, preserve earlier transformed source and module metadata for unchanged modules whose transformations neither request renewed processing nor access plugin storage, and reflect changed module source in the new executable output. For plugins whose contributions depend only on supplied source and unchanged settings, rebuilding with earlier state preserves the runtime behavior of a fresh build of the changed source.

### FP-05: Plugin-based module customization

- Accept ordered plugins that resolve module references, supply source text, and transform source text, including modules supplied entirely by plugins. Incorporate resolved asynchronous plugin contributions in the build result. Accept nested and asynchronously supplied plugins and ignore disabled plugin entries.

- Honor the first plugin resolution or source-supply decision that accepts a request, without invoking later callbacks for that request; a declining decision allows the next plugin or normal file behavior. Apply source transformations in plugin order, with each receiving the preceding result. Caller-selected before and after ordering takes precedence over ordinary plugin order, retaining plugin order within each group.

- Let plugins restrict resolution, source-supply and transformation callbacks by module identity, and transformation callbacks by source content. Identity filters accept regular expressions; source-supply and transformation identity filters also accept whole-path glob patterns, with a single wildcard matching within one path segment and a double wildcard matching across directory segments. Patterns beginning with a double wildcard can match under any directory; other relative path patterns are based on the working directory. Source-content filters accept literal substring matching or regular expressions. Exclusions win over inclusions. A nonempty inclusion collection must have a match; absent or empty inclusions admit all requests not excluded. A transformation with both identity and content filters must satisfy both. A callback excluded by its filters is not invoked and contributes nothing to that request.

- Plugins can replace module identities, designate resolved dependencies as external, and inspect supplied import attributes and importing-module attributes. A plugin can externalize the original reference or supply a replacement external identity; an explicitly supplied relative external identity remains relative as supplied. Plugins can force an absolute external identity to remain absolute or to be converted to a relative reference, overriding the shared external-path conversion choice. Source-supply and transformation contributions can replace synthetic-export choices from resolution, with later transformations taking precedence.

- Let plugins delegate resolution and request module source information. Delegated resolution skips the requesting plugin by default and supports explicit participation by that plugin. An unresolved delegated request reports that no resolution is available.

- Expose discovered module identities and, for a completed build, each bundled module's source, exports, static and dynamic dependencies, importers, entry status, external status and inclusion status. External modules expose their identities, external status and known importers, with source, export descriptions and inclusion status reported as unavailable. A lookup of an undiscovered module reports absence. Plugins can parse supplied source and inspect the resulting syntax tree. Build results and plugins can inspect the identities of files registered as build dependencies.

- Preserve plugin-supplied module metadata for inspection by other plugins. Combine metadata by top-level key, with later contributions replacing earlier values for the same key, and pass caller-supplied custom resolution information to participating resolvers.

- Let plugins designate missing named exports as properties of a chosen exported object, defaulting to the default export when this facility is enabled without a chosen export. Explicit exports take precedence. Refuse a requested synthetic binding when the required fallback export is absent; generated entry exports do not enumerate properties of the fallback object. When a named fallback export is selected, that fallback export is hidden from entry exports.

- Notify build plugins of build start, completion or failure, and closure. Supply module-observation notifications containing each module's transformed source, syntax tree, metadata and resolved dependency identities, including when earlier build state was supplied. Plugin failures fail the affected request with the responsible plugin and, for source transformations, the affected module identifiable. Failed builds notify closing plugins with the build failure; a cleanup failure does not replace the original build failure.

- Let plugins replace or amend build settings in plugin order. A later plugin receives the earlier plugin's resulting settings, and those settings determine the build. When earlier build state is supplied, plugins can request renewed transformation of an unchanged module so that revised plugin contributions and dependency resolutions affect the result.

- Let plugins write, read, check and remove stored values within a build and in the immediately following build when the caller transfers the returned build state. Isolate values by unique plugin identity, and allow plugins to share values through an explicit shared storage identity. Refuse storage access by unnamed plugins and by subsequent plugins that reuse a previously encountered implicit storage name, unless they provide an explicit storage identity. The first plugin using an implicit storage name can access its storage. With reusable build state disabled, reads report absence and writes retain no value. Source transformations that access this storage run again on the next build using earlier state, allowing their new contributions to affect the output.

### FP-06: Diagnostic control

- Make warnings distinguishable from build failures, and identify their causes: unresolved dependencies identify the dependency and importer, circular dependencies identify the cycle, and source syntax failures identify the module and source location. Plugin diagnostics identify their originating plugin; plugin-supplied source positions identify the corresponding source location.

- Process debugging messages, informational messages and warnings, with informational messages and warnings enabled by default. Severity increases from debugging through informational messages to warnings. A selected minimum level suppresses lower levels before user or plugin diagnostic handlers receive them; a silent level suppresses all three. Fatal build failures remain failures regardless of this threshold.

- Let callers intercept diagnostics, suppress their default presentation, forward them with a changed severity, or promote them to fatal failures. A warning-specific handler receives only warnings forwarded to default warning handling when a general handler is also present.

- Let plugins originate debug messages, informational messages, warnings and fatal failures, and intercept other diagnostics. An intercepting plugin can suppress a diagnostic or change its severity for subsequent handlers. A replacement diagnostic is not sent back to an interceptor that already emitted a diagnostic in that replacement chain.

- Support diagnostic selection by matching a chosen textual property or nested textual property, with whole-value matching, wildcard matching of zero or more characters, negation, conjunction within a filter and alternatives across filters. Literal portions surrounding wildcards occur in order without overlap, anchored to the beginning and end unless a wildcard occupies that edge. Negation reverses the match of the property pattern to which it is applied, before conjunction or alternatives are evaluated. Missing properties do not match a positive filter. An empty collection of filters accepts all diagnostics.

- Unknown build or output setting names produce warnings identifying the unknown settings. Enabling strict deprecation handling turns use of deprecated facilities into failures, including facilities whose ordinary deprecation warning is deferred to the next major release. The legacy choice for emitting external import assertions is deprecated and produces an ordinary deprecation warning. Returning import attributes from source transformations is deprecated with its ordinary warning deferred.

### FP-07: Output formats and runtime interoperability

- Produce ES module, CommonJS, AMD, IIFE, UMD and SystemJS output, defaulting to ES module output. Each output exposes the retained entry exports and executes retained module code in its corresponding runtime or module loader. Refuse an unsupported output-format choice.

- In IIFE and UMD output, expose exported values under the caller's chosen global namespace and use the caller's global mappings for external dependencies. Refuse exported UMD output without a bundle name; warn for exported IIFE output without a bundle name. Warn when an external global name must be inferred because no mapping was supplied.

- For global output with named exports, allow extending an existing export namespace rather than replacing it; replacement is the default. UMD output can additionally expose a caller-invoked conflict-restoration facility that returns the bundle exports and restores the previous global value.

- For external dependencies in CommonJS, AMD, IIFE and UMD output, support five external interoperability interpretations, selected for the whole output or individually per dependency: treating the dependency value itself as the default export, treating it as an ES module namespace, selecting between those interpretations by its ES module marker, selecting by whether an object contains a default export property, and permitting only a default export. The first interpretation is the default and exposes the value's other properties as named exports. The ES module interpretation uses the value's default export property and named properties directly. Marker-based selection uses the namespace interpretation for a truthy ES module marker; object-based selection uses it for a non-null object containing a default export property, including an inherited property. Each selection otherwise uses the dependency value itself as the default export.

- Under default-only interoperability, refuse retained named imports in every output format. Star reexports produce a warning while continuing to forward the dependency's named exports. In CommonJS, AMD, IIFE and UMD output, a namespace import exposes only the dependency value as its default export; ES module and SystemJS output retain the dependency's namespace for a whole-namespace import.

- Preserve updates to external named bindings by default in formats that provide interoperability support. Allow callers to opt out of this guarantee for dependencies whose exported values do not change. Generated namespace objects are frozen by default, and callers may disable freezing.

- Preserve retained top-level asynchronous execution in ES module and SystemJS output for a single module and for acyclic dependency chains where each module imports only its immediate predecessor. Follow ECMA-262, 13th edition, for the supplied statements and the fulfillment or rejection of their awaited values. Refuse retained top-level await in CommonJS, AMD, IIFE and UMD output.

- In CommonJS, AMD, IIFE and UMD output with named exports, identify the produced value as an ES module namespace by default only when it includes a default export. Allow always identifying named-export output this way or suppressing that identification. Output exposing the default value directly is not identified as a namespace.

### FP-08: Output rendering customization

- Let callers add introductory and concluding text outside the format wrapper and executable introductory and concluding text inside it. Include contributions supplied directly or asynchronously by callbacks and plugins in the delivered code.

- Let plugins transform generated chunks and inspect, modify or remove generated files. Apply chunk transformations in plugin order and make a plugin's bundle modifications visible to subsequent bundle-modification plugins and to the delivered result. Notify plugins after requested files have been written, and notify them when output rendering fails.

- Allow plugins scoped to one output, so their transformations affect that output only. Such plugins do not participate in module resolution, source loading or source transformation; using those build callbacks as output-only plugins produces a warning.

- Let plugins customize runtime dynamic-import expressions and module metadata references. Otherwise, preserve native module metadata in ES module output. For other output formats in their supported runtimes, module metadata exposes the containing chunk's URL; other requested metadata properties have the JavaScript undefined value.

- Offer generated-support-code compatibility choices for ECMAScript 5 and ECMAScript 2015, defaulting to ECMAScript 5. For source without top-level await, apply the chosen language ceiling to bundler-added support declarations and expressions, following ECMA-262, 5.1 edition, or ECMA-262, 6th edition, respectively; do not transpile the caller's source language features under this choice.

- Include strict execution directives in non-ES output by default and allow suppressing them. Compact rendering reduces optional spacing in bundler-added support code without compacting the caller's own retained code.

- Output validation is disabled by default. When requested, issue a warning identifying a generated chunk containing malformed JavaScript, while still returning the generated output unless the caller promotes that warning to a failure.

- Let plugins amend or replace output settings in plugin order, with subsequent plugins and the delivered output observing the resulting settings.

### FP-09: Tree-shaking and side-effect preservation

- Enable tree-shaking by default. Omit unused exports of dependencies, unreferenced literal-only declarations, uncalled local function declarations, and branches excluded by literal conditions, while retaining entry exports selected for preservation, computations needed by retained code, and observable side effects under the selected purity and side-effect assumptions. Disabling tree-shaking retains source statements and declarations even when their results are unused.

- By default, retain side-effecting module statements and side-effect-only external imports. Let callers declare all modules, only chosen modules, or only bundled modules to have module side effects. For a module declared free of module side effects, omit its statements when no binding from it is retained; omit unused external imports declared free of side effects.

- Honor plugin declarations of module side effects, with source-supply decisions overriding resolution decisions and subsequent transformation decisions taking precedence. A plugin can exempt an individual module from tree-shaking, retaining its statements and its output presence even if no export is used.

- Honor caller-supplied purity annotations immediately preceding calls or constructor invocations by omitting annotated invocations whose values are unused and whose arguments have no direct side effects. Whitespace, comments and parentheses wrapping the invocation do not invalidate the annotation. A no-side-effects annotation immediately before a function declaration, or a constant declaration whose first variable is initialized with a function, declares calls to that function pure. Preserve direct side effects in arguments. Let callers disable invocation purity annotations; disabling function no-side-effects annotations is excluded. Misplaced purity annotations are removed with a warning identifying their source position.

- Let callers designate functions as pure by name, including their property calls and calls through their returned values. Omit unused calls covered by this designation when evaluating their arguments has no direct side effects. Retain calls whose argument expressions have direct side effects.

- By default, retain unused direct property reads on a locally declared object when they invoke an effectful getter, and retain accesses on null or undefined values. Allow retaining every property read, including destructuring, or treating unused property reads as free of effects.

- By default, retain accesses to unknown globals and calls inside try statements used for feature detection. Callers can require preserving the pre-initialization value of function-scoped variable declarations used before their initialization assignment.

- Provide recommended, safest and smallest tree-shaking presets, with caller overrides taking precedence. Recommended retains module side effects, known effectful property reads and feature-detection calls inside try statements. Safest additionally preserves unknown-global reads and pre-initialization variable values. Smallest treats modules and unused property reads as free of side effects. All three honor purity annotations by default. Refuse unrecognized preset choices.

### FP-10: Multiple entries and dynamic code splitting

- Accept multiple entry modules and produce runnable entry chunks that share retained dependency code without duplicating it across entries. Importing entries that share a dependency uses the same runtime module instance for that dependency.

- With automatic chunk grouping and dynamic-import inlining disabled, make a bundled module referenced only by a dynamic import available through a separate chunk. Resolve the import asynchronously to its module namespace, and defer that module's side effects until its dynamic import is executed. Keep dynamic imports whose target cannot be determined from a literal string as runtime imports unless a plugin supplies a target.

- Let callers inline dynamic imports into one bundle for a single input. Under this choice, modules otherwise used only by dynamic imports execute with the bundle rather than waiting for their import to be called. Refuse dynamic-import inlining with multiple inputs.

- Support multiple chunks in ES module, CommonJS, AMD and SystemJS output. Refuse multiple-chunk IIFE and UMD output as incompatible with code splitting.

- Let callers group specified modules into named shared chunks, either by an explicit grouping or by a decision for each module using its dependency information. Include dependencies in the selected group by default unless already assigned to another manual group; allow restricting grouping to explicitly selected modules. Refuse assigning the same module explicitly to conflicting groups or including an external module in a manual group.

- Refuse manual chunk grouping combined with dynamic-import inlining or module-preserving output.

### FP-11: Output layout and entry export control

- Honor caller-selected names and subdirectories for entry and shared chunks, including decisions based on output descriptions. Generated dependency references reach the selected output files. Automatically assigned names avoid collisions with already reserved output names.

- For output files with caller-requested content-derived naming, equal content under equal output settings produces stable content identifiers, and changes to emitted content affect its identifier. A chunk identifier accounts for its rendered code, including content-derived references to other output files, and plugin-supplied contributions to its content identity.

- Let callers preserve modules as individual output chunks with relative source structure and optionally remove a chosen source-root prefix. Retain tree-shaking of unused modules and dependency exports in this mode. In module-preserving output, relative external conversions use the common parent of retained source modules. Refuse this mode with dynamic-import inlining, disabled entry export preservation, or a single output-file destination.

- Support strict entry export preservation, preservation allowing extra exports, preservation strict only for entries with exports, and omission of entry exports unless used elsewhere. The default is strict preservation for entries with exports and allowance for extra exports in entries without exports. Strict preservation exposes exactly the source entry's exports; allowance for extra exports still exposes all source entry exports.

- Support automatic, default-only, named and no-export output choices, defaulting to automatic selection. Automatic uses a direct default value for an entry with only a default export, named exports when named exports exist, and no exports for an entry without exports. Refuse default-only output unless the entry's only export is its default, and refuse no-export output when an entry has exports. Warn when automatic output exposes both default and named exports in CommonJS, AMD, IIFE or UMD output.

- Refuse generated output names that are absolute or begin with a parent-directory component as invalid output names. Refuse names whose traversal from a subdirectory escapes the chosen output directory as destination-containment failures. Identify the offending output name in either failure.

### FP-12: Emitted assets and additional chunks

- Let plugins add assets containing text or binary content to the output and refer to those assets by their assigned output identity. Preserve the supplied asset content. Assign explicit output filenames or apply caller-selected asset naming choices based on asset descriptions. Asset content can be supplied separately after the asset is declared; an automatically named asset without supplied content causes a missing-content failure.

- Merge automatically named assets with identical content into one delivered asset while preserving every reference to it. Assets with explicitly assigned filenames remain separate outputs. Conflicting explicit emitted filenames produce a warning identifying the conflict.

- Let plugins emit additional entry modules that are bundled with the existing entries and dependencies. Allow a build whose entries are supplied entirely by plugins. Let plugins specify that an additional entry is loaded after one of a chosen set of already reachable entries; refuse a declared predecessor that cannot be associated with a retained reachable chunk.

- Let plugins emit prebuilt JavaScript chunks with fixed source, an explicit output filename and optional export and source-map descriptions. Deliver their supplied code without bundling it as a source module. Refuse a prebuilt chunk without a filename or with nontext JavaScript content.

- Turn source references to emitted files into runtime references to the delivered file relative to the containing output chunk, as a URL string or URL object according to the caller's choice. Let plugins customize the resulting file reference. Refuse references to unknown emitted-file identities.

- When an asset is declared to require a code reference, omit it if no retained output code references it.

- Refuse asset content that is neither text nor binary data, assigning content to an unknown asset or to a chunk, and supplying content again for an asset that already has content.

### FP-13: Source maps

- When requested, provide source maps according to Source Map Revision 3, associating retained generated expressions with their original source locations and names, using the generated JavaScript and supplied original source text. With supplied source maps for source loading, source transformations and chunk transformations, map through those changes to the original sources rather than stopping at the intermediate transformed text.

- Support separately delivered, inline and hidden source maps. Separate maps are discoverable from generated JavaScript; hidden maps are delivered without a discovery reference in that JavaScript. Source maps are disabled by default.

- Include original source text by default and allow excluding it. Let callers transform source paths, choose map destinations and associate maps with an absolute base URL. Refuse a source-map base URL that is not an absolute URL.

- Let callers choose which source files appear in a map's debugger ignore list or disable ignore-list entries. By default, sources whose paths contain the standard npm installed-dependency directory name are included in that list.

- When source-map debug identification is enabled, give each generated chunk and its source map matching identifiers so that the pair can be associated independently of filenames.

- When source maps are requested and a plugin changes code without providing a map or explicitly declaring unchanged mapping, warn that the resulting map may be incorrect and identify the responsible plugin.

- Plugins can inspect the combined source mapping for a transformed module, tracing its current source back through mapping contributions already supplied by preceding transformations.

### FP-14: JSX preservation and transformation

- Refuse JSX in bundled source by default. When enabled, support preserving JSX, classic JSX transformation and automatic JSX transformation; classic is the default enabled mode. Refuse unrecognized JSX processing modes or presets.

- In preservation mode, retain JSX syntax, element and fragment meaning, and component bindings when modules are combined, including renaming references to avoid binding conflicts. With tree-shaking enabled, omit unused JSX element creation whose attributes and children have no effects, while retaining side-effecting attribute and child evaluations.

- In classic mode, translate JSX according to the classic React 17 element-creation semantics, using the supplied JSX, the caller's chosen element factory and fragment value, and the runtime values of its attribute and child expressions. Lowercase element names denote text element types; component names and member selections refer to their JavaScript bindings. Bare attributes have the Boolean true value; later attributes and spreads override earlier values while preserving expression evaluation order. Pass children in source order, and use the selected fragment value as the element type for fragments. Allow obtaining them from a caller-selected dependency or from globals, keeping those references distinct from conflicting local bindings. Without factory or fragment overrides, use React's element factory and fragment value; without a chosen import source, obtain them from globals.

- In automatic mode, apply the React 17 JSX transformation to the supplied JSX and the caller-selected JSX runtime, defaulting to the React JSX runtime: represent elements, children, fragments and keys through its runtime element facilities. Use classic element creation when a key attribute follows spread attributes, preserving attribute evaluation order. For that fallback, honor the caller's factory and import-source choices; by default, use React's element factory obtained from an imported React binding.

- Provide four presets: classic React creation using an imported React binding; the React 17 automatic transformation using the React JSX runtime and an imported React binding for classic fallback; JSX preservation without an injected factory or fragment binding; and JSX preservation with an imported React binding for the factory and fragments. Caller overrides take precedence over preset choices.

- Refuse preserving JSX with a requested factory-import source but neither a factory nor a fragment binding to import. Refuse use of a required imported JSX factory or runtime export that the supplied dependency does not export.

- When a factory or fragment is obtained from a dependency, a bare name selects the dependency's export with that name; a selection of a member from a binding uses the dependency's default export as the base binding.

### FP-15: Configuration loading and build orchestration

- Load configuration written as an ES module or CommonJS module, producing build settings and any configuration-loading warnings for programmatic use or command line builds. Accept a single configuration, multiple configurations, an asynchronously supplied configuration, or a configuration-producing callback receiving command line choices.

- Run every supplied configuration and every requested output for that configuration. Independent configurations may use different inputs and plugins; multiple outputs of one configuration use that configuration's input modules.

- Explicit command line choices override corresponding configuration choices by default. A configuration-producing callback can remove a command line choice to prevent that override. Caller-supplied environment settings are available to the configuration, with later assignments overriding earlier ones. An assignment without a value supplies the textual true value.

- Let callers use supplied plugins to transform configuration source, enabling non-JavaScript configuration languages supported by those plugins. Allow requesting CommonJS execution of a transformed configuration. Refuse a configuration that cannot be located, evaluated, or interpreted as a nonempty configuration collection, preserving the underlying failure's cause.

### FP-16: Command line build pipelines

- Build from command line entry and output choices, with or without a configuration file. Accept multiple entries, caller-assigned entry names and locally installed or file-based plugins with caller-supplied plugin settings.

- With no output destination, deliver generated bundle content as command output; with a destination, write the requested output files. Keep build progress and diagnostic presentation separate from generated bundle content. When delivering through command output, refuse separate or hidden source maps and accept inline source maps.

- Accept piped source as an entry or as a deliberately selected imported module, resolving its relative imports from the working directory. Let callers choose a virtual extension for plugin processing or disable piped-source handling and treat the corresponding name as an ordinary file.

- A failed build ends with an unsuccessful command result. A caller-selected warnings-as-failure policy ends unsuccessfully when the completed build had warnings, even if files were produced. Quiet presentation suppresses printed warnings without preventing user diagnostic handlers from receiving them.

- Allow waiting for missing entry files supplied as a positional or array list to appear instead of immediately refusing them. Once every selected entry in that list is present, produce the requested bundle.

### FP-17: Watching and rebuilding

- Watch the entry modules and their file dependencies, perform an initial build, and rebuild affected configurations after watched files change. Delivered output reflects changed source. Continue watching after a build failure and recover when the offending source is corrected.

- Make build-run start, individual bundle start, bundle completion, run completion and failures distinguishable to subscribers. Completed bundle notifications expose the build result for further output requests. Notify subscribers of changed file identities and whether files were created, updated or deleted.

- Let plugins add watched files and directories and associate a source transformation with extra file dependencies. Changes to those dependencies update the dependent transformation's output even when the module's own text is unchanged. An emitted asset associated with an original source file also causes changes to that file to trigger rebuilding.

- Let callers include or exclude files from watching and disable watching for selected configurations. File filters restrict the existing dependency collection rather than making unrelated files into dependencies. Allow a caller-selected quiet period measured in milliseconds since the most recent watched change; across configurations, use the longest selected quiet period. With no caller-selected quiet period, rebuilding can progress while source changes continue; callers do not have to stop making changes for another build to complete.

- Support watch builds that omit automatic writing while making the completed build available to the caller for output requests. Let callers receive invalidation notifications identifying changed modules and let command line callers associate shell commands with run start, bundle start, bundle completion, run completion and failure notifications.

- Changes arriving during an active build cause a subsequent build that includes those changes. Wait for asynchronous subscribers to a build or change notification to finish before delivering the next build or change notification. Closing the watcher stops future rebuilds and notifies its subscribers and participating plugins of closure.

- When command line watching uses a configuration file, changes to that configuration reload its settings and rebuild using the revised configuration. Refuse watch requests that designate a generated output file as an input to the same build.

### FP-18: Bundling in a browser

- Provide bundling that runs using browser facilities without requiring Node.js facilities. With the browser build's resources available, bundle caller-provided modules and return generated outputs using plugins that resolve and supply their source text.

- Alternatively, accept a caller-provided filesystem in the browser build and use it for local module access and plugin filesystem requests. This enables file-based module resolution with the supplied files.

- Without supplied module access, refuse an unresolved entry as an unresolved-entry failure. If a plugin resolves a module but neither supplies its text nor provides a filesystem, refuse loading it as unavailable filesystem access, identifying the module.
