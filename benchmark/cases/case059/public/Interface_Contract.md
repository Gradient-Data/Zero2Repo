# Interface Contract

Use the Node.js package import `velora` from the project directory, with named exports `velora` and `watch`.

Invoke the command as `node dist/bin/velora`, with the caller's project as the working directory. Source and destination arguments can be relative to that directory.

Source, configuration, generated JavaScript and source-map JSON files use UTF-8 text (`utf8`). Binary assets use bytes.

The filename extensions named for local module resolution are `.mjs` for ES modules and `.js` for JavaScript.

## `velora/parseAst`

The module `velora/parseAst` provides named exports `parseAst` and `parseAstAsync`.

## `parseAst`

`parseAst(source: string, options?: {allowReturnOutsideFunction?: boolean, jsx?: boolean})` returns a `ProgramNode` syntax-tree object synchronously.

Parsing refusal throws an error object with `code: 'PARSE_ERROR'` and integer `pos`, the source offset of the syntax failure.

## `parseAstAsync`

`parseAstAsync(source: string, options?: {allowReturnOutsideFunction?: boolean, jsx?: boolean})` returns a Promise, exposing `then`, resolving to a `ProgramNode`.

Parsing refusal is caught at invocation or while awaiting the request. The error object has `code: 'PARSE_ERROR'` and integer `pos`, the source offset of the syntax failure.

## `ProgramNode`

Syntax trees use ESTree objects: the root has `type: 'Program'`, `sourceType: 'module'` and `body: Node[]`. Descendants use the ESTree node-specific child fields, arrays, identifier names, literal values, operators and syntax flags. JSX uses the ESTree JSX extension.

Syntax nodes expose numeric `start` and `end` source-range fields.

ESTree node discriminants for the declaration, statement and expression shapes are `ImportDeclaration`, `ImportDefaultSpecifier`, `ImportSpecifier`, `ImportNamespaceSpecifier`, `ExportNamedDeclaration`, `ExportSpecifier`, `ExportAllDeclaration`, `ExportDefaultDeclaration`, `FunctionDeclaration`, `FunctionExpression`, `ArrowFunctionExpression`, `Identifier`, `PrivateIdentifier`, `Literal`, `ObjectPattern`, `ArrayPattern`, `AssignmentPattern`, `RestElement`, `VariableDeclaration`, `VariableDeclarator`, `ClassDeclaration`, `ClassBody`, `MethodDefinition`, `PropertyDefinition`, `StaticBlock`, `BlockStatement`, `ExpressionStatement`, `ReturnStatement`, `IfStatement`, `ForOfStatement`, `ForInStatement`, `ForStatement`, `WhileStatement`, `DoWhileStatement`, `SwitchStatement`, `SwitchCase`, `BreakStatement`, `ContinueStatement`, `TryStatement`, `ThrowStatement`, `CatchClause`, `BinaryExpression`, `LogicalExpression`, `AssignmentExpression`, `UpdateExpression`, `UnaryExpression`, `MemberExpression`, `CallExpression`, `NewExpression`, `ChainExpression`, `ConditionalExpression`, `AwaitExpression`, `YieldExpression`, `ImportExpression`, `ArrayExpression`, `ObjectExpression`, `Property`, `SpreadElement`, `TemplateLiteral`, `TemplateElement`, `ThisExpression` and `Super`.

Their node-specific fields use these ESTree forms:

| Shape | Fields |
| --- | --- |
| Identifiers and literals | `name: string`; `value`: primitive literal value. |
| Imports and exports | `specifiers: Node[]`, `source: Node | null`, `local: Node`, `imported: Node`, `exported: Node`, `declaration: Node | null`. |
| Functions | `id: Node | null`, `params: Node[]`, `body: Node`, `generator: boolean`, `async: boolean`, `expression: boolean`. |
| Classes | `id: Node | null`, `superClass: Node | null`, `body: Node`; class bodies and static blocks expose `body: Node[]`. |
| Class members and object properties | `key: Node`, `value: Node | null`, `kind: string`, `computed: boolean`, `static: boolean`, `method: boolean`, `shorthand: boolean`, as applicable to the member type. |
| Variable declarations | `kind: string`, `declarations: Node[]`; declarators expose `id: Node` and `init: Node | null`. |
| Blocks | `body: Node[]`. |
| Expressions and patterns | Node-valued `left`, `right`, `object`, `property`, `callee`, `argument`, `expression` or `source`; `arguments: Node[]`, `elements: Array<Node | null>`, `properties: Node[]`; `operator: string`, `prefix: boolean`, `optional: boolean`, `computed: boolean`, `delegate: boolean`, as applicable. |
| Conditional statements and expressions | `test: Node`, `consequent: Node`, `alternate: Node | null`. |
| Loops | `body: Node`, `test: Node | null`, `init: Node | null`, `update: Node | null`, `left: Node`, `right: Node`, `await: boolean`, as applicable. |
| Switch statements and cases | `discriminant: Node`, `cases: Node[]`; cases expose `test: Node | null` and `consequent: Node[]`. |
| Exception statements | `block: Node`, `handler: Node | null`, `finalizer: Node | null`; catch clauses expose `param: Node | null` and `body: Node`. |
| Return, throw, break and continue statements | `argument: Node | null` or `label: Node | null`, according to the statement type. |
| Templates | `quasis: Node[]`, `expressions: Node[]`; template elements expose `tail: boolean` and `value.cooked: string | null`. |

Here `Node` means another ESTree node object. Field applicability follows the ESTree discriminant.

JSX node discriminants are `JSXElement`, `JSXOpeningElement`, `JSXClosingElement`, `JSXFragment`, `JSXOpeningFragment`, `JSXClosingFragment`, `JSXIdentifier`, `JSXMemberExpression`, `JSXAttribute`, `JSXSpreadAttribute`, `JSXExpressionContainer` and `JSXText`. Elements expose `openingElement`, `closingElement` (a node or null) and `children: Node[]`; fragments expose `openingFragment`, `closingFragment` and `children`. Opening elements expose `name: Node`, `attributes: Node[]` and `selfClosing: boolean`; closing elements expose `name: Node`. JSX identifiers expose `name: string`; member names expose `object: Node` and `property: Node`. Attributes expose `name: Node` and `value: Node | null`; spread attributes expose `argument: Node`; expression containers expose `expression: Node`; text nodes expose `value: string`.

## `InputOptions`

Build settings are a JavaScript object. `input` is a module-identity string, an array of identity strings, or an object mapping entry names to identity strings.

`plugins` accepts plugin objects, nested arrays and Promises for these forms, along with `false`, `null` and `undefined` entries.

`external` accepts an array of identity strings, a RegExp, or `(id, importer, isResolved) => boolean`. The callback receives the dependency identity, importing identity or undefined, and whether the identity is resolved.

`preserveSymlinks` and `shimMissingExports` are Boolean choices.

`context` is a JavaScript expression string. `moduleContext` is an identity-to-expression object or `(id) => string | undefined`.

`makeAbsoluteExternalsRelative` is a Boolean or the policy token `'ifRelativeSource'`.

`cache` accepts a previous build's reusable state object or `false`.

`fs` accepts the caller-provided asynchronous filesystem interface `VeloraFsModule`.

`onLog(level, log, defaultHandler)` receives a severity string, diagnostic object, and `defaultHandler(level, log)`; forwarding also accepts severity `'error'`. `onwarn(log, defaultHandler)` receives a warning object and `defaultHandler(log)`.

`logLevel` uses `'debug'`, `'info'`, `'warn'` or `'silent'`. `strictDeprecations` is Boolean.

`preserveEntrySignatures` uses `'strict'`, `'allow-extension'`, `'exports-only'` or `false`.

`treeshake` accepts a Boolean, a preset string or an options object. Preset spellings are `'recommended'`, `'safest'` and `'smallest'`; the object selects one through `preset`.

The `treeshake` object exposes `annotations: boolean`, `correctVarValueBeforeDeclaration: boolean`, `manualPureFunctions: string[]`, `propertyReadSideEffects: boolean | 'always'`, `tryCatchDeoptimization: boolean` and `unknownGlobalSideEffects: boolean`.

`treeshake.moduleSideEffects` accepts a Boolean, `'no-external'`, an identity-string array, or `(id, isExternal) => boolean`.

Purity annotation comment markers are `@__PURE__`, `#__PURE__`, `@__NO_SIDE_EFFECTS__` and `#__NO_SIDE_EFFECTS__`.

`jsx` accepts `false`, a preset string or an options object. Preset spellings are `'react'`, `'react-jsx'`, `'preserve'` and `'preserve-react'`. Object fields are string-valued `preset`, `mode`, `factory`, `fragment`, `importSource` and `jsxImportSource`; `mode` uses `'classic'`, `'automatic'` or `'preserve'`.

## `velora`

`velora(options)`, exported from `velora`, returns a Promise resolving to a `VeloraBuild`. Its argument is the build-settings object described by `InputOptions`.

Build failure throws at invocation or rejects the Promise with an `Error`, carrying structured diagnostic fields when present.

## `VeloraBuild`

`generate(outputOptions)` and `write(outputOptions)` return Promises resolving to a `VeloraOutput`. Their argument is the object described by `OutputOptions`.

`write` delivers each returned output at its `fileName` under the destination directory, or the parent of the destination file. Chunk files contain `code`; asset files contain `source`.

`close(): Promise<void>` exposes completion of closing. Boolean `closed` reports the build's closed state.

`cache` is a reusable build-state object or undefined. `watchFiles` is a string array of registered build-dependency identities.

Output-request failures throw or reject with an `Error` carrying diagnostic fields, rather than returning a successful output object.

## `OutputOptions`

Output settings are a JavaScript object. `format` uses `'es'`, `'cjs'`, `'amd'`, `'iife'`, `'umd'` or `'system'`. `file` and `dir` are destination-path strings.

`name` is a global namespace string, including dotted namespace syntax. `globals` is a dependency-identity-to-global-name object.

`extend`, `noConflict`, `externalLiveBindings`, `freeze`, `dynamicImportInCjs`, `externalImportAttributes` and `externalImportAssertions` are Boolean choices. `esModule` is a Boolean namespace-marker choice.

`interop` is a token or `(id) => token`; spellings are `'default'`, `'esModule'`, `'auto'`, `'compat'` and `'defaultOnly'`. `exports` uses `'auto'`, `'default'`, `'named'` or `'none'`.

`paths` is an identity-to-specifier object or `(id) => string`. `importAttributesKey` supplies the import-attribute keyword string `'with'`.

`banner`, `footer`, `intro` and `outro` are text strings or callbacks returning text or Promises for text. `plugins` supplies output plugin objects. `generatedCode` uses `'es5'` or `'es2015'`; `strict`, `compact` and `validate` are Boolean choices.

`entryFileNames` and `chunkFileNames` accept a naming-pattern string or `(info) => string`, with callback fields `name: string` and `isEntry: boolean`. `assetFileNames` accepts a pattern string or `(info) => string`, with `names: string[]` containing supplied asset names.

Naming patterns use `[name]` for a name, `[hash]` for a content identity, and `[extname]` for an asset extension including its dot. Patterns can include directory components.

`inlineDynamicImports`, `preserveModules` and `onlyExplicitManualChunks` are Boolean choices. `preserveModulesRoot` is a source-root path string. `manualChunks` is a group-name-to-identity-array object or `(id, {getModuleInfo, getModuleIds}) => string | undefined`; its callback receives the module-inspection functions.

`sourcemap` accepts a Boolean or `'inline'` or `'hidden'`. `sourcemapFile` and `sourcemapBaseUrl` are strings. `sourcemapFile` supplies the generated-JavaScript path used to locate source paths in the map; its callback map path has the form `<sourcemapFile>.map`. `sourcemapFileNames` controls the delivered map filename. `sourcemapFileNames` is a naming-pattern string. `sourcemapExcludeSources` and `sourcemapDebugIds` are Boolean choices.

`sourcemapPathTransform(sourcePath, mapPath) => string` receives the source path relative to the map location and the full map path. `sourcemapIgnoreList` is `false` or `(sourcePath, mapPath) => boolean`; its callback receives a source path as represented in the map and the map path.

Ordinary entry filenames have the form `<entry-name>.js`. In module-preserving output, source-relative directory components identify the delivered layout and source module filenames use the `.js` extension.

## `VeloraOutput`

The result is `{output: Array<OutputChunk | OutputAsset>}`. A chunk record has `type: 'chunk'`; an asset record has `type: 'asset'`.

Chunk fields read by callers are:

| Field | Form and meaning |
| --- | --- |
| `code` | String containing generated JavaScript, or JavaScript with preserved JSX. |
| `fileName` | Output-relative filename, including directory components. |
| `name` | Chunk name. |
| `isEntry` | Boolean entry-chunk marker. |
| `facadeModuleId` | Facade source-module identity string, or null. |
| `exports` | Array of exported-name strings. |
| `imports` | Array of static dependency identities: output-relative filenames for generated chunks and dependency identifiers for externals. |
| `dynamicImports` | Array of dynamic dependency identities in the same form. |
| `implicitlyLoadedBefore` | Array of filenames of chunks implicitly loaded after this chunk. |
| `modules` | Object keyed by included source-module identity. Each value exposes `renderedExports: string[]` and `removedExports: string[]`, identifying retained and removed exported bindings. |
| `map` | Generated source-map object, prebuilt source-map JSON description, or null. |

Asset records expose `fileName: string` and `source: string | Uint8Array`, identifying the delivered path and content.

Generated code exposes caller-defined exports through the selected runtime: native ES module namespaces; CommonJS `module.exports` and `exports` with dependencies loaded through `require`; AMD `define` with `define.amd`; the selected global namespace for IIFE or UMD; or SystemJS `System.register` modules. Named exports use their export-name properties, including `default` when represented as a named property. A direct default value is returned as the runtime's module value. Namespace identification uses the property `__esModule`. The UMD restoration method is `noConflict()`.

Module metadata references use `import.meta.url` and property access on `import.meta`. Emitted-file references use `import.meta.VELORA_FILE_URL_<referenceId>` for a URL string and `import.meta.VELORA_FILE_URL_OBJ_<referenceId>` for a URL object.

Runtime module-URL access uses the host's public environment. A CommonJS host exposes `URL`, `__filename` and `require`; an AMD host supplies the `module` dependency with a `uri` property. Script hosts expose `URL` and `document` with `currentScript.src`, `currentScript.tagName` and `baseURI`.

## `Plugin`

A plugin is an object with optional string fields `name` and `cacheKey`, and callback members described below. Hook functions execute with their plugin context as `this`.

`resolveId(source, importer, options)` receives a module reference, an importer identity or undefined, and an object exposing `attributes`, `importerAttributes` and `custom`. Attributes are string-to-string objects; custom information is a caller-supplied object. Its result is a string identity, `false`, `null`, undefined, or a resolution object.

Resolution objects expose `id: string` and optional `external: boolean | 'absolute' | 'relative'`, `attributes: Record<string,string>`, `meta: object`, `moduleSideEffects: boolean | 'no-treeshake'`, and `syntheticNamedExports: boolean | string`.

`load(id)` returns source text, a source-description object, null or undefined. `transform(code, id)` receives source text and identity, and returns replacement text, a source-description object, null or undefined. Descriptions expose `code: string` and optional `map`, `meta`, `moduleSideEffects` and `syntheticNamedExports`. Transform descriptions additionally accept `attributes: Record<string,string>`. A map contribution is a source-map JSON object or null.

`resolveId`, `load` and `transform` hooks may be objects with `handler`, `order` and `filter`. `order` uses `'pre'` or `'post'`. Identity filters use `filter.id`, accepting one selector, an array, or `{include, exclude}`. Resolution selectors are RegExp objects; load and transform selectors can also be path-pattern strings. Transform source filters use `filter.code` with literal strings or RegExp objects in the same selector structure.

`options(options)` and `outputOptions(options)` receive mutable build and output settings respectively, returning a replacement settings object, null or undefined.

`buildStart()`, `buildEnd(error?)`, `closeBundle(error?)` and `closeWatcher()` are lifecycle callbacks. Failure arguments are Error objects; the build-completion success argument is undefined. `moduleParsed(info)` receives a `ModuleInfo` object. `shouldTransformCachedModule()` returns a Boolean or null or undefined.

`banner`, `footer`, `intro` and `outro` are text strings or callbacks returning text. `renderStart()` is an output lifecycle callback. `renderChunk(code, chunk)` receives generated text and a chunk description and returns replacement text, `{code: string, map?: SourceMapInput}`, null or undefined. `renderError(error)` receives the rendering failure.

`generateBundle(options, bundle)` and `writeBundle(options, bundle)` receive output settings and an object keyed by filename, with chunk and asset records as its values. The bundle records are mutable. `augmentChunkHash(chunk)` receives a chunk description, exposing `isEntry`, and returns a string contribution.

`resolveDynamicImport(specifier, importer)` receives a string or ESTree expression node and the importing module identity. It returns the resolution-result forms of `resolveId`. `renderDynamicImport(info)` exposes `targetModuleId: string | null` and `format: string` and returns `{left: string, right: string}` or null or undefined.

`resolveImportMeta(property)` receives a property-name string and returns a replacement JavaScript-expression string or null or undefined. `resolveFileUrl(info)` receives `referenceId`, `fileName`, `chunkId`, `moduleId`, `format` and `relativePath`, all strings; its result is a replacement JavaScript-expression string or null or undefined. `relativePath` expresses the emitted file's path relative to the containing chunk.

`onLog(level, log)` receives a severity and diagnostic object, returning `false`, null or undefined.

Resolution, loading, source transformation, build lifecycle, module observation, chunk rendering, bundle generation, post-write, and text-addition callbacks accept asynchronous contributions via a returned Promise.

## `PluginContext`

`resolve(source: string, importer?: string, options?: {skipSelf?: boolean, custom?: object})` returns a Promise for a resolution object exposing `id: string`, or null. `load({id: string})` returns a Promise for module information.

`getModuleIds()` returns an iterator of module identities. `getModuleInfo(id)` returns module information or null. `getWatchFiles()` returns a string array of registered dependency identities. `addWatchFile(id)` registers a file or directory identity.

`parse(source: string)` returns a Program syntax-tree object. Within a transform callback, `getCombinedSourcemap()` returns a source-map object. The context's `fs` exposes the supplied filesystem, and `cache` exposes `PluginCache`.

`debug(log)`, `info(log)`, `warn(log)` and `error(log)` accept a diagnostic object or text. In a source transform, `warn(log, pos)` and `error(log, pos)` also accept a numeric source position. Object diagnostics supply `code` and `message`; originating plugin codes are exposed to callers through `pluginCode`.

`emitFile(descriptor)` returns a string reference identity. `getFileName(referenceId)` returns the associated output filename. `setAssetSource(referenceId, source)` supplies text or Uint8Array content.

Asset descriptors have `type: 'asset'` and optional `name: string`, `fileName: string`, `source: string | Uint8Array`, `needsCodeReference: boolean`, and `originalFileName: string`.

Chunk descriptors have `type: 'chunk'`, `id: string`, optional `name: string`, and optional `implicitlyLoadedAfterOneOf: string[]`. Prebuilt descriptors have `type: 'prebuilt-chunk'`, `fileName: string`, `code: string`, optional `exports: string[]` and optional `map`, a source-map JSON object.

## `PluginCache`

`get(key: string)` returns the stored value or undefined; `has(key: string)` returns Boolean presence; `set(key: string, value)` stores a value; `delete(key: string)` returns a Boolean indicating removal.

## `ModuleInfo`

A module-information object exposes:

| Field | Form and meaning |
| --- | --- |
| `id` | Module-identity string. |
| `code` | Source-text string, or null. |
| `ast` | Program syntax-tree object, or null. |
| `exports` | Export-name string array, or null. |
| `importedIds` | Static dependency-identity array. |
| `dynamicallyImportedIds` | Dynamic dependency-identity array. |
| `importers` | Static importer-identity array. |
| `dynamicImporters` | Dynamic importer-identity array. |
| `isEntry` | Boolean entry status. |
| `isExternal` | Boolean external status. |
| `isIncluded` | Boolean output inclusion status, or null. |
| `attributes` | String-to-string import-attribute object. |
| `syntheticNamedExports` | Boolean or export-name string describing the synthetic-export selection. |
| `meta` | Plugin-supplied metadata object. |

## `VeloraFsModule`

The caller-supplied filesystem uses asynchronous methods returning Promises:

| Method | Result |
| --- | --- |
| `readFile(path, encoding)` | Text for `'utf8'`; bytes when no encoding is supplied. |
| `realpath(path)` | Resolved path string. |
| `lstat(path)` | Object with Boolean-returning methods `isFile()`, `isDirectory()` and `isSymbolicLink()`. |
| `readdir(path)` | Array of directory-entry name strings. |
| `mkdir(path)` | Completion of directory creation. |
| `writeFile(path, data)` | Completion of writing text or bytes. |

Paths are strings.

## `SourceMap`

Source-map JSON fields are `version: number` identifying the map-format revision, `sources: string[]`, `sourcesContent?: Array<string | null>`, `names: string[]` and `mappings: string` containing encoded source-position mappings. Generated source-map objects expose `toString()` returning this JSON text.

`x_google_ignoreList`, when present, is an array of indices into `sources`. `debugId`, when present, is a string identifier associating the map with generated code.

External map output is an asset containing JSON text, identified by its returned `fileName`; the ordinary companion naming form is `<chunk fileName>.map`. Discovery in JavaScript uses a separate line `//# sourceMappingURL=<reference>`. Inline references use `data:application/json;charset=utf-8;base64,<base64 JSON bytes>`. A debug identifier is carried by a separate line `//# debugId=<identifier>`.

With `sourcemapBaseUrl`, the discovery reference is the absolute URL obtained by resolving the delivered map filename's basename against that URL.

## `VeloraLog`

Diagnostics are objects and request failures are Error objects with diagnostic fields. The diagnostic fields read by callers are:

| Field | Form and meaning |
| --- | --- |
| `code` | Diagnostic category string. |
| `pluginCode` | Original code supplied by a plugin. |
| `plugin` | Responsible plugin name string. |
| `hook` | Responsible hook-name string. |
| `id` | Affected or importing module-identity string. |
| `exporter` | Referenced or exporting module-identity string. |
| `binding` | Referenced export-name string. |
| `ids` | Array of involved module-identity strings; a cycle includes its closing identity. |
| `names` | Array of requested export-name strings. |
| `pos` | Numeric source offset. |
| `loc` | Object with `file: string`, `line: number` and `column: number`; lines are one-based and columns zero-based. |
| `message` | Human-readable explanation carrying the affected entry identity, unknown setting names, conflicting filename or rejected output name when that information is conveyed by the message. |

Namespace-conflict warnings expose the conflicting export name in `binding` and the contributing module identities in `ids`.

Permission-denied filesystem failures carry `code: 'EACCES'` and `path: string` for the affected path. Browser filesystem-unavailable failures expose `watchFiles: string[]` containing affected module identities.

`ALREADY_CLOSED` is the diagnostic category label for closed-build use.

`ANONYMOUS_PLUGIN_CACHE` is the diagnostic category label for unnamed plugin storage.

`ASSET_NOT_FOUND` is the diagnostic category label for assigning asset content through an unknown emitted-file reference.

`ASSET_SOURCE_ALREADY_SET` is the diagnostic category label for already supplied asset content.

`ASSET_SOURCE_MISSING` is the diagnostic category label for missing asset content.

`CHUNK_INVALID` is the diagnostic category label for generated JavaScript validation.

`CIRCULAR_DEPENDENCY` is the diagnostic category label for module cycle.

`DEPRECATED_FEATURE` is the diagnostic category label for deprecated facility.

`DUPLICATE_PLUGIN_NAME` is the diagnostic category label for duplicate plugin storage identity.

`FILE_NAME_CONFLICT` is the diagnostic category label for emitted filename conflict.

`FILE_NAME_OUTSIDE_OUTPUT_DIRECTORY` is the diagnostic category label for output destination containment.

`FILE_NOT_FOUND` is the diagnostic category label for unknown emitted-file reference.

`ILLEGAL_REASSIGNMENT` is the diagnostic category label for imported binding modification.

`INCONSISTENT_IMPORT_ATTRIBUTES` is the diagnostic category label for inconsistent import attributes.

`INVALID_ANNOTATION` is the diagnostic category label for annotation position.

`INPUT_HOOK_IN_OUTPUT_PLUGIN` is the diagnostic category label for build hook in an output plugin.

`INVALID_CHUNK` is the diagnostic category label for manual chunk assignment.

`INVALID_EXPORT_OPTION` is the diagnostic category label for output export selection.

`INVALID_OPTION` is the diagnostic category label for invalid settings.

`INVALID_TLA_FORMAT` is the diagnostic category label for top-level asynchronous output compatibility.

`MISSING_CONFIG` is the diagnostic category label for configuration availability.

`MISSING_EXPORT` is the diagnostic category label for missing binding export.

`MISSING_GLOBAL_NAME` is the diagnostic category label for external global name.

`MISSING_IMPLICIT_DEPENDANT` is the diagnostic category label for implicit entry predecessor.

`MISSING_JSX_EXPORT` is the diagnostic category label for JSX runtime export.

`MISSING_NAME_OPTION_FOR_IIFE_EXPORT` identifies both the warning for exported IIFE output without a bundle name and the error for exported UMD output without one.

`MISSING_OPTION` is the diagnostic category label for required setting.

`MIXED_EXPORTS` is the diagnostic category label for mixed named and default export presentation.

`NAMESPACE_CONFLICT` is the diagnostic category label for conflicting namespace export.

`NON_EXTERNAL_SOURCE_PHASE_IMPORT` is the diagnostic category label for bundled source-phase import.

`NO_FS_IN_BROWSER` is the diagnostic category label for browser filesystem availability.

`PARSE_ERROR` is the diagnostic category label for source syntax.

`PLUGIN_ERROR` is the diagnostic category label for plugin failure. Errors from plugin callbacks carry this category, the originating plugin in `plugin`, the callback name in `hook`, and an originating error code in `pluginCode`.

Strict-deprecation rejection of a transform's returned import attributes identifies the contributing plugin and transform hook through `PLUGIN_ERROR` with `pluginCode: 'DEPRECATED_FEATURE'`; strict rejection of a deprecated output setting uses `DEPRECATED_FEATURE` directly.

`PLUGIN_WARNING` is the diagnostic category label for a plugin-originated warning.

`EXTERNAL_MODULES_CANNOT_BE_TRANSFORMED_TO_MODULES` is the diagnostic category label for an external module selected in a manual chunk group.

`SOURCE_PHASE_FORMAT_UNSUPPORTED` is the diagnostic category label for source-phase output compatibility.

`SOURCEMAP_BROKEN` is the diagnostic category label for plugin source-map contribution.

`SYNTHETIC_NAMED_EXPORTS_NEED_NAMESPACE_EXPORT` is the diagnostic category label for synthetic-export namespace.

`UNEXPECTED_NAMED_IMPORT` is the diagnostic category label for interoperability named binding.

`UNKNOWN_OPTION` is the diagnostic category label for unrecognized setting name.

`UNRESOLVED_ENTRY` is the diagnostic category label for entry resolution.

`UNRESOLVED_IMPORT` is the diagnostic category label for dependency resolution.

`VALIDATION_ERROR` is the diagnostic category label for descriptor or filename validation, assigning asset content to a known non-asset reference, or supplying an invalid asset-source type.

Default API presentation sends `warn` diagnostics to `stderr` and `info` and `debug` diagnostics to `stdout`. The presented text carries the diagnostic's supplied message.

## `velora/getLogFilter`

The module `velora/getLogFilter` provides the named export `getLogFilter`.

## `getLogFilter`

`getLogFilter(filters: string[])` returns a predicate `(log) => boolean` accepting a diagnostic object.

Filter syntax is `<property>:<pattern>`. A dot separates nested property components; `*` is the wildcard token; a leading `!` on a conjunct is negation; `&` separates conjuncts within a filter. Array elements are alternative filters. A pattern can itself contain `:` after the property separator.

## `velora/loadConfigFile`

The module `velora/loadConfigFile` provides the named export `loadConfigFile`.

## `loadConfigFile`

`loadConfigFile(fileName: string, commandOptions?: object)` returns a Promise resolving to `{options: object[], warnings: {count: number, warningOccurred: boolean}}`. Each settings object exposes `input` and an `output` array of output-settings objects, including their `format` field. Warning count is the number of collected warnings; `warningOccurred` records whether a warning occurred.

`commandOptions` carries command-choice keys, including `input`, `format`, `silent`, `configPlugin` and `bundleConfigAsCjs`, and caller-defined keys delivered to a configuration-producing callback. `configPlugin` is a plugin module specifier string and `bundleConfigAsCjs` is Boolean.

The file named by `fileName` is configuration source: ES modules expose `export default`, while CommonJS modules expose `module.exports`. The exported value is a build-settings object, an array of such objects, a Promise for those forms, or a function `(commandOptions) => settings | settings[] | Promise<settings | settings[]>`. A settings object's `output` is an output-settings object or an array of them.

Failures are rejected requests with Error objects. Module lookup failure carries `code: 'ERR_MODULE_NOT_FOUND'`; absent usable configuration carries `code: 'MISSING_CONFIG'`; configuration syntax failure is a `SyntaxError`. A caller-thrown evaluation error retains its `code` and `message`.

## `watch`

`watch(config)`, exported from `velora`, returns a `VeloraWatcher` directly. `config` is one build-settings object or an array of them, each with `output` as one output-settings object or an array.

Per-configuration `watch` is `false` or an object with `include` and `exclude` path-pattern strings, `buildDelay: number` expressed in milliseconds, `skipWrite: boolean`, and `onInvalidate(id)`, a callback receiving a changed module-identity string.

## `VeloraWatcher`

`on(eventName, listener)` subscribes to `'event'`, `'change'` or `'close'`. A listener can return void or a Promise for completion. `close(): Promise<void>` exposes watcher closure.

The `event` listener receives an object distinguished by `code`:

| Code | Payload read by callers |
| --- | --- |
| `START` | Run-start notification. |
| `BUNDLE_START` | `input`: configured input; `output: string[]`: absolute destination paths. |
| `BUNDLE_END` | `input`, `output` in the same form; `result`: build result for further output requests. |
| `END` | Run-completion notification. |
| `ERROR` | `error`: Error object describing the failure. |

The `change` listener receives `(id: string, details: {event: 'create' | 'update' | 'delete'})`, identifying the changed file by its absolute path. The `close` listener has no arguments.

## `dist/bin/velora`

Command syntax is `node dist/bin/velora [entries] [options]`. An entry argument is a path or `<entry-name>=<path>`; multiple entry arguments are accepted.

The command options used here are:

| Option | Argument form |
| --- | --- |
| `--config <path>` | Configuration source file. |
| `--input <path>` | Entry source path. |
| `--format <format>` | Output-format token. |
| `--file <path>` | Output file path. |
| `--dir <path>` | Output directory path. |
| `--plugin <specifier>[=<settings>]` | File or installed-plugin specifier, optionally followed by a JavaScript settings expression. |
| `--configPlugin <specifier>` | Configuration plugin specifier. |
| `--bundleConfigAsCjs` | Boolean command switch. |
| `--environment <assignments>` | Repeatable comma-separated `<name>` or `<name>:<value>` entries; the first colon separates name from value. |
| `--sourcemap [<mode>]` | Map switch, optionally followed by `inline` or `hidden`. |
| `--stdin=<extension>` | Virtual source extension for stdin. |
| `--no-stdin` | Boolean command switch. |
| `--failAfterWarnings` | Boolean command switch. |
| `--silent` | Boolean command switch. |
| `--waitForBundleInput` | Boolean command switch. |
| `--watch` | Boolean command switch. |

Configuration-producing callbacks receive caller-defined command arguments by their argument-key names. Plugin modules supplied by path or installed package may expose a CommonJS `module.exports` factory `(settings) => plugin`. Installed-plugin resolution accepts `NODE_PATH`.

Stdin source is selected with the entry or import specifier `-`; it is passed as text through `stdin`.

Generated command output is JavaScript text on `stdout`; disk-output invocations leave `stdout` empty. Disk output consists of files under the requested destination. `stderr` carries progress and diagnostic text.

Successful one-shot completion exits `0`; unsuccessful completion exits `1` and reports diagnostic text on `stderr`.

Warning presentation carries a line beginning `(!) ` followed by diagnostic text. Configuration syntax diagnostics carry the label `SyntaxError:`; missing configuration diagnostics identify the configuration path, and caller-thrown configuration failures carry the supplied error message.

For plain diagnostic presentation, the environment accepts `FORCE_COLOR=0` and `NO_COLOR=1`. `VELORA_FILTER_LOGS` carries comma-separated diagnostic filters; an empty string supplies no environment filter. Configuration evaluation receives caller-supplied environment values through `process.env`.

Watch notification options are `--watch.onStart <command>`, `--watch.onBundleStart <command>`, `--watch.onBundleEnd <command>`, `--watch.onEnd <command>` and `--watch.onError <command>`. Each argument is a shell-command string for the corresponding lifecycle notification.

## `browser/dist/velora.browser.js`

The browser script is `browser/dist/velora.browser.js`, served as `velora.browser.js`. Loading it exposes `window.velora.velora(options)`. This returns a Promise for a build supporting `generate({format: 'es'})` and `close()`, with the same output-record shell.

Browser build settings expose `input`, `plugins` and `fs`; plugin callbacks use the same resolution, loading and filesystem signatures. Failures reject with structured Error objects.
