# Interface Contract

The product root contains the executable `velnora` and the Node package `./npm/velnora`. Run the executable with the caller's project as its working directory. Node clients load the package with `require('./npm/velnora')`; the relative package path is interpreted from the product root.

Browser clients load `./npm/velnora-wasm/lib/browser.js`, which exposes the global `velnora`, and supply `./npm/velnora-wasm/velnora.wasm` as the WebAssembly resource. Go clients import `github.com/velnora-maintainers/velnora/pkg/api` from the product's Go module.

Source text and textual files use UTF-8. Generated source delivered directly by the command goes to `stdout`; diagnostics and command-line size reports go to `stderr`. Command success has exit status `0`; a rejected command has exit status `1`. A failed single-source command has no generated source on stdout. Programmatic source results are returned through their API values.

## `velnora`

### Command
`velnora [<entry> ...] [<option> ...]` accepts entry paths as positional arguments and source bytes through stdin. Output destinations and the metadata destination are caller-supplied paths.

| Option syntax | Argument form |
| --- | --- |
| `--target=<target>` | Target string |
| `--loader=<loader>` | Supplied-source interpretation string |
| `--log-level=<level>` | Diagnostic visibility string |
| `--log-limit=<count>` | Decimal integer |
| `--outfile=<path>` | Output file path |
| `--outdir=<path>` | Output directory path |
| `--bundle` | Switch |
| `--splitting` | Switch |
| `--platform=<platform>` | Platform string |
| `--format=<format>` | Module-format string |
| `--out-extension:<extension>=<extension>` | Source and output extensions |
| `--charset=<charset>` | Character-set string |
| `--metafile=<path>` | Metadata JSON destination |
| `--sourcemap` | Source-map switch |
| `--sourcemap=<mode>` | Source-map delivery string |
| `--legal-comments=<mode>` | Legal-comment delivery string |
| `--mangle-props=<pattern>` | Regular-expression text |
| `--reserve-props=<pattern>` | Regular-expression text |
| `--color=false` | Disable terminal color escapes |
| `--analyze` | Size report |
| `--analyze=verbose` | Detailed size report |
| `--watch` | Watch invocation |
| `--watch=forever` | Persistent watch invocation |

### Printed diagnostics
Severity labels are `[ERROR]`, `[WARNING]`, and `[DEBUG]`. A source location carries `<file>:<line>:` with a one-based decimal source line; anonymous command input is labeled `<stdin>`. Category labels use `[<id>]`, including `[missing-source-map]`. Configuration diagnostics carry the offending option or choice identity and have no source-location field. Diagnostic text carries the error or warning information and associated source or dependency identities. Diagnostic sentences are human-readable text.

For a report containing warnings and no errors, the omitted-warning summary is a stderr line of the form `<shown> of <total> warnings shown` followed optionally by horizontal whitespace and human-readable explanation. Both fields are decimal integers: `<shown>` counts the warning records printed and `<total>` counts all warning records. A complete warning report has no omitted-warning summary line.

## `transform`

`transform(input, options?) -> Promise<TransformResult>` is a JavaScript export of the Node package and browser global. `input` is a string or Uint8Array; the optional options object has the TransformOptions shape. Source-processing failures reject with an Error carrying `errors`, a nonempty array of Message records. An initialization failure can throw Error synchronously or return a Promise rejected with Error.
An unsupported invocation may reject with Error without a diagnostic array.

## `transformSync`

`transformSync(input, options?) -> TransformResult` is a Node package export. `input` is a string or Uint8Array and options has the TransformOptions shape. Source-processing failures throw an Error carrying a nonempty `errors` array of Message records. An unsupported invocation can throw an Error without that diagnostic array.

## `build`

`build(options) -> Promise<BuildResult>` is a JavaScript export of the Node package and browser global. The argument has the BuildOptions shape. A build failure rejects with an Error carrying a nonempty `errors` array of Message records. Generated filesystem outputs use the paths represented by the output configuration.
A runtime missing-module failure from a generated runtime-selected dependency is thrown or rejects the runtime request with an object exposing `message: string`.

## `buildSync`

`buildSync(options)` is a Node package export accepting the BuildOptions shape. A rejected build throws an Error carrying a nonempty `errors` array of Message records.

## `context`

`context(options) -> Promise<BuildContext>` is a Node package export accepting BuildOptions. A rejected creation rejects with Error. The resolved value exposes the BuildContext methods.

## `initialize`

`initialize(options) -> Promise<void>` is exposed on the browser global. Its options object accepts `worker: boolean` and `wasmURL: string`; wasmURL is the resource URL. Initialization refusal can throw Error synchronously or return a Promise rejected with Error.

## `CommonOptions`

JavaScript build and transform option objects share these optional fields:

| Fields | Type and information |
| --- | --- |
| `target` | string or string[]; compatibility target designations |
| `supported` | object from syntax-feature names to booleans |
| `format` | string; module-format designation |
| `globalName` | string; exported global access expression |
| `platform` | string; platform designation |
| `jsx` | string; JSX mode designation |
| `jsxFactory`, `jsxFragment` | strings naming factory and fragment expressions |
| `jsxImportSource` | string naming the runtime package source |
| `jsxDev`, `jsxSideEffects` | booleans |
| `define` | object from global-reference names to strings containing replacement expressions |
| `drop`, `dropLabels`, `pure` | string arrays identifying removals, labels, or pure callees |
| `minify`, `minifyWhitespace`, `minifyIdentifiers`, `minifySyntax` | booleans |
| `keepNames`, `treeShaking`, `ignoreAnnotations` | booleans |
| `mangleProps`, `reserveProps` | RegExp values selecting or reserving property names |
| `mangleQuoted` | boolean |
| `mangleCache` | object from original property names to replacement strings or false |
| `sourcemap` | boolean or string naming source-map delivery |
| `sourceRoot` | string; source-reference base |
| `sourcesContent` | boolean |
| `legalComments` | string naming comment delivery |
| `charset` | string naming output character representation |
| `logLevel` | string naming diagnostic visibility |
| `logLimit` | number; printed diagnostic count limit |
| `logOverride` | object from diagnostic category identifiers to severity strings |
| `tsconfigRaw` | object with the project-configuration shape |

The property-name assignment object returned as `mangleCache` uses the same string-or-false value shape.

The environment-mode reference is `process.env.NODE_ENV`.

Named entries in the `supported` object are `arrow`, `exponent-operator`, `object-rest-spread`, `optional-chain`, `nullish-coalescing`, `logical-assignment`, `async-await`, `class-field`, `class-static-field`, `class-private-field`, `class-static-blocks`, `const-and-let`, `function-name-configurable`, `nesting`, `hex-rgba`, `modern-rgb-hsl`, `hwb`, `inset-property`, `media-range`, `gradient-double-position`. Each entry has a boolean value.

## `BuildOptions`

The JavaScript build and context argument is an object containing common options and these optional fields:

| Fields | Type and information |
| --- | --- |
| `absWorkingDir` | string; absolute project working-directory path |
| `entryPoints` | array of path strings or objects with `in: string` and `out: string` |
| `stdin` | object containing `contents: string`, optional `loader: string`, `sourcefile: string`, `resolveDir: string` |
| `bundle`, `splitting`, `write`, `allowOverwrite`, `preserveSymlinks` | booleans |
| `outfile`, `outdir`, `outbase` | strings naming output file, output directory, and directory base |
| `outExtension` | object from source extensions to output extensions |
| `entryNames`, `assetNames`, `chunkNames` | naming-template strings |
| `publicPath` | string; generated-reference URL prefix |
| `loader` | object from file extensions to content-interpretation strings |
| `external`, `resolveExtensions`, `mainFields`, `conditions`, `nodePaths`, `inject` | arrays of strings |
| `packages` | string; package-dependency handling designation |
| `alias` | object from dependency names to replacement paths |
| `tsconfig` | string; project-configuration file path |
| `banner`, `footer` | objects with `js` and `css` string fields |
| `metafile` | boolean |
| `plugins` | array of plugin registration objects |

Naming templates use `[dir]`, `[name]`, `[hash]`, and `[ext]` placeholders for relative directory, basename, content identity, and extension respectively. Input file extensions reached through these options include `.js`, `.jsx`, `.ts`, `.tsx`, `.css`, `.module.css`, `.json`, and `.txt`. Installed package paths contain `node_modules`; directory module entries use `index.js`. Entry patterns use `*` and `**` syntax.

Generated source filenames use the entry basename with `.js` for JavaScript output or `.css` for stylesheet output. A supplied in-memory JavaScript entry uses `stdin.js` as its generated filename. A companion stylesheet uses the associated JavaScript output's basename with `.css`.

## `TransformOptions`

The JavaScript transform options object contains common options and optional `loader: string` and `sourcefile: string`. The loader identifies the supplied content interpretation; sourcefile supplies its source identity.

## `TransformResult`

The JavaScript transformation result exposes `code: string`, containing generated source, `map: string`, containing separately returned source-map JSON or an empty string, and `warnings: Message[]`. Separate legal text is carried by `legalComments: string`. Property-renaming assignments are carried by `mangleCache`, an object with replacement strings or false as values.

## `BuildResult`

The JavaScript build result exposes `errors: Message[]` and `warnings: Message[]`. In-memory files are returned in `outputFiles: OutputFile[]`. Requested metadata is carried by `metafile`, an object with the Metafile shape. Returned property-name assignments are carried by `mangleCache`, an object whose values are replacement strings or false.

## `OutputFile`

Each JavaScript in-memory output file exposes `path: string`, its absolute generated destination when an output destination is configured, `contents: Uint8Array`, its exact bytes, and `text: string`, its UTF-8 text view. Configured filesystem destinations identify the corresponding generated files.

## `Message`

JavaScript diagnostic records expose `id: string` for the category, `pluginName: string` for plugin attribution, `text: string` carrying diagnostic information, `location: object | null`, and `notes`, an array of objects with `text: string`.

Location fields are `file: string`, `line: number` (one-based source line), `column: number` (zero-based byte column), `length: number` (byte span), and `lineText: string` (source line content). A null location represents a diagnostic without a source position. Dependency diagnostics carry the requested dependency or export identity in text or notes and the importer's source position in location.

Category identifiers exposed here are `css-syntax-error`, `empty-glob`, and `missing-source-map`. Severity is carried by the containing errors or warnings collection or by a printed severity label.

A supplied sourcefile names the in-memory input in file locations. Filesystem source locations use working-directory-relative paths.

## `Plugin`

A JavaScript plugin registration is an object with `name: string` and `setup(build)`, a callback receiving PluginBuild. The registration is supplied in the build option's plugins array.

## `PluginBuild`

The object passed to JavaScript plugin setup exposes these methods:

| Method | Callback or argument shape |
| --- | --- |
| `onResolve(options, callback)` | options: `{filter: RegExp, namespace?: string}`; callback receives the resolution arguments below |
| `onLoad(options, callback)` | options: `{filter: RegExp, namespace?: string}`; callback receives the loading arguments below |
| `onStart(callback)` | callback has no arguments and returns a diagnostic description or no value |
| `onEnd(callback)` | callback receives BuildResult and returns a diagnostic description or no value |
| `onDispose(callback)` | callback has no arguments |
| `resolve(path, options)` | string path and `{kind: string, resolveDir: string}`; returns a Promise of a resolution description with `errors: Message[]` |

Resolution callback arguments expose `path: string`, `importer: string`, `namespace: string`, `kind: string`, `with: Record<string,string>` containing import attributes, and `pluginData` carrying caller data. The import-kind labels reached by callers are `entry-point`, `import-statement`, `require-call`, and `dynamic-import`. Entry arguments use an empty importer string.

A resolution description can contain `path: string`, `namespace: string`, `external: boolean`, `sideEffects: boolean`, and `pluginData`. The loading callback's read arguments are `path: string` and `pluginData`. A loading description can contain `contents: string | Uint8Array`, `loader: string`, `resolveDir: string`, `pluginData`, `watchFiles: string[]`, and `watchDirs: string[]`.

Diagnostic descriptions carry `errors` or `warnings` arrays of objects containing `text: string`. Resolution and loading callbacks may return a description, null, undefined, or a Promise of one of those values; start and completion callbacks also accept asynchronous results. Plugin failures are represented through the enclosing build's Error and Message records, with plugin attribution in pluginName and caller-supplied diagnostic information in text.

## `BuildContext`

The JavaScript session object exposes:

| Method | Return form |
| --- | --- |
| `rebuild()` | Promise of BuildResult; a rejected rebuild carries an Error with a nonempty `errors` array |
| `watch(options?)` | Promise<void>; optional object `{delay?: number}`, measured in milliseconds |
| `serve(options)` | Promise of ServeResult, accepting ServeOptions; startup refusal rejects with Error |
| `cancel()` | Promise<void> |
| `dispose()` | Promise<void> |

A rebuild requested after disposal rejects with Error. Active work settling during disposal can resolve with BuildResult or reject with an Error carrying an errors array.

Connection refusal after server disposal is a transport failure; Node HTTP clients expose it as an Error with `code: 'ECONNREFUSED'`.

## `ServeOptions`

The JavaScript serve argument is an object with optional fields:

| Fields | Type and information |
| --- | --- |
| `host` | string naming the listening host |
| `port` | number specifying the port request |
| `servedir` | string naming the static directory |
| `fallback` | string naming the HTML fallback file |
| `keyfile`, `certfile` | strings naming local PEM private-key and certificate files |
| `cors` | object with `origin: string | string[]` |
| `onRequest` | callback receiving the request record |

Request records expose `path: string`, `method: string`, `status: number`, `remoteAddress: string` in `<client-ip>:<client-port>` form, and `timeInMS: number`, a finite nonnegative value, for response-generation duration in milliseconds.

## `ServeResult`

The resolved server description is `{hosts: string[], port: number}`. The hosts array identifies listening addresses; port is the actual bound TCP port, represented as an integer from 1 through 65535.

## `/`

### Resource requests
The address is `http://<host>:<port>/<resource-path>`, or `https://<host>:<port>/<resource-path>` for TLS delivery. The host and port are taken from ServeResult. Requests use `GET` or `HEAD`; request headers reached here are `Host`, `Origin`, and `Range`. A bounded range header has the form `bytes=<start>-<end>` with decimal byte positions.

### Responses
| Status | Outward meaning |
| --- | --- |
| 200 | Full resource or metadata response |
| 206 | Partial resource response |
| 302 | Directory redirect |
| 400 | Rejected request path |
| 403 | Rejected host |
| 404 | Resource unavailable |
| 503 | Build-error response |

The body carries generated source, exact static-resource bytes, HTML, or human-readable error information. Content responses expose `Content-Type`; the media-type token is case-insensitive and can be followed by semicolon-separated parameters. JavaScript uses `text/javascript` or `application/javascript`, CSS `text/css`, HTML `text/html`, and binary data `application/octet-stream`.

`Content-Length` is a decimal byte count describing the represented content. Partial responses carry `Content-Range: bytes <start>-<end>/<total>`. Redirects carry `Location: <directory-url>/`. Directory HTML exposes child links as `a` elements with `href` URL attributes. The static directory index filename is `index.html`.

The permission response header is `Access-Control-Allow-Origin: <origin>` or `Access-Control-Allow-Origin: *`; lack of granted permission is represented by the absence of that header.

Header names are case-insensitive. Node response header objects expose the read names as `content-type`, `content-length`, `content-range`, `location`, and `access-control-allow-origin`.

## `/velnora`

`GET /velnora` with `Accept: text/event-stream` opens the change subscription. The response has status 200 and Content-Type `text/event-stream`.

Records use the server-sent event form:
```text
event: change
data: {"added": [<URL-path strings>], "removed": [<URL-path strings>], "updated": [<URL-path strings>]}

```
A blank line terminates a record. The JSON arrays `added`, `removed`, and `updated` carry generated-resource URL paths classified by the change.

## `Metafile`

Metadata is a JSON-compatible object. JavaScript build results return the object; command-line metadata files contain its UTF-8 JSON representation; Go build results carry its JSON text.

| Member | Shape and information |
| --- | --- |
| `inputs` | object keyed by input paths |
| `inputs[<path>].bytes` | integer source byte count |
| `inputs[<path>].imports` | array of dependency records |
| `outputs` | object keyed by output paths |
| `outputs[<path>].bytes` | integer generated byte count |
| `outputs[<path>].inputs` | object keyed by contributing input paths, with `bytesInOutput: number` in each value |
| `outputs[<path>].imports` | array of output dependency records |
| `outputs[<path>].exports` | array of exported-name strings |
| `outputs[<path>].entryPoint` | optional originating input path string |
| `outputs[<path>].cssBundle` | optional associated CSS output path string |

Dependency records expose `path: string`, `kind: string`, and optional `external: boolean`. Omitted external has the same representation meaning as false. The kind labels read here are `import-statement` and `import-rule`. Paths in the metadata identify inputs and outputs relative to the build working directory.

## `analyzeMetafile`

`analyzeMetafile(metafile, options) -> Promise<string>` is a Node package export. metafile is a metadata object or its JSON text; the options passed here are `{verbose: boolean, color: boolean}`. The returned string has the readable report form.

## `analyzeMetafileSync`

`analyzeMetafileSync(metafile, options) -> string` is a Node package export. It accepts metadata JSON text and `{verbose: boolean, color: boolean}`, returning the readable report form.

## `analyze`

The readable report is text, returned by analysis APIs or written to stderr by the command.

An output row contains `<output-path> <size>`. A contribution row under that output contains a branch marker `├` or `└`, then `<input-path> <size>`. A size contains a decimal number with an optional fractional part followed by a case-insensitive unit token `b`, `kb`, `mb`, or `gb`; these denote bytes and powers of 1024 bytes. Horizontal whitespace or `─` characters separate columns. Indentation and tree continuation `│` characters can precede a row. A contribution row can include a trailing decimal percentage followed by `%`.

Detailed importer rows beneath a contribution have a `├` or `└` branch marker, horizontal whitespace, and `<importer-path>`. Successive importer rows identify the route from that input towards its entry.

## `TsconfigRaw`

The directly supplied project-configuration object and project files use an object with optional `extends: string | string[]` and `compilerOptions: object`.

The compilerOptions fields reached here are:

- Booleans: `alwaysStrict`, `strict`, `experimentalDecorators`, `useDefineForClassFields`, `preserveValueImports`, `verbatimModuleSyntax`.
- Strings: `target`, `importsNotUsedAsValues`, `jsx`, `jsxFactory`, `jsxFragmentFactory`, `jsxImportSource`, `baseUrl`.
- `paths`: an object from import-pattern strings to arrays of destination strings.

## `tsconfig.json`

`tsconfig.json` is a project-configuration filename. Its contents have the project-configuration object shape. The build option tsconfig supplies an explicit configuration path, which need not use that filename.

## `jsconfig.json`

`jsconfig.json` is a project-configuration filename with the project-configuration object shape.

## `package.json`

Installed packages occupy `node_modules/<package-path>`. Each `package.json` is a JSON object. The fields exchanged here are:

- `main: string`, `module: string`: package entry paths.
- `browser: string | object`: an entry path or an object from dependency paths to replacement strings or false.
- `exports`: an object from package subpaths to destination descriptions.
- `imports`: an object from package-local import names to destination descriptions.
- `sideEffects: boolean | string[]`: a package declaration or array of file-path patterns.

Destination descriptions are strings, null, or nested objects keyed by condition names. The condition keys used here are `default`, `import`, `require`, `browser`, `node`, and `module`, as well as caller-selected condition names. Subpath and destination patterns use `*`; file-path patterns also use `**`. The root export subpath is `.`; local import names begin with `#`.

## `.pnp.data.json`

The installation file `.pnp.data.json` contains a JSON object. Its `enableTopLevelFallback` field is boolean. `packageRegistryData` is an array of `[<package-name-or-null>, <references>]` pairs, where references is an array of `[<reference-string-or-null>, <package-record>]` pairs.

A package record contains `packageLocation: string`, a location relative to the installation file, and `packageDependencies`, an array of `[<dependency-name>, <reference-string>]` pairs. Package locations can address files inside a ZIP path ending in `.zip` and virtual package paths containing `__virtual__/<package>/<depth>/`. The depth is written as a decimal path component.

## `sourceMappingURL`

Source-map files and separately returned map strings contain UTF-8 JSON in Source Map Revision 3 format. A separate generated file uses the corresponding output path with `.map` appended.

| JSON field | Form |
| --- | --- |
| `version` | integer 3, identifying the format revision |
| `sources` | array of original-source identity strings |
| `sourcesContent` | optional array of source strings or null entries aligned with sources |
| `sourceRoot` | optional source-reference base string |
| `names` | array of original identifier strings |
| `mappings` | string using Revision 3 Base64 VLQ mapping notation |

Mappings represent zero-based generated and original positions, source indexes, and optional name indexes under the Revision 3 format.

JavaScript map comments begin with `//#`; CSS map comments begin with `/*#` and end with `*/`. Their marker is `sourceMappingURL=` followed by the URL. A separate link carries an output-relative URL. An embedded map is a `data:application/json` URL carrying map JSON, with a Base64 or percent-encoded payload. Input sources use the same link syntax for their own maps.

## `.LEGAL.txt`

Separately emitted legal-comment files use the generated output's path with `.LEGAL.txt` appended. The file is UTF-8 text containing JavaScript or CSS comments. Separately returned transform text uses that same comment form in legalComments.

A linked notice is a comment in the generated source carrying the output-relative legal-file path as a whitespace-delimited token. The notice's sentence is human-readable text.

## `jsx`

### Generated factory and runtime calls
A classic JSX factory is invoked as `<factory>(tag, props, ...children)`, where props is an object or null and tag and children are runtime values. The fragment expression supplies a fragment tag value. The classic runtime names used by source consumers are `React.createElement` and `React.Fragment`.

Automatic-runtime dependencies use `<runtime-source>/jsx-runtime` or `<runtime-source>/jsx-dev-runtime`. Runtime exports are `jsx`, `jsxs`, `jsxDEV`, and `Fragment`. The element calls have the shapes `jsx(tag, props, key)`, `jsxs(tag, props, key)`, and `jsxDEV(tag, props, key, staticChildren, location, receiver)`. The key argument carries the element key, or undefined when absent. Props is an object carrying attributes and a `children` field. Development location is `{fileName: string, lineNumber: number, columnNumber: number}`, with one-based line and column coordinates.

## `addInitializer`

### Decorator callback exchanges
Legacy class decorators receive the class. Legacy member decorators receive `(target, key, descriptor)`, and legacy parameter decorators receive `(target, key, index)`. A callable descriptor exposes `value`, `get`, or `set` properties.

JavaScript decorators receive `(value, context)`. The context fields read here are `kind: string`, `name: string`, `static: boolean`, `private: boolean`, and `addInitializer(callback)`. Kind labels are `class`, `method`, `getter`, `setter`, `field`, and `accessor`. An accessor's value and returned description use `get`, `set`, and `init` function members. An initialization callback receives its corresponding class or instance as `this`.

## `dataurl`

### Asset value forms
A generated asset module's default export is the asset value. Text and Base64 content interpretations expose strings; binary interpretation exposes a byte sequence. Emitted-file values and copied-file import specifiers carry generated URL strings.

A data URL has the form `data:<media-type>[;<parameters>],<payload>`. The `base64` parameter identifies a Base64 payload; otherwise the payload uses URL byte notation, including percent escapes. The media-type token is case-insensitive. Media-type spellings identifying the content formats are:

| Format | Media-type token |
| --- | --- |
| CSS | `text/css` |
| JavaScript | `text/javascript`, `application/javascript`, `application/x-javascript`, `text/ecmascript`, `application/ecmascript` |
| HTML | `text/html` |
| JSON | `application/json` |
| Markdown | `text/markdown`, `text/x-markdown` |
| XHTML | `application/xhtml+xml` |
| XML | `text/xml`, `application/xml` |
| AVIF | `image/avif` |
| GIF | `image/gif` |
| JPEG | `image/jpeg` |
| PNG | `image/png` |
| SVG | `image/svg+xml` |
| WebP | `image/webp` |
| MPEG audio | `audio/mpeg` |
| Embedded OpenType | `application/vnd.ms-fontobject` |
| OpenType | `font/otf`, `application/x-font-opentype`, `application/font-sfnt` |
| SFNT | `font/sfnt`, `application/font-sfnt` |
| TrueType | `font/ttf`, `application/x-font-ttf`, `application/font-sfnt` |
| WOFF | `font/woff`, `application/font-woff`, `application/x-font-woff` |
| WOFF2 | `font/woff2` |
| PDF | `application/pdf` |
| WebAssembly | `application/wasm` |
| Web App Manifest | `application/manifest+json` |

JSON module values are accessible as `default` and named ESM exports. CSS module exports are objects keyed by original local names with string values; a composed value is a whitespace-separated class list.

For CommonJS transformations of JSON, text, Base64, binary, or data URL inputs, the module value is carried directly by `module.exports`.

## `github.com/velnora-maintainers/velnora/pkg/api`

The Go package `github.com/velnora-maintainers/velnora/pkg/api` exports Build, Transform, FormatMessages, AnalyzeMetafile, and the option, result, diagnostic, and plugin types described by their entries.

## `api.Build`

`api.Build` is called from the Go API package.

`func Build(options BuildOptions) BuildResult` is exported by the Go API package. A build's diagnostic and generated-file results are returned in BuildResult.

## `api.Transform`

`api.Transform` is called from the Go API package.

`func Transform(input string, options TransformOptions) TransformResult` is exported by the Go API package. The returned TransformResult carries source and diagnostic results.

## `api.BuildOptions`

The Go build argument is `api.BuildOptions`. Its fields reached here are:
```go
AbsWorkingDir string
EntryPoints []string
Bundle bool
Write bool
Outfile string
Loader map[string]api.Loader
Format api.Format
Charset api.Charset
LogLevel api.LogLevel
Metafile bool
Plugins []api.Plugin
```
These fields carry the project directory, entry paths, bundling and file-delivery choices, output path, extension interpretations, output-format and character-set designations, diagnostic visibility, metadata request, and plugin registrations respectively.

## `api.TransformOptions`

The Go transform argument is `api.TransformOptions`. Fields reached here are `Target api.Target`, `Loader api.Loader`, and `Sourcefile string`, carrying compatibility target, content interpretation, and source identity.

## `api.BuildResult`

Go build results expose `Errors []api.Message`, `OutputFiles []api.OutputFile`, and `Metafile string`. Metafile carries JSON text. Errors is the failure diagnostic collection. OutputFiles carries generated destinations and byte contents.

When callers encode the result with Go's encoding/json, these exported names remain `Errors`, `OutputFiles`, and `Metafile`; a nil slice is JSON null and an allocated empty slice is JSON []. Callers read an empty diagnostic or output collection in either representation.

## `api.TransformResult`

Go transform results expose `Errors []api.Message`, `Warnings []api.Message`, and `Code []byte`, carrying diagnostics and generated source bytes.

## `api.OutputFile`

A Go generated-file record exposes `Path string`, its destination, and `Contents []byte`, its exact content. In encoding/json output these names are `Path` and `Contents`; Contents is a Base64 string representing the bytes.
The JSON byte encoding is `base64`.

## `api.Message`

`api.Message` exposes `ID string`, `Text string`, `Location *api.Location`, and `Notes []api.Note`, carrying category identity, diagnostic information, optional source context, and explanatory notes.

## `api.Location`

`api.Location` fields reached here are `File string`, `Line int`, `Column int`, `Length int`, and `LineText string`. File names the source, Line is one-based, Column is a zero-based byte column, Length is a byte span, and LineText carries source-line text.

## `api.Note`

`api.Note` has `Text string` and `Location *api.Location`, carrying supplied explanatory text and its optional source location.

## `api.FormatMessages`

`api.FormatMessages` is called from the Go API package.

`func FormatMessages(msgs []Message, opts FormatMessagesOptions) []string` returns formatted diagnostic strings. An error-formatted message carries the severity label `ERROR`, supplied file identity and source-line text, and supplied explanatory note text. Notes with supplied locations carry their file identity and source-line text.

## `api.FormatMessagesOptions`

`api.FormatMessagesOptions` fields reached here are `Kind api.MessageKind` and `Color bool`.

## `api.AnalyzeMetafile`

`api.AnalyzeMetafile` is called from the Go API package.

`func AnalyzeMetafile(metafile string, opts AnalyzeMetafileOptions) string` accepts metadata JSON text and returns the readable size report.

## `api.AnalyzeMetafileOptions`

`api.AnalyzeMetafileOptions` is an options struct used as an empty literal or with `Verbose bool` to request detailed report form.

## `api.Plugin`

`api.Plugin` has fields `Name string` and `Setup func(api.PluginBuild)`. It is supplied through the build's plugin slice.

## `api.PluginBuild`

The `api.PluginBuild` value passed to setup exposes:
```go
OnResolve func(api.OnResolveOptions, func(api.OnResolveArgs) (api.OnResolveResult, error))
OnLoad func(api.OnLoadOptions, func(api.OnLoadArgs) (api.OnLoadResult, error))
OnEnd func(func(*api.BuildResult) (api.OnEndResult, error))
```
The completion callback receives the build result.

## `api.OnResolveOptions`

`api.OnResolveOptions` is a struct supplied with `Filter string`, a regular-expression filter.

## `api.OnResolveArgs`

`api.OnResolveArgs` exposes `Path string`, the requested dependency or entry path.

## `api.OnResolveResult`

A Go resolution callback returns `(api.OnResolveResult, error)`. The result fields supplied here are `Path string` and `Namespace string`, identifying the destination.

## `api.OnLoadOptions`

`api.OnLoadOptions` has `Filter string` and `Namespace string`, identifying the registered content filter.

## `api.OnLoadArgs`

`api.OnLoadArgs` exposes `Path string`, identifying the requested source.

## `api.OnLoadResult`

A Go content callback returns `(api.OnLoadResult, error)`. The supplied result fields are `Contents *string`, pointing to source text, and `Loader api.Loader`, its content interpretation.

## `api.OnEndResult`

A Go completion callback returns `(api.OnEndResult, error)`. The result struct is supplied here as an empty literal.

## `api.ES2015`

`api.ES2015` is an exported constant of type `api.Target`, used in the corresponding options field.

## `api.LoaderNone`

`api.LoaderNone` is an exported constant of type `api.Loader`, used in the corresponding options field.

## `api.LoaderJS`

`api.LoaderJS` is an exported constant of type `api.Loader`, used in the corresponding options field.

## `api.LoaderTSX`

`api.LoaderTSX` is an exported constant of type `api.Loader`, used in the corresponding options field.

## `api.LoaderCSS`

`api.LoaderCSS` is an exported constant of type `api.Loader`, used in the corresponding options field.

## `api.FormatCommonJS`

`api.FormatCommonJS` is an exported constant of type `api.Format`, used in the corresponding options field.

## `api.FormatESModule`

`api.FormatESModule` is an exported constant of type `api.Format`, used in the corresponding options field.

## `api.CharsetUTF8`

`api.CharsetUTF8` is an exported constant of type `api.Charset`, used in the corresponding options field.

## `api.LogLevelSilent`

`api.LogLevelSilent` is an exported constant of type `api.LogLevel`, used in the corresponding options field.

## `api.ErrorMessage`

`api.ErrorMessage` is an exported constant of type `api.MessageKind`, used in the corresponding options field. `api.WarningMessage` is the corresponding exported `api.MessageKind` constant for warning-formatted messages; a warning-formatted string carries the severity label `WARNING`.

## `api.Loader`

`api.Loader` is an exported Go type used for content interpretations, including as the value type of the build's extension-to-loader map.

## `./npm/velnora`

The Node package loaded with `require('./npm/velnora')` exports `transform`, `transformSync`, `build`, `buildSync`, `context`, `analyzeMetafile`, and `analyzeMetafileSync`.

## `./npm/velnora-wasm/lib/browser.js`

Loading `./npm/velnora-wasm/lib/browser.js` as a browser script exposes the global `velnora`, with the accessed functions `initialize`, `transform`, and `build`. Its matching WebAssembly resource is `./npm/velnora-wasm/velnora.wasm`.
