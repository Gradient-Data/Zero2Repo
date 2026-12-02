# Interface Contract

Run the command-line tool with `node packages/velnora/index.js`. Start the language server with `node packages/velnora/langserver.index.js --stdio`, and the Type Server with `node packages/velnora-typeserver/velnora-typeserver.js --stdio`. These paths are relative to the product root. The command-line process accepts the caller's project as its working directory; servers accept workspace locations in `initialize`.

Command-line text and JSON use UTF-8. Reports are written to `stdout`; command/configuration and stub-generation failure explanations are written to `stderr`. With `--outputjson`, `stdout` contains the JSON report.

Server traffic uses JSON-RPC 2.0 on stdin/stdout. Each UTF-8 JSON body is preceded by the ASCII header `Content-Length: <byte-count>\r\n\r\n`. Requests carry `jsonrpc: "2.0"`, `id`, `method`, and, where applicable, `params`; notifications omit `id`. A response repeats the request's `id` and carries either `result` (including JSON `null`) or `error: {code: <integer>, message: <explanation>}`. An error's optional `data` is JSON data.

Protocol document identifiers are URI strings. Local file locations use file URIs. A position is `{line: <integer>, character: <integer>}`: zero-based line and UTF-16 code-unit column. A range is `{start: <position>, end: <position>}`, with an exclusive end. JSON diagnostic coordinates use the same position fields.

A text edit is `{range: <range>, newText: <replacement string>}`. Workspace edits use `changes: {<document URI>: [<text edit>, ...]}` or `documentChanges: [{textDocument: {uri: <document URI>, version: <integer or null>}, edits: [<text edit>, ...]}]`. The version identifies the edited document revision.

Source-tree naming conventions include `__pycache__` for Python bytecode caches, `node_modules` for Node.js dependencies, leading-dot names for hidden directories, and `__editable__.<name>` for editable-install shadow directories.

## `velnora`

### Invocation

`node packages/velnora/index.js [options] [<source-file-or-directory> ...]`

Options and argument forms:

| Option | Argument |
| --- | --- |
| `--outputjson` | none; selects the JSON report carrier |
| `-p`, `--project` | configuration file or directory path |
| `--pythonversion` | Python version string in `<major>.<minor>` form |
| `--pythonplatform` | target platform string |
| `--pythonpath` | interpreter path |
| `--warnings` | none; warning exit-policy switch |
| `--level` | minimum severity string |
| `--dependencies` | none; dependency report |
| `--verbose` | none; expanded report |
| `--watch` | none; continuing analysis reports |
| `--createstub` | dotted import name |
| `--verifytypes` | dotted package or module name |
| `--ignoreexternal` | none; external-type verification switch |

### JSON analysis report

`--outputjson` writes one JSON object with `generalDiagnostics` and `summary`.

Each source diagnostic has:

| Field | Type and meaning |
| --- | --- |
| `file` | absolute source-file path |
| `severity` | `"error"`, `"warning"`, or `"information"` |
| `message` | explanation string, or the type-revelation payload |
| `range` | source range |
| `rule` | optional diagnostic category string; absence denotes an uncategorized diagnostic |

`summary` contains integer counts `filesAnalyzed`, `errorCount`, `warningCount`, and `informationCount`: the analyzed-file count and diagnostic totals by severity. In `--watch --outputjson` mode, stdout is a sequence of complete JSON report objects separated by whitespace.

### Text analysis report

A diagnostic file has a heading consisting of its absolute path. Each diagnostic row has the form:

```text
  <absolute path>:<one-based line>:<one-based column> - <severity>: <explanation>
```

The severity label is `error`, `warning`, or `information`. Explanations can continue on lines beginning with two spaces. A categorized diagnostic ends with `(<rule>)`. The summary line is `<count> error[s], <count> warning[s], <count> information[s]`, using the singular noun for a count of one.

### Dependency and search-path report

`--dependencies` emits a project-relative module-file heading and two labeled lists. Each list heading starts with one space: ` Imports <count> file[s]` or ` Imported by <count> file[s]`. One or more spaces separate the label and count. Entries begin with at least two spaces followed by a file URI.

Verbose search locations appear under the exact line `  Search paths:`, followed by lines `    <absolute directory path>`.

### Process statuses

| Status | Meaning |
| --- | --- |
| `0` | successful analysis, completeness verification, or stub generation |
| `1` | unsuccessful analysis or completeness verification |
| `2` | fatal stub-generation failure |
| `3` | configuration failure |
| `4` | command-line usage failure |

Configuration and usage failures carry a nonempty explanation on stderr. Stub-generation failure carries a stderr line beginning `Error occurred when creating type stub:`, followed by an explanation.

### Completeness JSON report

With `--verifytypes` and `--outputjson`, the report has `generalDiagnostics` and a `typeCompleteness` object. Its fields are:

| Field | Type and meaning |
| --- | --- |
| `packageName`, `moduleName` | package and requested module names |
| `packageRootDirectory`, `moduleRootDirectory` | absolute package and module directory paths |
| `pyTypedPath` | absolute typing-marker path |
| `ignoreUnknownTypesFromImports` | boolean reporting the external-type option |
| `modules` | array of objects with string `name` |
| `symbols` | array of symbol-report objects |
| `exportedSymbolCounts` | object with integer `withKnownType`, `withAmbiguousType`, `withUnknownType` counts |
| `missingFunctionDocStringCount` | integer count of functions missing documentation |
| `missingClassDocStringCount` | integer count of classes missing documentation |
| `missingDefaultParamCount` | integer count of missing parameter-default information |
| `completenessScore` | numeric completeness score encoded as a fraction of one |

Each symbol report has string `name`, booleans `isExported`, `isTypeKnown`, `isTypeAmbiguous`, and array `diagnostics`. The booleans indicate public export, fully known type, and ambiguous type respectively. Symbol diagnostics use the diagnostic fields described above; general verification diagnostics can omit a source range. Missing public documentation and unavailable parameter-default information are identified in the affected symbol's diagnostics.

### Expanded completeness text report

With `--verifytypes` and `--verbose`, stdout includes these labeled lines:

```text
Exported symbols: <integer>
Other referenced symbols: <integer>
Symbols used in public interface:
  Functions without docstring: <integer>
  Functions without default param: <integer>
  Classes without docstring: <integer>
Type completeness score: <percentage>%
```

Symbol-name rows have exactly three leading spaces followed by the fully qualified symbol name.

A whole-number percentage uses integer notation.

## `velnoraconfig.json`

A project configuration is a JSON object named `velnoraconfig.json`, or a configuration file supplied through `-p`/`--project`.

`include`: array of file/directory path strings.

`exclude`: array of file/directory path strings.

`useDefaultExcludes`: boolean switch for automatic exclusions.

`extends`: configuration-file path string.

`defineConstant`: object mapping identifier strings to boolean or string values.

`pythonVersion`: target-version string in `<major>.<minor>` form.

`pythonPlatform`: target-platform string.

`extraPaths`: array of additional import-directory path strings.

`stubPath`: custom stub-directory path string.

`typeshedPath`: typeshed-directory path string.

`venvPath`: virtual-environment parent-directory path string.

`venv`: virtual-environment name string.

`useLibraryCodeForTypes`: boolean library-source typing switch.

`strict`: array of path strings for file checking controls.

`ignore`: array of path strings for diagnostic controls.

`typeCheckingMode`: checking-mode string.

`strictListInference`: boolean list-inference switch.

`strictSetInference`: boolean set-inference switch.

`strictDictionaryInference`: boolean dictionary-inference switch.

`disableBytesTypePromotions`: boolean byte-promotion compatibility switch.

`analyzeUnannotatedFunctions`: boolean unannotated-function checking switch.

`strictParameterNoneValue`: boolean parameter-optionality switch.

`enableTypeIgnoreComments`: boolean type-ignore comment switch.

`enableReachabilityAnalysis`: boolean editor reachability-hint switch.

`executionEnvironments` is an array of objects. Each object has `root` (directory path string), and can carry `pythonVersion`, `pythonPlatform`, `extraPaths`, and diagnostic category keys with the same value forms as the project object.

Path selections use `*`, `**`, and `?` wildcard syntax in path strings.

The category identifiers used in configuration, source comment controls, diagnostic `rule`, and protocol diagnostic `code` are:

- `reportAbstractUsage`
- `reportArgumentType`
- `reportAssertTypeFailure`
- `reportAssignmentType`
- `reportAttributeAccessIssue`
- `reportCallIssue`
- `reportDeprecated`
- `reportFunctionMemberAccess`
- `reportGeneralTypeIssues`
- `reportIncompatibleMethodOverride`
- `reportIncompatibleVariableOverride`
- `reportInconsistentOverload`
- `reportIndexIssue`
- `reportInvalidTypeArguments`
- `reportInvalidTypeForm`
- `reportMatchNotExhaustive`
- `reportMissingImports`
- `reportMissingModuleSource`
- `reportMissingParameterType`
- `reportMissingTypeArgument`
- `reportMissingTypeStubs`
- `reportNoOverloadImplementation`
- `reportOperatorIssue`
- `reportOptionalContextManager`
- `reportOptionalIterable`
- `reportOptionalMemberAccess`
- `reportOptionalOperand`
- `reportOptionalSubscript`
- `reportOverlappingOverload`
- `reportPossiblyUnboundVariable`
- `reportRedeclaration`
- `reportReturnType`
- `reportTypedDictNotRequiredAccess`
- `reportUnboundVariable`
- `reportUndefinedVariable`
- `reportUnknownArgumentType`
- `reportUnknownLambdaType`
- `reportUnknownMemberType`
- `reportUnknownParameterType`
- `reportUnknownVariableType`
- `reportUnnecessaryCast`
- `reportUnnecessaryTypeIgnoreComment`
- `reportUnreachable`
- `reportUntypedBaseClass`
- `reportUntypedClassDecorator`
- `reportUntypedFunctionDecorator`
- `reportUnusedClass`
- `reportUnusedExpression`
- `reportUnusedFunction`
- `reportUnusedImport`
- `reportUnusedVariable`

The suppression severity is serialized as `none`; the remaining severity strings are `information`, `warning`, and `error`.

## `pyproject.toml`

The TOML configuration filename is `pyproject.toml`. Its product settings are under `[tool.velnora]`, using the configuration keys and value types described for `velnoraconfig.json`.

## `*.py`

Input documents use Python source syntax in `.py` files. Module names map to path components; a module file is `<module>.py`, and a package initializer is `<package>/__init__.py`. Source files may also be supplied as protocol document text.

File controls have the comment syntax `# velnora: <mode-or-rule-control>[, <mode-or-rule-control> ...]`. A rule control is `<diagnostic category>=<severity>`. Line controls use `# velnora: ignore`, `# velnora: ignore[<diagnostic category>, ...]`, or `# type: ignore`.

## `*.pyi`

Type stub files have extension `.pyi` and contain Python declaration syntax. A package initializer is `__init__.pyi`. The conventional draft directory is named `typings`. A top-level module draft is written as `<destination>/<module>/__init__.pyi`; package drafts use `<destination>/<package-components>/__init__.pyi` and `<destination>/<package-components>/<module>.pyi`. Generated text is UTF-8 and can be parsed as Python source.

## `py.typed`

A package's typing-marker file is named `py.typed`. Typed-package markers can be empty. A partial stub distribution uses the marker text `partial`. Stub distributions use the directory naming form `<package>-stubs`.

## `*.pth`

Editable search-location files have the `.pth` suffix and reside in the selected environment's `site-packages` directory. Path entries are text lines containing filesystem directory paths. Executable import-hook entries begin with `import`.

## `site-packages`

A named virtual environment's installed packages reside beneath `<venvPath>/<venv>/lib/python<major>.<minor>/site-packages`. An interpreter can also supply its installed-package directory. A custom typeshed uses `stdlib/<module>.pyi` and `stubs/<distribution>/<module>.pyi` paths.

## `PATH`

The process environment variable `PATH` is the executable-search path used for the default Python interpreter.

## `initialize`

Client request `initialize` accepts:

```text
{
  processId: <integer or null>,
  rootUri: <workspace URI>,
  workspaceFolders: [{uri: <workspace URI>, name: <folder name>}, ...],
  capabilities: <client capabilities>,
  initializationOptions: {disablePullDiagnostics: <boolean>}
}
```

The capability fields used by these interfaces are `workspace.configuration` and `workspace.workspaceFolders` (booleans), `textDocument.hover.contentFormat` (array containing `"plaintext"`), `textDocument.publishDiagnostics.versionSupport` (boolean), `textDocument.publishDiagnostics.tagSupport.valueSet` (array of integer tag codes), `textDocument.declaration` (object), and `textDocument.documentSymbol.hierarchicalDocumentSymbolSupport` (boolean). These are nested JSON objects, with the dots above denoting field nesting. Initialization completes with a successful JSON-RPC response.

## `initialized`

Client notification `initialized` carries `{}`.

## `shutdown`

Client request `shutdown` has no parameters and receives a successful JSON-RPC response.

## `exit`

Client notification `exit` has no parameters. It terminates the stdio server session.

## `workspace/configuration`

Server request `workspace/configuration` has `params.items`, an array whose entries have a `section` string. The client replies with an array of configuration objects corresponding positionally to the items. The section names are `python` and `velnora`.

The `python` section carries `pythonPath` (interpreter-path string) and an `analysis` object with `diagnosticMode` (scope string) and `autoImportCompletions` (boolean). The `velnora` section carries boolean fields `disableLanguageServices`, `disableTaggedHints`, and `disableOrganizeImports`.

The `diagnosticMode` scope strings are `openFilesOnly` and `workspace`.

## `workspace/didChangeConfiguration`

Client notification `workspace/didChangeConfiguration` carries `{settings: <configuration object>}`. The object can be empty when settings are supplied through `workspace/configuration`.

## `textDocument/didOpen`

Client notification `textDocument/didOpen` carries `{textDocument: {uri: <document URI>, languageId: "python", version: <integer revision>, text: <source string>}}`.

## `textDocument/didChange`

Client notification `textDocument/didChange` carries `{textDocument: {uri: <document URI>, version: <integer revision>}, contentChanges: [{text: <replacement source>}]}` for full-document replacements.

## `textDocument/didClose`

Client notification `textDocument/didClose` carries `{textDocument: {uri: <document URI>}}`.

## `workspace/didChangeWatchedFiles`

Client notification `workspace/didChangeWatchedFiles` carries `{changes: [{uri: <file URI>, type: 2}, ...]}`; `2` is the modified-file change kind.

## `textDocument/publishDiagnostics`

Server notification `textDocument/publishDiagnostics` carries `{uri: <document URI>, version?: <document revision>, diagnostics: [<diagnostic>, ...]}`. A publication for a revised open document carries its `version`. Each diagnostic carries a `range`, integer `severity`, and explanation `message`; categorized diagnostics carry string `code`. `tags`, when present, is an array of integer annotation tags.

Severity encodings are `1` for error, `2` for warning, and `4` for hint. Tag encodings are `1` for unnecessary and `2` for deprecated. Cell-document publications use the cell URI as `uri`.

## `textDocument/hover`

Client request `textDocument/hover` carries `{textDocument: {uri: <document URI>}, position: <position>}`.

The result is `null` or `{contents: {kind: "plaintext", value: <text>}, range: <source range>}`. A variable's first line is `(variable) <name>: <type-expression>`. A callable display contains its parameter labels in `<name>: <type-expression>` form and `-> <result-type>`. Declaration documentation, when present, is text within `contents.value`.

## `textDocument/completion`

Client request `textDocument/completion` carries `{textDocument: {uri: <document URI>}, position: <position>, context: {triggerKind: 1}}`.

The result carries an array of completion items, either as the result itself or as its `items` field. Completion items carry string `label` and integer `kind`. Completion-kind codes are `6` for variable, `9` for module, `14` for keyword, and `21` for constant. String-literal labels use Python string-literal syntax. An item returned for resolution can be submitted unchanged to `completionItem/resolve`.

## `completionItem/resolve`

Client request `completionItem/resolve` takes a previously returned completion item as its parameter object. The resolved item carries `textEdit: <text edit>` and optional `additionalTextEdits: [<text edit>, ...]`, containing replacement and import edits.

## `textDocument/signatureHelp`

Client request `textDocument/signatureHelp` carries `{textDocument: {uri: <document URI>}, position: <position>}`.

A result is `null` or an object with array `signatures`. A signature has string `label` containing the call signature and `-> <result-type>`, and array `parameters`. A parameter's `label` is either its displayed text or `[<start offset>, <end offset>]` into the signature label. A parameter's `documentation` is a string or an object with string `value`.

`activeSignature` is a zero-based index into `signatures`; omission selects the first signature. `activeParameter` is a zero-based parameter index, supplied on the active signature or on the result object. An object with `signatures: []` also represents no signature.

## `textDocument/definition`

Client request `textDocument/definition` carries `{textDocument: {uri: <document URI>}, position: <position>}`.

For clients advertising `textDocument.declaration`, this is the source-oriented navigation entry.

A navigation result is `null`, a location `{uri: <destination URI>, range: <destination range>}`, or an array of locations or location links. A location link carries `targetUri` and `targetSelectionRange`, identifying the destination URI and symbol range. An empty array is also a no-destination result.

## `textDocument/typeDefinition`

Client request `textDocument/typeDefinition` carries `{textDocument: {uri: <document URI>}, position: <position>}`.

A navigation result is `null`, a location `{uri: <destination URI>, range: <destination range>}`, or an array of locations or location links. A location link carries `targetUri` and `targetSelectionRange`, identifying the destination URI and symbol range. An empty array is also a no-destination result.

## `textDocument/declaration`

Client request `textDocument/declaration` carries `{textDocument: {uri: <document URI>}, position: <position>}`.

This is the stub-oriented navigation entry.

A navigation result is `null`, a location `{uri: <destination URI>, range: <destination range>}`, or an array of locations or location links. A location link carries `targetUri` and `targetSelectionRange`, identifying the destination URI and symbol range. An empty array is also a no-destination result.

## `textDocument/references`

Client request `textDocument/references` carries `{textDocument: {uri: <document URI>}, position: <position>, context: {includeDeclaration: <boolean>}}`. The result is `null` or an array of `{uri: <reference document URI>, range: <reference range>}` locations.

## `textDocument/documentHighlight`

Client request `textDocument/documentHighlight` carries `{textDocument: {uri: <document URI>}, position: <position>}`. The result is `null` or an array of objects carrying `range` for highlighted occurrences in that document.

## `textDocument/documentSymbol`

Client request `textDocument/documentSymbol` carries `{textDocument: {uri: <document URI>}}`.

The result is an array in either of these forms:

- Hierarchical entries carry string `name`, declaration `range`, name `selectionRange`, and optional `children` array of entries.
- Flat entries carry string `name`, `location: {uri: <document URI>, range: <name range>}`, and optional string `containerName` naming the containing declaration.

## `workspace/symbol`

Client request `workspace/symbol` carries `{query: <name-query string>}`. Its result is `null` or an array of objects carrying string `name` and `location: {uri: <document URI>, range: <declaration range>}`.

## `textDocument/prepareCallHierarchy`

Client request `textDocument/prepareCallHierarchy` carries `{textDocument: {uri: <document URI>}, position: <position>}`. The result is `null` or an array of hierarchy items with `uri` and `selectionRange` identifying a callable's declaration. Submit the returned item unchanged as the `item` of a hierarchy request. An empty array also represents no hierarchy target.

## `callHierarchy/incomingCalls`

Client request `callHierarchy/incomingCalls` carries `{item: <returned hierarchy item>}`. The result is an array with `from` (caller hierarchy item, carrying `uri` and `selectionRange`) and `fromRanges` (array of call-site ranges in that caller's document).

## `callHierarchy/outgoingCalls`

Client request `callHierarchy/outgoingCalls` carries `{item: <returned hierarchy item>}`. The result is an array with `to` (callee hierarchy item, carrying `uri` and `selectionRange`) and `fromRanges` (array of call-site ranges in the prepared caller's document).

## `textDocument/rename`

Client request `textDocument/rename` carries `{textDocument: {uri: <document URI>}, position: <position>, newName: <replacement identifier string>}`. The result is a WorkspaceEdit or `null`. Null or an edit with no text changes is a successful no-edit result.

## `workspace/executeCommand`

Client request `workspace/executeCommand` carries `{command: <command identifier>, arguments: [<command arguments>]}` and receives the command's JSON-RPC result.

## `velnora.restartserver`

Execute `velnora.restartserver` with `arguments: []` through `workspace/executeCommand`. It returns a successful JSON-RPC response.

## `velnora.organizeimports`

Execute `velnora.organizeimports` with `arguments: [<document URI>]` through `workspace/executeCommand`. The result is a WorkspaceEdit containing Python source replacements. The no-edit forms are `null`, `[]`, or a WorkspaceEdit with no text changes.

## `workspace/applyEdit`

The server can issue a `workspace/applyEdit` request during import organization. Its client response has `result: {applied: <boolean>}`.

## `textDocument/codeAction`

Client request `textDocument/codeAction` carries `{textDocument: {uri: <document URI>}, range: <source range>, context: {diagnostics: [<diagnostic>]}}`. The result is an array of action objects. A draft-stub action carries `kind: "quickfix"` and `command: {command: "velnora.createtypestub", arguments: [<workspace URI>, <dotted import name>, <calling-document URI>]}`.

## `velnora.createtypestub`

Execute `velnora.createtypestub` with `arguments: [<workspace URI>, <dotted import name>, <calling-document URI>]` through `workspace/executeCommand`. The generated files use the stub directory layout. The command has a successful JSON-RPC response and an informational `window/showMessageRequest` server request to the client.

## `window/showMessageRequest`

Server request `window/showMessageRequest` carries integer `type`; `3` encodes an informational message. The client can reply with `result: null`.

## `reveal_type`

The source-level call is `reveal_type(<expression>)`. Its result is carried in an information diagnostic's `message`, with the labeled form:

```text
Type of "<expression>" is "<type-expression>"
```

The diagnostic's file and range locate the source request.

Type displays use type names, bracketed generic arguments `<name>[<type>, ...]`, and unions separated by ` | `. Equivalent `Union[<type>, ...]` and `Optional[<type>]` notation and a `typing.` prefix are readable forms. Built-in generic names can also use `List`, `Set`, `Dict`, `Tuple`, and `Type` spelling. `Literal[<Python literal>, ...]` carries literal arguments, with Python string quoting. Callable displays use `(<parameters>) -> <result type>`; parameter labels include `<name>: <type>`. Receiver-relative types use `Self@<class name>`. Nonreturning type names are `Never` or `NoReturn`.

Retained alternatives have the display form `OverloadResult[<type>, ...]`; a singleton can instead use its unwrapped type display. Ordinary gradual type names are `Any` and `Unknown`. For `typeCheckingMode` set to `off`, unspecified components in these displays can use `Any` instead of `Unknown`; `list` and `set` displays can omit an unspecified type argument.

## `assert_type`

The source-level assertion call is `assert_type(<expression>, <expected type>)`, available from `typing`. Its diagnostic carrier is the ordinary diagnostic report, with category identifier `reportAssertTypeFailure`.

## `typeServer/getSupportedProtocolVersion`

Client request `typeServer/getSupportedProtocolVersion` has no parameters. Its result is a protocol-version string in `<major>.<minor>.<patch>` form, with optional semantic-version suffix.

## `typeServer/getSnapshot`

Client request `typeServer/getSnapshot` has no parameters. Its result is an opaque numeric analysis snapshot identifier.

## `typeServer/snapshotChanged`

Server notification `typeServer/snapshotChanged` carries `{old: <preceding snapshot number>, new: <replacement snapshot number>}`.

## `typeServer/getComputedType`

Client request `typeServer/getComputedType` returns the computed type. The parameter object is `{arg: <node or declaration>, snapshot: <snapshot number>}`. A node is `{uri: <document URI>, range: <source range>}`. A source variable declaration can be supplied as `{kind: 0, category: 1, name: <symbol name>, node: <node>}`; a returned declaration can also be submitted unchanged. The result is a type object or JSON `null`. A stale-analysis failure is a JSON-RPC error with `code: -32802`.

### Type result fields

A full type can carry numeric `id`, an opaque type identity. The numeric `kind` identifies the wire form:

| `kind` | Fields and meaning |
| --- | --- |
| `0` | `name: "any"` for a dynamic type or `name: "unknown"` for an unknown type |
| `2` | function type: `declaration` and `returnType` |
| `3` | class or instance type: `declaration`, optional `typeArgs` array, optional `literalValue` |
| `4` | union: `subTypes` array of type objects |
| `9` | type reference: `typeReferenceId`, the numeric `id` of a full type in the response |
| `10` | retained alternatives: `candidates` array of type objects |

`flags` is an integer bit mask: bit value `1` denotes instantiable, `2` instance, `4` callable, and `8` literal. A `declaration` carries `name` (symbol name) and `node` (source URI/range). `typeArgs` carries specialized generic arguments, `subTypes` union members, and `returnType` the callable's result type. `literalValue` is a JSON number, boolean, or string, preserving the Python literal's value and primitive kind. Nested type fields use these same forms.

For requests concerning closed, unsaved notebook cells, the unavailable-document forms are `null`, a type with `kind: 0` and `name: "unknown"`, or a JSON-RPC error with `code: -32603`.

## `typeServer/getDeclaredType`

Client request `typeServer/getDeclaredType` returns the declared type. The parameter object is `{arg: <node or declaration>, snapshot: <snapshot number>}`. A node is `{uri: <document URI>, range: <source range>}`. A source variable declaration can be supplied as `{kind: 0, category: 1, name: <symbol name>, node: <node>}`; a returned declaration can also be submitted unchanged. The result is a type object or JSON `null`. A stale-analysis failure is a JSON-RPC error with `code: -32802`.

## `typeServer/getExpectedType`

Client request `typeServer/getExpectedType` returns the contextual expected type. The parameter object is `{arg: <node or declaration>, snapshot: <snapshot number>}`. A node is `{uri: <document URI>, range: <source range>}`. A source variable declaration can be supplied as `{kind: 0, category: 1, name: <symbol name>, node: <node>}`; a returned declaration can also be submitted unchanged. The result is a type object or JSON `null`. A stale-analysis failure is a JSON-RPC error with `code: -32802`.

## `typeServer/resolveImport`

Client request `typeServer/resolveImport` carries `{sourceUri: <source-document URI>, moduleDescriptor: {leadingDots: <relative-import level>, nameParts: [<module component>, ...]}, snapshot: <snapshot number>}`. `leadingDots` is an integer; `nameParts` is an array of strings. The result is the resolved module URI string or `null`. A stale-analysis failure has JSON-RPC `error.code: -32802`.

## `typeServer/getPythonSearchPaths`

Client request `typeServer/getPythonSearchPaths` carries `{fromUri: <workspace-location URI>, snapshot: <snapshot number>}`. The result is an array of directory URI strings.

## `notebookDocument/didOpen`

Client notification `notebookDocument/didOpen` carries:

```text
{
  notebookDocument: {
    uri: <notebook URI>,
    notebookType: "jupyter-notebook",
    version: <integer revision>,
    cells: [{kind: 2, document: <cell URI>}, ...]
  },
  cellTextDocuments: [
    {uri: <cell URI>, languageId: "python", version: <integer revision>, text: <source>},
    ...
  ]
}
```

`2` encodes a code cell. Cell identifiers can use the `vscode-notebook-cell:` URI scheme; the supplied document strings are the identifiers used in subsequent document queries and diagnostic publications.

## `notebookDocument/didChange`

Client notification `notebookDocument/didChange` carries `{notebookDocument: {uri: <notebook URI>, version: <integer revision>}, change: {cells: <cell changes>}}`.

The `cells` object can contain:

- `textContent`: an array of `{document: {uri: <cell URI>, version: <integer revision>}, changes: [{text: <replacement source>}]}`.
- `structure`: `{array: {start: <zero-based cell index>, deleteCount: <integer count>, cells: [{kind: 2, document: <cell URI>}, ...]}, didOpen: [<cell text document>, ...], didClose: [{uri: <cell URI>}, ...]}`.

A cell text document has `uri`, `languageId: "python"`, integer `version`, and string `text`. The `array` fields describe the replaced cell interval and replacement cell list.

## `notebookDocument/didClose`

Client notification `notebookDocument/didClose` carries `{notebookDocument: {uri: <notebook URI>}, cellTextDocuments: [{uri: <cell URI>}, ...]}`.

## `velnora/setVirtualFileRedirect`

Client notification `velnora/setVirtualFileRedirect` carries `{realUri: <real-file URI>, virtualUri: <virtual-file URI>}`. Both fields are URI strings naming caller-supplied files.

## `velnora/removeVirtualFileRedirect`

Client notification `velnora/removeVirtualFileRedirect` carries `{realUri: <real-file URI>}`.

## `pyvenv.cfg`

The virtual-environment marker file path is `<environment directory>/pyvenv.cfg`.

## `bin/activate`

The environment activation-file path used by source discovery is `<environment directory>/bin/activate`.

## `builtins.pyi`

The built-in type-declaration file within a custom typeshed is `stdlib/builtins.pyi`. Its contents use Python stub declaration syntax.
