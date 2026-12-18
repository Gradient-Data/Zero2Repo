# Interface Contract

The product root is the Go module `github.com/velqora/velqora`. Go callers import `github.com/velqora/velqora`; the authoring package is `github.com/velqora/velqora/builder`. Caller programs can be run with `go run <caller.go>` from the product root.

The command-line executable is `velqora`, built from the product root with `go build -o <executable-path> ./cmd/velqora`. Its working directory is caller-selected. `stdout` and `stderr` denote its separate output channels; their uses are stated for each command. A successful command exits `0`; an unsuccessful command exits with a nonzero status.

Text source, JSON files and protocol payloads use `utf-8`. Protocol requests arrive on `stdin` and responses leave on `stdout`.

## `velqora.Parse`

```go
func Parse(code string) ParseResult
```

The argument is source text; the return is the parsed-program handle.

## `velqora.ParseResult`

```go
func (p ParseResult) GetSource() string
func (p ParseResult) GetParsingErrors() []ParserError
func (p ParseResult) GetNeededVariables() map[string]string
```

These carry source text, located parsing failures, and external binding names mapped to declared type-name strings. Binding names exclude `$`. `GetNeededVariables` returns a non-nil map; an empty map serializes as `{}`.

```go
func (p ParseResult) Run(ctx context.Context, vars VariablesMap, store Store) (ExecutionResult, InterpreterError)
func (p ParseResult) RunWithFeatureFlags(ctx context.Context, vars VariablesMap, store Store, featureFlags map[string]struct{}) (ExecutionResult, InterpreterError)
```

`vars` carries string-valued bindings, `store` supplies ledger queries, and `featureFlags` is a set keyed by selection name. Binding and selection maps accept `nil`. A nil error denotes success; a non-nil error denotes execution failure. A failed call returns empty result collections; each may serialize as null or as an empty collection of its corresponding kind.

```go
func (p ParseResult) ResolveDependencies(ctx context.Context, vars VariablesMap, store Store) (ResolvedDependencies, error)
```

The first return carries dependency collections; a nil error denotes success and a non-nil error denotes dependency-resolution failure.

## `velqora.ParserError`

A `ParserError` exposes `Start` and `End` positions. Each exposes integer `Line` and `Character` fields, using zero-based source coordinates.

## `velqora.VariablesMap`

`VariablesMap` is `map[string]string`: external binding name to binding text. Names exclude `$`. Monetary binding text has the form `<asset> <signed-decimal-integer>` with one separating space.

## `velqora.Store`

A parsed-program ledger provider supplies:

```go
GetBalances(context.Context, BalanceQuery) (Balances, error)
GetAccountsMetadata(context.Context, MetadataQuery) (AccountsMetadata, error)
```

The first return carries ledger rows; the second carries query failure.

## `velqora.BalanceQuery`

`BalanceQuery` is the query argument type of `GetBalances(context.Context, BalanceQuery) (Balances, error)`.

## `velqora.MetadataQuery`

`MetadataQuery` is the query argument type of `GetAccountsMetadata(context.Context, MetadataQuery) (AccountsMetadata, error)`.

## `velqora.StaticStore`

```go
StaticStore{Balances: balances, Meta: metadata}
```

Exported fields are `Balances Balances` and `Meta AccountsMetadata`; the zero value is constructible. The type supplies `GetBalances(context.Context, BalanceQuery) (Balances, error)` and `GetAccountsMetadata(context.Context, MetadataQuery) (AccountsMetadata, error)` and supports embedding in a caller-defined store. JSON serialization exposes `Balances` and `Meta`.

## `velqora.Balances`

`Balances` is a slice of balance rows and serializes as a JSON array. A row carries `account` (account name, string), `asset` (asset identifier, string), `amount` (whole-unit balance, JSON integer), `color` (string) and `scope` (string). Empty `color` and `scope` fields are omitted on serialization. Go row fields are `Account string`, `Asset string`, `Amount *big.Int`, `Color string` and `Scope string`. JSON input also accepts capitalized Go field spellings.

## `velqora.AccountsMetadata`

`AccountsMetadata` is a slice of input metadata rows, serialized as a JSON array. A row carries string fields `account`, `key`, `value` and `scope`: subject account, metadata key, stored text and account scope. Empty `scope` is omitted on serialization. Go row fields are `Account`, `Key`, `Value` and `Scope`, all strings; JSON input also accepts these capitalized spellings.

## `velqora.ExecutionResult`

The result exposes `Postings` (a slice of postings), `Metadata` (`map[string]string`, transaction metadata key to rendered value) and `AccountsMetadata` (a slice of assigned account metadata rows). Its JSON object has fields `postings`, `txMeta` and `accountsMeta`, respectively. An empty successful posting collection serializes as `[]`.

Rendered metadata values are strings: account names have no `@` sigil, asset identifiers have no delimiters, and text has no added quotes. Rendered integers use decimal text without a leading plus or leading zeroes; zero is `0`. Portions use reduced `<numerator>/<denominator>` integer text with a positive denominator. Monetary values use `<asset> <integer>` with one separating space and the same integer rendering.

## `velqora.Posting`

A posting exposes Go fields `Source string`, `Destination string`, `Asset string` and `Amount *big.Int`. Its JSON fields are `source`, `destination`, `asset`, and `amount` (an exact JSON integer), plus string fields `color`, `sourceScope` and `destinationScope` for color and the two account scopes. Those three string fields are omitted when empty.

## `velqora.SetAccountsMetadata`

Assigned account metadata is a slice of rows with Go fields `Account`, `Key`, `Value` and `Scope`, all strings. A JSON row has `account`, `key`, `value`, and a `scope` field omitted when empty. They identify subject account, metadata key, rendered assigned value and account scope.

## `velqora.ResolvedDependencies`

The result has set-valued fields `AccountsReads map[AccountDependency]struct{}`, `AccountsWrites map[AccountDependency]struct{}`, `MetaReads map[MetaDependency]struct{}`, `MetaWrites map[MetaDependency]struct{}` and `TxMetaWrites map[string]struct{}`. They carry balance reads, balance writes, account metadata reads, account metadata writes and written transaction metadata keys, respectively. Callers enumerate map keys.

## `velqora.AccountDependency`

`AccountDependency` is a comparable value exposing string fields `Account`, `Scope`, `Asset`, `Color`. JSON uses those capitalized names. The fields identify the account, scope, asset and color of a balance dependency.

## `velqora.MetaDependency`

`MetaDependency` is a comparable value exposing string fields `Account`, `Scope`, `Key`. JSON uses those capitalized names. The fields identify the account, scope and key of an account metadata dependency.

## `velqora.InvalidAccountName`

`InvalidAccountName` is an exported error value type carrying a invalid account name failure. Classify it with `errors.As` using the address of a `InvalidAccountName` value as the target.

## `velqora.InvalidAsset`

`InvalidAsset` is an exported error value type carrying a invalid asset failure. Classify it with `errors.As` using the address of a `InvalidAsset` value as the target.

## `velqora.MissingVariableErr`

`MissingVariableErr` is an exported error value type carrying a missing external binding failure. Classify it with `errors.As` using the address of a `MissingVariableErr` value as the target.

## `velqora.BadPortionParsingErr`

`BadPortionParsingErr` is an exported error value type carrying a invalid portion binding failure. Classify it with `errors.As` using the address of a `BadPortionParsingErr` value as the target.

## `velqora.NegativeBalanceError`

`NegativeBalanceError` is an exported error value type carrying a negative balance read failure. Classify it with `errors.As` using the address of a `NegativeBalanceError` value as the target.

## `velqora.MetadataNotFound`

`MetadataNotFound` is an exported error value type carrying a missing account metadata failure. Classify it with `errors.As` using the address of a `MetadataNotFound` value as the target.

## `velqora.InvalidNumberLiteral`

`InvalidNumberLiteral` is an exported error value type carrying a invalid number text failure. Classify it with `errors.As` using the address of a `InvalidNumberLiteral` value as the target.

## `velqora.QueryMetadataError`

`QueryMetadataError` is an exported error value type carrying a failed metadata query failure. Classify it with `errors.As` using the address of a `QueryMetadataError` value as the target. `errors.Is` can match the underlying ledger query error through its error chain.

## `velqora.InvalidNestedMeta`

`InvalidNestedMeta` is an exported error value type carrying a invalid metadata-read position failure. Classify it with `errors.As` using the address of a `InvalidNestedMeta` value as the target.

## `velqora.ExperimentalFeature`

`ExperimentalFeature` is an exported error value type carrying a disabled experimental capability failure. Classify it with `errors.As` using the address of a `ExperimentalFeature` value as the target.

## `velqora.InvalidFeature`

`InvalidFeature` is an exported error value type carrying a unknown experimental selection failure. Classify it with `errors.As` using the address of a `InvalidFeature` value as the target.

## `velqora.InvalidScope`

`InvalidScope` is an exported error value type carrying a invalid scope failure. Classify it with `errors.As` using the address of a `InvalidScope` value as the target.

## `velqora.CannotCastToString`

`CannotCastToString` is an exported error value type carrying a unsupported interpolation conversion failure. Classify it with `errors.As` using the address of a `CannotCastToString` value as the target.

## `velqora.CannotCastScopedAccountToString`

`CannotCastScopedAccountToString` is an exported error value type carrying a scoped-account interpolation conversion failure. Classify it with `errors.As` using the address of a `CannotCastScopedAccountToString` value as the target.

## `velqora.UnboundFunctionErr`

`UnboundFunctionErr` is an exported error value type carrying a unknown operation failure. Classify it with `errors.As` using the address of a `UnboundFunctionErr` value as the target.

## `velqora.BadArityErr`

`BadArityErr` is an exported error value type carrying a wrong argument count failure. Classify it with `errors.As` using the address of a `BadArityErr` value as the target.

## `velqora.TypeError`

`TypeError` is an exported error value type carrying a value type mismatch failure. Classify it with `errors.As` using the address of a `TypeError` value as the target.

## `velqora.MissingFundsErr`

`MissingFundsErr` is an exported error value type carrying a insufficient funds failure. Classify it with `errors.As` using the address of a `MissingFundsErr` value as the target.

## `velqora.NegativeAmountErr`

`NegativeAmountErr` is an exported error value type carrying a negative amount failure. Classify it with `errors.As` using the address of a `NegativeAmountErr` value as the target.

## `velqora.MismatchedCurrencyError`

`MismatchedCurrencyError` is an exported error value type carrying a incompatible assets failure. Classify it with `errors.As` using the address of a `MismatchedCurrencyError` value as the target.

## `velqora.InvalidAllotmentInSendAll`

`InvalidAllotmentInSendAll` is an exported error value type carrying a allotment in an all-funds source failure. Classify it with `errors.As` using the address of a `InvalidAllotmentInSendAll` value as the target.

## `velqora.InvalidUnboundedInSendAll`

`InvalidUnboundedInSendAll` is an exported error value type carrying a uncapped unlimited all-funds source failure. Classify it with `errors.As` using the address of a `InvalidUnboundedInSendAll` value as the target.

## `velqora.InvalidAllotmentSum`

`InvalidAllotmentSum` is an exported error value type carrying a invalid allotment sum failure. Classify it with `errors.As` using the address of a `InvalidAllotmentSum` value as the target.

## `velqora.NegativePortion`

`NegativePortion` is an exported error value type carrying a negative allotment portion failure. Classify it with `errors.As` using the address of a `NegativePortion` value as the target.

## `velqora.InvalidRemainingAllotment`

`InvalidRemainingAllotment` is an exported error value type carrying a invalid remaining allotment failure. Classify it with `errors.As` using the address of a `InvalidRemainingAllotment` value as the target.

## `velqora.InvalidColor`

`InvalidColor` is an exported error value type carrying a invalid asset color failure. Classify it with `errors.As` using the address of a `InvalidColor` value as the target.

## `velqora.InvalidUnboundedAddressInScalingAddress`

`InvalidUnboundedAddressInScalingAddress` is an exported error value type carrying a unlimited scaling source failure. Classify it with `errors.As` using the address of a `InvalidUnboundedAddressInScalingAddress` value as the target.

## `velqora.CannotStoreScopedAccountInMeta`

`CannotStoreScopedAccountInMeta` is an exported error value type carrying a scoped-account metadata value failure. Classify it with `errors.As` using the address of a `CannotStoreScopedAccountInMeta` value as the target.

## `velqora.CompilerTypeError`

`CompilerTypeError` is an exported error value type carrying a compilation type-checking failure. Classify it with `errors.As` using the address of a `CompilerTypeError` value as the target. Its `Kind` field carries the type-checking failure classification.

## `velqora.CompilerInvalidMetaPosition`

`CompilerInvalidMetaPosition` is an exported error value type carrying a compilation metadata-read position failure. Classify it with `errors.As` using the address of a `CompilerInvalidMetaPosition` value as the target.

## `velqora.CompilerInvalidFeature`

`CompilerInvalidFeature` is an exported error value type carrying a compilation unknown selection failure. Classify it with `errors.As` using the address of a `CompilerInvalidFeature` value as the target.

## `velqora.CompilerExperimentalFeature`

`CompilerExperimentalFeature` is an exported error value type carrying a compilation disabled capability failure. Classify it with `errors.As` using the address of a `CompilerExperimentalFeature` value as the target.

## `velqora.CompilerFeatureNotImplemented`

`CompilerFeatureNotImplemented` is an exported error value type carrying a unsupported compilation capability failure. Classify it with `errors.As` using the address of a `CompilerFeatureNotImplemented` value as the target.

## `velqora.CompilerMissingVariable`

`CompilerMissingVariable` is an exported error value type carrying a missing compiled-program binding failure. Classify it with `errors.As` using the address of a `CompilerMissingVariable` value as the target.

## `velqora.CompilerInvalidVariableValue`

`CompilerInvalidVariableValue` is an exported error value type carrying a invalid compiled-program binding failure. Classify it with `errors.As` using the address of a `CompilerInvalidVariableValue` value as the target.

## `velqora.UnsupportedBytecodeVersionError`

`UnsupportedBytecodeVersionError` is an exported error value type carrying a incompatible encoded version failure. Classify it with `errors.As` using the address of a `UnsupportedBytecodeVersionError` value as the target.

## `velqora.VmMissingFundsError`

`VmMissingFundsError` is an exported error value type carrying a compiled execution insufficient funds failure. Classify it with `errors.As` using the address of a `VmMissingFundsError` value as the target.

## `velqora.VmNegativeAmountError`

`VmNegativeAmountError` is an exported error value type carrying a compiled execution negative amount failure. Classify it with `errors.As` using the address of a `VmNegativeAmountError` value as the target.

## `velqora.TypecheckUnboundVariable`

`TypecheckUnboundVariable` is the exported value type for the undeclared-variable classification in `CompilerTypeError.Kind`. Callers use a Go type assertion on `Kind`.

## `velqora.TypecheckDuplicateVariable`

`TypecheckDuplicateVariable` is the exported value type for the duplicate-declaration classification in `CompilerTypeError.Kind`. Callers use a Go type assertion on `Kind`.

## `velqora.TypecheckTypeMismatch`

`TypecheckTypeMismatch` is the exported value type for the type-mismatch classification in `CompilerTypeError.Kind`. Callers use a Go type assertion on `Kind`.

## `velqora.Compile`

```go
func Compile(source string) (VarsEncoder, CompiledProgram, error)
```

The returns carry an external binding encoder, compiled program and compilation error. A nil error denotes successful compilation.

## `velqora.CompileWithFeatureFlags`

```go
func CompileWithFeatureFlags(source string, featureFlags map[string]struct{}) (VarsEncoder, CompiledProgram, error)
```

`featureFlags` is a set keyed by selection name and can be nil. The returns carry the external binding encoder, compiled program and compilation error. A nil error denotes successful compilation.

## `velqora.VarsEncoder`

```go
func (e VarsEncoder) Encode(vars map[string]string) (Vars, error)
```

The argument maps external names without `$` to binding text and can be nil. Returns carry bound variables and a binding failure; a nil error denotes successful binding.

## `velqora.CompiledProgram`

`CompiledProgram` is the compiled-program value accepted by execution, encoding and verification calls.

```go
func (p CompiledProgram) Encode() []byte
```

`Encode` returns the binary program payload.

The persistent binary envelope has a 10-byte header. Bytes 0 through 3 are ASCII `NUMB`; bytes 4 through 5 are the unsigned 16-bit major version in little-endian order; bytes 6 through 7 are the unsigned 16-bit minor version in little-endian order.

Bytes 8 and 9 are opaque to version readers. An encoded value consists of the header and a nonempty opaque payload. The header by itself is a version prefix, not a complete encoded value.

## `velqora.Vars`

`Vars` is a bound-variable value. Exported fields `StringsPool []string` and `IntsPool []big.Int` carry the text and integer entries by index.

```go
func (v Vars) Encode() []byte
```

`Encode` returns the binary variables payload.

The persistent binary envelope has a 10-byte header. Bytes 0 through 3 are ASCII `NVAR`; bytes 4 through 5 are the unsigned 16-bit major version in little-endian order; bytes 6 through 7 are the unsigned 16-bit minor version in little-endian order.

Bytes 8 and 9 are opaque to version readers. An encoded value consists of the header and a nonempty opaque payload. The header by itself is a version prefix, not a complete encoded value.

## `velqora.DecodeCompiledProgram`

```go
func DecodeCompiledProgram(buf []byte) (CompiledProgram, error)
```

The first return carries the decoded value. A nil error denotes successful decoding; a non-nil error denotes a decoding failure.

## `velqora.DecodeVars`

```go
func DecodeVars(buf []byte) (Vars, error)
```

The first return carries the decoded value. A nil error denotes successful decoding; a non-nil error denotes a decoding failure.

## `velqora.BytecodeVersion`

```go
type BytecodeVersion struct {
    Major uint16
    Minor uint16
}
func (v BytecodeVersion) CanRead(encoded BytecodeVersion) bool
```

`Major` and `Minor` are the encoded format version components. `CanRead` returns whether the receiver version can read the argument version. Version values support equality comparison.

## `velqora.CurrentBytecodeVersion`

`CurrentBytecodeVersion` is an exported `BytecodeVersion` value identifying the version written by program and variable encoders.

## `velqora.PeekCompiledProgramVersion`

```go
func PeekCompiledProgramVersion(buf []byte) (BytecodeVersion, error)
```

The first return carries the encoded format version. A nil error denotes a readable version prefix; a non-nil error denotes an invalid or missing prefix.

## `velqora.PeekVarsVersion`

```go
func PeekVarsVersion(buf []byte) (BytecodeVersion, error)
```

The first return carries the encoded format version. A nil error denotes a readable version prefix; a non-nil error denotes an invalid or missing prefix.

## `velqora.NewVm`

```go
func NewVm(program CompiledProgram) *Vm
```

The return is the execution handle accepted by `ExecVm`.

## `velqora.VMStore`

A compiled-program ledger provider supplies:

```go
GetBalance(ctx context.Context, account, scope, asset, color string) (*big.Int, error)
GetMetadata(ctx context.Context, account, scope, key string) (string, bool, error)
```

The first method returns a balance and query error. The second returns stored text, its presence flag and a query error.

## `velqora.ExecVm`

```go
func ExecVm[S VMStore](ctx context.Context, machine *Vm, vars *Vars, store S) (ExecutionResult, error)
```

`machine` is an execution handle, `vars` supplies bound variables, and `store` supplies ledger queries. Returns carry the transaction result and execution failure; a nil error denotes success.

## `velqora.VerifyCompiledProgramWithVars`

```go
func VerifyCompiledProgramWithVars(p CompiledProgram, vars *Vars) (VerifiedVarsInfo, error)
```

`vars` can be nil. A nil error denotes successful verification; the first return is the variable-compatibility handle. A non-nil error denotes a verification failure.

## `velqora.VerifiedVarsInfo`

```go
func (info VerifiedVarsInfo) CheckVars(vars *Vars) bool
```

The argument can be nil. The boolean return states whether the supplied variables are compatible with the verified program.

## `builder.BuildProgram`

```go
func BuildProgram(statements ...Statement) (map[string]string, VarsEnv, string)
```

Returns binding-name-to-text values, an external-variable environment, and generated source text.

## `builder.BuildProgramWithFeatureFlags`

```go
func BuildProgramWithFeatureFlags(featureFlags []string, statements ...Statement) (map[string]string, VarsEnv, string)
```

Returns binding-name-to-text values, an external-variable environment, and generated source text. Argument rejection is signaled by a panic recoverable with Go recover.

## `builder.NewAccountVar`

```go
func NewAccountVar() Var[ExprTypeAccount]
```

Returns an external account variable handle.

## `builder.NewAssetVar`

```go
func NewAssetVar() Var[ExprTypeAsset]
```

Returns an external asset variable handle.

## `builder.NewStringVar`

```go
func NewStringVar() Var[ExprTypeString]
```

Returns an external string variable handle.

## `builder.NewNumberVar`

```go
func NewNumberVar() Var[ExprTypeNumber]
```

Returns an external number variable handle.

## `builder.ExprVar`

```go
func ExprVar[T ExprType](v *Var[T]) Expression[T]
```

Returns a typed reference expression; the argument is a variable handle pointer.

## `builder.NewMonetaryVarFromBalance`

```go
func NewMonetaryVarFromBalance(account Expression[ExprTypeAccount], asset Expression[ExprTypeAsset]) Expression[ExprTypeMonetary]
```

## `builder.NewStringVarFromMeta`

```go
func NewStringVarFromMeta(account Expression[ExprTypeAccount], key string) Expression[ExprTypeString]
```

## `builder.SrcOneof`

```go
func SrcOneof(sources ...Source) Source
```

## `builder.ExprAccount`

```go
func ExprAccount(name string) Expression[ExprTypeAccount]
```

Returns an account expression.

## `builder.UnsafeAccount`

```go
func UnsafeAccount(literal string) Expression[ExprTypeAccount]
```

Returns an inline account expression.

## `builder.ExprAsset`

```go
func ExprAsset(name string) Expression[ExprTypeAsset]
```

Returns an asset expression.

## `builder.UnsafeAsset`

```go
func UnsafeAsset(literal string) Expression[ExprTypeAsset]
```

Returns an inline asset expression.

## `builder.ExprString`

```go
func ExprString(name string) Expression[ExprTypeString]
```

Returns a string expression.

## `builder.ExprNumberBigInt`

```go
func ExprNumberBigInt(amount *big.Int) Expression[ExprTypeNumber]
```

Returns a number expression from a whole-number value.

## `builder.ExprNumberVar`

```go
func ExprNumberVar(amount *big.Int) Expression[ExprTypeNumber]
```

Returns a number expression.

## `builder.ExprPortionDiv`

```go
func ExprPortionDiv(num, den Expression[ExprTypeNumber]) Expression[ExprTypePortion]
```

Returns a portion expression with numerator and denominator arguments.

## `builder.ExprStringLit`

```go
func ExprStringLit(s string) Expression[ExprTypeString]
```

Returns an inline string expression.

## `builder.World`

```go
func World() Expression[ExprTypeAccount]
```

Returns the world-account expression.

## `builder.ExprAdd`

```go
func ExprAdd(a, b Expression[ExprTypeNumber]) Expression[ExprTypeNumber]
```

Returns a number addition expression.

## `builder.ExprSub`

```go
func ExprSub(a, b Expression[ExprTypeNumber]) Expression[ExprTypeNumber]
```

Returns a number subtraction expression.

## `builder.ExprMonetarySub`

```go
func ExprMonetarySub(a, b Expression[ExprTypeMonetary]) Expression[ExprTypeMonetary]
```

Returns a monetary subtraction expression.

## `builder.ExprMonetary`

```go
func ExprMonetary(asset Expression[ExprTypeAsset], amount Expression[ExprTypeNumber]) Expression[ExprTypeMonetary]
```

Returns a monetary expression with asset and amount arguments.

## `builder.SrcAccount`

```go
func SrcAccount(expr Expression[ExprTypeAccount]) Source
```

Returns an account source component.

## `builder.DestAccount`

```go
func DestAccount(expr Expression[ExprTypeAccount]) Destination
```

Returns an account destination component.

## `builder.StmtSend`

```go
func StmtSend(monetary Expression[ExprTypeMonetary], source Source, destination Destination) Statement
```

Returns a specified-amount send statement component.

## `builder.StmtSendAll`

```go
func StmtSendAll(asset Expression[ExprTypeAsset], source Source, destination Destination) Statement
```

Returns an all-funds send statement component.

## `builder.StmtSetTxMeta`

```go
func StmtSetTxMeta[T ExprType](key string, value Expression[T]) Statement
```

Returns a transaction metadata assignment component.

## `builder.StmtSetAccountMeta`

```go
func StmtSetAccountMeta[T ExprType](account Expression[ExprTypeAccount], key string, value Expression[T]) Statement
```

Returns an account metadata assignment component.

## `builder.VarsEnv`

The environment returned by program construction exposes:

```go
func (v VarsEnv) FillAccount(var_ *Var[ExprTypeAccount], account string) (string, string)
func (v VarsEnv) FillAsset(var_ *Var[ExprTypeAsset], asset string) (string, string)
func (v VarsEnv) FillString(var_ *Var[ExprTypeString], str string) (string, string)
func (v VarsEnv) FillNumber(var_ *Var[ExprTypeNumber], bi *big.Int) (string, string)
```

Each returns a generated binding name and binding text for the specified external variable; callers insert this pair into the generated binding map.

## `builder.Expression`

`Expression[T]` is a generic typed expression value accepted by the expression and statement constructors.

## `builder.ExprTypeNumber`

`ExprTypeNumber` is the number type parameter used with `Expression[ExprTypeNumber]`.

## `builder.ExprTypeMonetary`

`ExprTypeMonetary` is the monetary type parameter used with `Expression[ExprTypeMonetary]`.

## `velqora run`

```text
velqora run <source-path> [--inputs <inputs-path>] [-o json]
```

`--inputs` selects the JSON inputs file. `-o json` writes the execution-result JSON document to stdout, with `postings`, `txMeta` and `accountsMeta` in the execution-result format.

Human-readable stdout uses a `Postings:` section with a pipe-delimited table. The `Source`, `Destination`, `Asset` and `Amount` columns carry source account, destination account, asset and decimal whole-unit amount. The `Meta:` section uses a pipe-delimited table whose `Name` and `Value` columns carry transaction metadata keys and rendered values. A table begins with its column-label row; each row begins and ends with `|`, and cells are separated by `|`. Cells can have surrounding whitespace and ANSI color formatting.

Failure exits `1` and writes error text to stdout. Parsing and execution failures also carry diagnostic details on stderr.

## `velqora check`

```text
velqora check <source-path>
```

Located diagnostic headers on stdout have the form `<source-path>:<line>:<character> - <severity>`, where coordinates are zero-based decimal integers and severity is `Error` or `Warning`. The severity label may carry ANSI color formatting. The exit status is `0` for a successful check and `1` for a failed check. File-reading failures carry diagnostic text on stderr.

## `velqora bytecode-run`

```text
velqora bytecode-run <program-path> --inputs <inputs-path> [--vars <variables-path>] [-o json]
```

`<program-path>` carries binary bytes from program encoding. `--inputs` selects JSON ledger input and explicit variable collections. `--vars` selects binary bytes from variable encoding. `-o json` writes the execution-result JSON document to stdout, with `postings`, `txMeta` and `accountsMeta` in the execution-result format.

Human-readable stdout has a `Postings:` section with a pipe-delimited table. Its `Source`, `Destination`, `Asset` and `Amount` columns carry source account, destination account, asset and decimal whole-unit amount. The `Meta:` section carries transaction metadata as `<key>: <rendered-value>` lines with leading whitespace. The `Accounts meta:` section uses a pipe-delimited table whose `Account`, `Key` and `Value` columns carry the subject account, metadata key and rendered value. Tables begin with a column-label row; each row begins and ends with `|`, and cells are separated by `|`. Cells can have surrounding whitespace and ANSI color formatting.

Failure exits `1` and writes error text to stdout.

## `.inputs.json`

Source execution uses a companion file named `<source-path>.inputs.json`, or the path supplied through `--inputs`. The file is a JSON object with `variables`, a map from external binding names to strings; `balances`, an array of balance rows; `metadata`, an array of account metadata rows; and `featureFlags`, an array of selection names. Balance rows have string `account` and `asset`, integer `amount`, and optional string `color` and `scope` fields. Metadata rows have string `account`, `key` and `value` fields and an optional string `scope` field.

Encoded-program inputs use the explicit `--inputs` path and have `balances` and `metadata` in the same row formats plus optional `varsPool`, an object containing `strings` (an array of text values) and `ints` (an array of decimal integer strings). These arrays correspond by index to the bound-variable text and integer entries.

## `velqora test`

```text
velqora test [--migrate] [<selection>]
```

`<selection>` is a specification file path or directory path. `--migrate` requests an in-place rewrite of selected specification files. In a specification-result summary on stdout, the line labeled `Tests` reports a nonzero skipped count as `<count> skipped`, where `<count>` is a decimal count of skipped cases. A failed-case report on stderr carries the case name from `it`. The exit status is `0` for success and nonzero for an unsuccessful specification run.

## `velqora test-init`

```text
velqora test-init <source-path>
```

The command writes the companion specification JSON file `<source-path>.specs.json`. The generated document exposes `balances` as balance rows, `variables` as a map from binding names to strings, `featureFlags` as an array of selection names, and `testCases`; case objects expose `expect.postings` in posting-row format. The exit status is `0` for successful creation and nonzero for creation failure.

## `.num.specs.json`

Specification files are named `<source-path>.specs.json`; recursively selected files use the suffix `.num.specs.json`. Their companion source path is the specification path with `.specs.json` removed.

The current format is a JSON object with `balances` (balance-row array), `metadata` (account metadata row array), `variables` (a map of external binding names to strings), `featureFlags` (array of selection names) and `testCases` (case-object array). The `expect.*` names below are literal JSON keys containing dots. A case object exposes:

| Field | Type and meaning |
| --- | --- |
| `it` | String case name. |
| `balances` | Array of input balance rows. |
| `metadata` | Array of input account metadata rows. |
| `variables` | Map of external binding names to strings. |
| `focus` | Boolean selection marker. |
| `skip` | Boolean skip marker. |
| `expect.postings` | Array of expected posting rows. |
| `expect.movements` | Array of expected movement rows in posting-row format. |
| `expect.txMetadata` | Array of expected transaction metadata rows with string `key` and `value`. |
| `expect.metadata` | Array of expected account metadata rows. |
| `expect.endBalances` | Array of expected complete ending-balance rows. |
| `expect.endBalances.include` | Array of expected included ending-balance rows. |
| `expect.error.missingFunds` | Boolean insufficient-funds expectation. |
| `expect.error.negativeAmount` | Boolean negative-amount expectation. |

Balance rows carry `account` and `asset` strings and an integer `amount`, with optional `scope` and `color` strings; posting rows carry `source`, `destination`, `asset` strings and an integer `amount`, with optional `color`, `sourceScope` and `destinationScope` strings. Account metadata rows carry string `account`, `key` and `value` fields.

The legacy input forms accepted for migration represent `balances` as an object mapping account strings to objects mapping asset strings to integer amounts, and `metadata` as an object mapping account strings to objects mapping key strings to stored text. A legacy colored asset can be written `<asset>_<color>`. Migration output uses the current fields at the same file path.

## `velqora lsp`

```text
velqora lsp
```

The server exchanges JSON-RPC `2.0` messages through stdin and stdout. Each message is framed as `Content-Length: <byte-count>\r\n\r\n<JSON-payload>`: a decimal utf-8 payload byte count, CRLF header terminator, and JSON bytes. Requests carry `jsonrpc`, `id`, `method` and `params`. Successful responses carry the matching `id` and `result`; `error` is absent. Notifications carry `jsonrpc`, `method` and `params` without a request identifier.

## `textDocument/didOpen`

Notification method `textDocument/didOpen` accepts `params.textDocument` with string `uri`, string `languageId` carrying `velqora`, integer `version`, and string `text` containing the source.

## `textDocument/didChange`

Notification method `textDocument/didChange` accepts `params.textDocument` with string `uri` and integer `version`, and `params.contentChanges`, an array whose entry has a string `text` containing the full replacement document.

## `textDocument/publishDiagnostics`

Notification method `textDocument/publishDiagnostics` carries `params.diagnostics`, an array of located diagnostic objects. A diagnostic exposes `message` (diagnostic text), `severity` (`1` for an error, `2` for a warning) and `range`. A range has `start` and `end` positions; positions carry zero-based integer `line` and `character` coordinates. An empty diagnostic collection is `[]`. Diagnostic objects received here can be passed as objects in a code-action request.

## `textDocument/hover`

Request method `textDocument/hover` accepts `params.textDocument.uri` (string) and `params.position` with zero-based integer `line` and `character`. The result is an object with `contents.value`, a string carrying the resolved variable type or operation argument and result types, or JSON `null` for no hover result.

Variable hover text includes a signature line `$<name>: <type>`. Operation hover text includes a backtick-delimited signature `<operation>(<argument-type>, ...)`, with ` -> <result-type>` inside the same backticks for a value operation. The signature type token `any` denotes a parameter accepting a value of any declared type. Whitespace between signature tokens is insignificant. Descriptive prose and Markdown fencing are not part of the signature.

## `textDocument/definition`

Request method `textDocument/definition` accepts `params.textDocument.uri` (string) and `params.position` with zero-based integer `line` and `character`. A definition result exposes `uri` (the target document URI) and `range` (the declaration location), or is JSON `null` when no definition is available. `range.start` and `range.end` are positions with integer `line` and `character` coordinates.

## `textDocument/documentSymbol`

Request method `textDocument/documentSymbol` accepts `params.textDocument.uri` (string). The result is an array of symbol objects exposing `name` (variable name without `$`), `detail` (declared type string) and `range` (declaration location). A range has `start` and `end` positions with zero-based integer `line` and `character` coordinates.

## `textDocument/codeAction`

Request method `textDocument/codeAction` accepts `params.textDocument.uri`, a requested `range`, and `context.diagnostics` containing the received diagnostic objects. The result is an array of action objects. An action exposes `edit.changes`, an object keyed by document URI; each value is an array of text edits. An edit exposes `range.start`, `range.end` (positions with zero-based integer `line` and `character`) and `newText` (source text to replace the indicated range).

## `velqora mcp`

```text
velqora mcp
```

The server exchanges newline-delimited utf-8 JSON-RPC `2.0` messages on stdin and stdout. A request has `jsonrpc`, `id`, `method` and `params`; a response carries the matching `id` and a `result` object.

## `tools/call`

Request method `tools/call` accepts `params.name` (tool name string) and `params.arguments` (tool input object). `result.structuredContent` carries successful structured output. A tool failure is represented by `result.isError` equal to `true`; successful results either omit `isError` or carry `false`.

## `evaluate`

The MCP tool name is `evaluate`. Its arguments object carries `script` (source string), `vars` (external-name-to-string binding map), and `balances` (row array). Balance row fields are `account` and `asset` strings, `amount` as decimal integer text in a JSON string, and optional `scope` and `color` strings. Successful `structuredContent` is the execution-result JSON object with `postings`, `txMeta` and `accountsMeta`. Request and evaluation failures use `isError: true`.

## `check`

The MCP tool name is `check`. Its argument object carries `script` (source string). Successful `structuredContent` has an `errors` field carrying the diagnostic collection, with an empty collection represented by `null` or `[]`. A diagnostic exposes `severity`, the string `Error` or `Warning`, and `span` with `Start` and `End` positions. A position exposes zero-based integer `Line` and `Character` fields. Request failures use `isError: true`.

## `.num`

Source programs are text supplied to parsing, compilation, checking and evaluation entries, or stored at a caller-selected `.num` path. The following are syntax forms; angle-bracketed words denote caller-supplied expressions, identifiers or component sequences.

A program has an optional feature declaration, an optional declaration block, and statements:

```text
#![feature("<selection>", ...)]
vars { <type> $<name> <type> $<name> = <expression> ... }
```

Declaration type tokens are `account`, `asset`, `string`, `number`, `portion` and `monetary`. References use `$<name>`. Account literals use `@<name>`; interpolated account segments have the form `@<segment>:$<name>`. Asset literals use `<asset>` or `<asset>/<scale>`. Strings are double-quoted text, numbers are decimal integer text, monetary literals have the form `[<asset-expression> <amount-expression>]`, and portions use `<numerator>/<denominator>` or `<percentage>%`. Arithmetic expression syntax includes `-<expression>`, `<left> + <right>`, `<left> - <right>`, `<left> / <right>` and `(<expression>)`. Line comments begin `//`.

Value-operation call forms are:

```text
balance(<account>, <asset>)
overdraft(<account>, <asset>)
meta(<account>, <key>)
get_amount(<monetary>)
get_asset(<monetary>)
scoped(<account>, <scope>)
```

Metadata statement call forms are `set_tx_meta(<key>, <value>)` and `set_account_meta(<account>, <key>, <value>)`.

Transfer and reservation statement forms are:

```text
send <monetary-expression> ( source = <source> destination = <destination> )
send [<asset-expression> *] ( source = <source> destination = <destination> )
save <monetary-expression> from <account-expression>
save [<asset-expression> *] from <account-expression>
```

Source component forms include `<account-expression>`, `<account-expression> \ <color-expression>`, `<account-expression> allowing overdraft up to <monetary-expression>`, `<account-expression> allowing unbounded overdraft`, `<account-expression> with scaling through <account-expression>`, `max <monetary-expression> from <source>`, `{ <source> ... }`, `oneof { <source> ... }`, `{ <portion> from <source> ... }`, and `{ <portion> from <source> ... remaining from <source> }`. 

Destination component forms include `<account-expression>`, `{ <portion> to <destination> ... }`, `{ <portion> to <destination> ... remaining to <destination> }`, `{ max <monetary-expression> to <destination> ... remaining to <destination> }`, and `oneof { max <monetary-expression> to <destination> ... remaining to <destination> }`. `kept` is the retention component in place of `to <destination>`. Allotment clauses use a portion expression or the `remaining` token.

Selection identifiers used with the feature declaration or caller-provided selection set are `experimental-get-amount-function`, `experimental-get-asset-function`, `experimental-overdraft-function`, `experimental-scoped-function`, `experimental-account-interpolation`, `experimental-mid-script-function-call`, `experimental-oneof`, `experimental-asset-colors` and `experimental-asset-scaling`.

Compatibility annotations are line comments of the forms `// @version interpreter <major>.<minor>.<patch>` and `// @feature_flag <selection>`.

## `builder.Source`

`Source` is the source component type accepted by the source and statement constructors.

## `builder.AllotmentClause`

`AllotmentClause[T]` has fields `Portion Expression[ExprTypePortion]` and `Payload T`.

## `builder.DestInorderClause`

`DestInorderClause` has fields `Max Expression[ExprTypeMonetary]` and `Dest KeptOrDest`.

## `builder.KeptOrDest`

`KeptOrDest` is the destination clause component type.

## `builder.BoundedOverdraft`

```go
func BoundedOverdraft(amt Expression[ExprTypeMonetary]) Overdraft
```

## `builder.UnboundedOverdraft`

```go
func UnboundedOverdraft() Overdraft
```

## `builder.SrcAccountOverdraft`

```go
func SrcAccountOverdraft(expr Expression[ExprTypeAccount], overdraft Overdraft) Source
```

## `builder.SrcInorder`

```go
func SrcInorder(sources ...Source) Source
```

## `builder.SrcCapped`

```go
func SrcCapped(max Expression[ExprTypeMonetary], source Source) Source
```

## `builder.SrcAllotmentWithRemaining`

```go
func SrcAllotmentWithRemaining(clauses []AllotmentClause[Source], remaining Source) Source
```

## `builder.StmtSave`

```go
func StmtSave(monetary Expression[ExprTypeMonetary], account Expression[ExprTypeAccount]) Statement
```

## `builder.StmtSaveAll`

```go
func StmtSaveAll(asset Expression[ExprTypeAsset], account Expression[ExprTypeAccount]) Statement
```

## `builder.NewPortion`

```go
func NewPortion(num, denom *big.Int) Portion
```

## `builder.ExprPortion`

```go
func ExprPortion(p Portion) Expression[ExprTypePortion]
```

## `builder.Kept`

```go
func Kept() KeptOrDest
```

## `builder.To`

```go
func To(dest Destination) KeptOrDest
```

## `builder.DestInorder`

```go
func DestInorder(clauses []DestInorderClause, remaining KeptOrDest) Destination
```

## `builder.DestOneof`

```go
func DestOneof(clauses []DestInorderClause, remaining KeptOrDest) Destination
```

## `builder.DestAllotmentWithRemaining`

```go
func DestAllotmentWithRemaining(clauses []AllotmentClause[KeptOrDest], remaining KeptOrDest) Destination
```

## `velqora.VmNegativeBalanceError`

`VmNegativeBalanceError` is an exported error value type identifying a negative balance failure. Classify it with `errors.As` using the address of a `VmNegativeBalanceError` value.

## `velqora.VmAssetMismatchError`

`VmAssetMismatchError` is an exported error value type identifying an asset mismatch failure. Classify it with `errors.As` using the address of a `VmAssetMismatchError` value.

## `velqora.VmInvalidAllotmentSum`

`VmInvalidAllotmentSum` is an exported error value type identifying an invalid allotment sum failure. Classify it with `errors.As` using the address of a `VmInvalidAllotmentSum` value.

## `velqora.VmBadMetaValueError`

`VmBadMetaValueError` is an exported error value type identifying a metadata value failure. Classify it with `errors.As` using the address of a `VmBadMetaValueError` value.

## `velqora.VmStoreError`

`VmStoreError` is an exported error value type identifying a ledger query failure. Classify it with `errors.As` using the address of a `VmStoreError` value.

## `builder.NewAccountVarFromMeta`

```go
func NewAccountVarFromMeta(account Expression[ExprTypeAccount], key string) Expression[ExprTypeAccount]
```

## `velqora.VmMetadataNotFoundError`

`VmMetadataNotFoundError` is an exported error value type identifying missing account metadata. Classify it with `errors.As` using the address of a `VmMetadataNotFoundError` value.

## `velqora.VmNegativePortionError`

`VmNegativePortionError` is an exported error value type identifying a negative allotment portion. Classify it with `errors.As` using the address of a `VmNegativePortionError` value.

## `builder.NewNumberVarFromMeta`

```go
func NewNumberVarFromMeta(account Expression[ExprTypeAccount], key string) Expression[ExprTypeNumber]
```

## `builder.NewMonetaryVarFromMeta`

```go
func NewMonetaryVarFromMeta(account Expression[ExprTypeAccount], key string) Expression[ExprTypeMonetary]
```

## `builder.NewAssetVarFromMeta`

```go
func NewAssetVarFromMeta(account Expression[ExprTypeAccount], key string) Expression[ExprTypeAsset]
```

## `builder.NewPortionVarFromMeta`

```go
func NewPortionVarFromMeta(account Expression[ExprTypeAccount], key string) Expression[ExprTypePortion]
```
