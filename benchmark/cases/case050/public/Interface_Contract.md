# Interface Contract

The Go module is `velnoralang.invalid/go`; Go callers resolve its packages from the product root. The command name is `velnora`; callers build the documented Go entry point at a selected executable path and invoke that binary. Commands run with the working directory set to the caller’s package or module directory.

Command results are carried on `stdout`, diagnostics on `stderr`, and direct source input on `stdin`. Source and textual output use UTF-8. A completed command succeeds with exit status `0`; a refused or failed operation returns a nonzero status and writes a nonempty diagnostic to `stderr`.

A source-location line is indented whitespace followed by `<filename>:<line>:<column>`. Line and column are positive, one-based integers. Relative filenames can have a `./` prefix. Direct source input is named `-`.

Input operands can name a source file, `.` for the current package, `./<directory>` for a local package, `./...` for recursive package selection, or `<import-path>:<package-name>` for a qualified package. A local package qualifier is written `.:<package-name>`. Input names with a format prefix use `<encoding>: <filename>`.

The CLI source build entry is `./cmd/velnora`. A caller can build an executable at a selected path with `go build -mod=readonly -buildvcs=false -o <binary-path> ./cmd/velnora` from the Go module root.

## `velnoracontext.New`

Import `velnoralang.invalid/go/velnora/velnoracontext`. `func New(options ...Option) *velnora.Context` is called as `velnoracontext.New()` and returns a context.

## `velnora.Context`

`func (c *Context) CompileString(src string, options ...BuildOption) Value`

Accepts VELNORA source text. The result is a `velnora.Value`; a compilation, build or conversion failure is exposed by its `Err() error` result.

`func (c *Context) CompileBytes(b []byte, options ...BuildOption) Value`

Accepts source bytes. The result is a `velnora.Value`; a compilation, build or conversion failure is exposed by its `Err() error` result.

`func (c *Context) BuildFile(f *ast.File, options ...BuildOption) Value`

Accepts a VELNORA source-file node. The result is a `velnora.Value`; a compilation, build or conversion failure is exposed by its `Err() error` result.

`func (c *Context) BuildExpr(x ast.Expr, options ...BuildOption) Value`

Accepts a VELNORA expression node. The result is a `velnora.Value`; a compilation, build or conversion failure is exposed by its `Err() error` result.

`func (c *Context) BuildInstance(i *build.Instance, options ...BuildOption) Value`

Accepts a loaded package instance. The result is a `velnora.Value`; a compilation, build or conversion failure is exposed by its `Err() error` result.

`func (c *Context) Encode(x any, option ...EncodeOption) Value`

Accepts a Go value. The result is a `velnora.Value`; a compilation, build or conversion failure is exposed by its `Err() error` result.

`func (c *Context) EncodeType(x any, option ...EncodeOption) Value`

Accepts a Go value identifying the Go type to describe. The result is a `velnora.Value`; a compilation, build or conversion failure is exposed by its `Err() error` result.

## `velnora.Filename`

Import `velnoralang.invalid/go/velnora`. `func Filename(filename string) BuildOption` supplies the source filename carried by locations. It is passed to `CompileString`.

## `velnora.Value`

`func (v Value) Err() error`
Returns `nil` or the value’s error.

`func (v Value) Validate(opts ...Option) error`
Returns `nil` for successful validation or a non-nil `error` for validation failure. The calls use no options or `velnora.Concrete(bool)`, including `true` and `false`.

`func (v Value) MarshalJSON() (b []byte, err error)`
Returns a JSON document as bytes and a nil error on success, or a non-nil error on failure.

`func (v Value) Null() error`
The scalar read reports success with a nil error and refusal with a non-nil error.

`func (v Value) Bool() (bool, error)`
The scalar read reports success with a nil error and refusal with a non-nil error. The result is the typed scalar value.

`func (v Value) String() (string, error)`
The scalar read reports success with a nil error and refusal with a non-nil error. The result is the typed scalar value.

`func (v Value) Bytes() ([]byte, error)`
The scalar read reports success with a nil error and refusal with a non-nil error. The result is the typed scalar value.

`func (v Value) Int64() (int64, error)`
The scalar read reports success with a nil error and refusal with a non-nil error. The result is the typed scalar value.

`func (v Value) Uint64() (uint64, error)`
The scalar read reports success with a nil error and refusal with a non-nil error. The result is the typed scalar value.

`func (v Value) Float64() (float64, error)`
The scalar read reports success with a nil error and refusal with a non-nil error. The result is the typed scalar value.

`func (v Value) Int(z *big.Int) (*big.Int, error)`
The call `Int(nil)` returns an integer as `*big.Int` and a nil error, or a non-nil error.

`func (v Value) MantExp(mant *big.Int) (exp int, err error)`
Accepts a pointer to an integer mantissa destination and returns a decimal exponent as `int`, together with an error. A nil error denotes a successful numeric read.

`func (v Value) Default() (Value, bool)`
Returns a value and a boolean indicating the presence of a preferred value.

`func (v Value) Unify(w Value) Value`
Accepts another `Value` and returns the combined value. Refusal is carried by the returned value’s error.

`func (v Value) LookupPath(p Path) Value`
Accepts a `velnora.Path` and returns the selected value. Selection failure is represented by the returned `Value`, readable through `Exists()` and `Err()`.

`func (v Value) Exists() bool`
Returns a boolean reporting whether the selected value exists.

`func (v Value) IsConcrete() bool`
Returns a boolean reporting whether the value is concrete.

`func (v Value) Kind() Kind`
Returns the concrete kind.

`func (v Value) IncompleteKind() Kind`
Returns the set of possible kinds as a bitmask.

`func (v Value) Fields(opts ...Option) (*Iterator, error)`
Returns a field iterator and a nil error, or a non-nil error. Calls pass no options or `velnora.Definitions(true)`, `velnora.Hidden(true)`, and `velnora.Optional(true)`.

`func (v Value) List() (Iterator, error)`
Returns a list-element iterator and a nil error, or a non-nil error.

`func (v Value) FillPath(p Path, x interface{}) Value`
The calls supply a `velnora.Path` and another `velnora.Value`. The return is a separately inspectable `Value`; refusal is carried by that value’s error.

`func (v Value) Equals(other Value) bool`
Accepts another value and returns the equality result as a boolean.

`func (v Value) Subsume(w Value, opts ...Option) error`
Accepts a candidate value and optionally `velnora.Final()`. Returns nil on a successful containment comparison or a non-nil incompatibility error.

`func (v Value) Syntax(opts ...Option) ast.Node`
Returns a VELNORA syntax node. Calls use `velnora.Raw()` or `velnora.Concrete(true)`. The result can be an `*ast.File` or `ast.Expr` and can be supplied to `format.Node`.

`func (v Value) Doc() []*ast.CommentGroup`
Returns source documentation as comment groups, readable with `Text() string`.

`func (v Value) Pos() token.Pos`
Returns the source location of the selected field.

`func (v Value) ReferencePath() (root Value, p Path)`
Returns a reference root and a path to the target. The root is read through `Exists()` and the path through `String()`; `root.LookupPath(p)` reads the target.

`func (v Value) Attribute(key string) Attribute`
Accepts an attribute name and returns an attribute handle.

`func (v Value) Decode(x interface{}) error` accepts a Go destination and returns nil on successful decoding or a non-nil error. The caller reads the supplied destination after success.

A numeric range conversion failure returns `velnora.ErrAbove` or `velnora.ErrBelow`. Scalar type-mismatch errors are non-nil errors distinct from these two sentinels.

An absent reference target is represented by a reference root for which `Exists()` is false and a path whose `String()` is empty.

## `velnora.Iterator`

`func (i *Iterator) Next() bool` advances and reports whether an entry is available.

`func (i *Iterator) Value() Value` returns the current field or element value.

`func (i *Iterator) Selector() Selector` returns the current field selector.

`func (i *Iterator) FieldType() SelectorType` returns the current field category. `func (i *Iterator) IsOptional() bool` returns its optional-field indicator.

## `velnora.Kind`

`velnora.Kind` is a bitmask supporting `&` and comparison with the public kind constants. `String() string` renders an individual kind as `null`, `bool`, `int`, `float`, `string`, `bytes`, `struct` or `list`; the bottom kind renders as `_|_`.

## `velnora.BottomKind`

`velnora.BottomKind` is the `velnora.Kind` constant identifying the bottom kind.

## `velnora.NullKind`

`velnora.NullKind` is the `velnora.Kind` constant identifying the null kind.

## `velnora.BoolKind`

`velnora.BoolKind` is the `velnora.Kind` constant identifying the bool kind.

## `velnora.IntKind`

`velnora.IntKind` is the `velnora.Kind` constant identifying the integer kind.

## `velnora.FloatKind`

`velnora.FloatKind` is the `velnora.Kind` constant identifying the decimal kind.

## `velnora.StringKind`

`velnora.StringKind` is the `velnora.Kind` constant identifying the string kind.

## `velnora.BytesKind`

`velnora.BytesKind` is the `velnora.Kind` constant identifying the bytes kind.

## `velnora.StructKind`

`velnora.StructKind` is the `velnora.Kind` constant identifying the struct kind.

## `velnora.ListKind`

`velnora.ListKind` is the `velnora.Kind` constant identifying the list kind.

## `velnora.Concrete`

`func Concrete(concrete bool) Option`

Boolean concrete-data option for validation and syntax output.

## `velnora.Raw`

`func Raw() Option`

Option supplied to syntax output.

## `velnora.Final`

`func Final() Option`

Option supplied to a containment comparison.

## `velnora.Definitions`

`func Definitions(include bool) Option`

Boolean definition-field inclusion option for field enumeration.

## `velnora.Hidden`

`func Hidden(include bool) Option`

Boolean hidden-field inclusion option for field enumeration.

## `velnora.Optional`

`func Optional(include bool) Option`

Boolean optional-field inclusion option for field enumeration.

## `velnora.IsIncomplete`

`func IsIncomplete(err error) bool` reports whether an error denotes incompleteness. It accepts nil as well as errors from validation and scalar reads.

## `velnora.ErrAbove`

`velnora.ErrAbove` is an exported numeric-conversion error sentinel. A returned conversion error can be compared directly to this sentinel.

## `velnora.ErrBelow`

`velnora.ErrBelow` is an exported numeric-conversion error sentinel. A returned conversion error can be compared directly to this sentinel.

## `velnora.Path`

`func (p Path) String() string` returns the VELNORA spelling of a path, including quoted field labels and bracketed integer indices.

The zero-value path can be written as `velnora.Path{}`.

## `velnora.ParsePath`

`func ParsePath(s string) Path`

Accepts a VELNORA field/index path string, with dot-separated labels, quoted labels and bracketed integer indices.

## `velnora.MakePath`

`func MakePath(selectors ...Selector) Path`

Accepts selectors and returns a path.

## `velnora.Def`

`func Def(s string) Selector`

Accepts a definition label string and returns its selector.

## `velnora.Hid`

`func Hid(name, pkg string) Selector`

Accepts a hidden label and its package string and returns its selector.

## `velnora.Selector`

`func (sel Selector) String() string` returns a VELNORA selector spelling, using VELNORA label quoting and the suffix `?` for an optional field selector.

`func (sel Selector) Unquoted() string` returns the field label as text without VELNORA quoting.

`func (sel Selector) Type() SelectorType` returns the selector category.

## `velnora.SelectorType`

`func (t SelectorType) String() string` returns the category label `StringLabel`, `DefinitionLabel`, `HiddenLabel` or `HiddenDefinitionLabel`. An optional constraint is rendered as `StringLabel|OptionalConstraint`.

## `velnora.Attribute`

`func (a *Attribute) Err() error` returns nil or an attribute-access error.

`func (a *Attribute) Name() string` returns the attribute name.

`func (a *Attribute) String(pos int) (string, error)` returns a positional string argument and nil, or a non-nil error. The argument position is zero-based.

`func (a *Attribute) Lookup(pos int, key string) (val string, found bool, err error)` returns a keyed argument’s text, whether it was found, and an error. The position identifies where the keyed-argument search begins.

## `errors.Errors`

Import `velnoralang.invalid/go/velnora/errors`. The call `errors.Errors(err)` uses `func Errors(err error) []Error` returns the individual errors exposed for a diagnostic.

## `errors.Error`

`Path() []string` on an `errors.Error` gives the affected value’s path as field labels or decimal list-index strings. A root path is nil.

## `errors.Positions`

The call `errors.Positions(err)` uses `func Positions(err error) []token.Pos` and returns the source positions carried by an error.

## `token.Pos`

`Filename() string`, `Line() int` and `Column() int` expose the filename and one-based source coordinates.

`IsValid() bool` reports whether the location is valid.

`HasAbsPos() bool` reports whether the position corresponds to an explicit source position.

## `load.Instances`

Import `velnoralang.invalid/go/velnora/load`. `func Instances(args []string, c *Config) []*build.Instance` accepts package selectors or source filenames and a loading configuration, and returns package instances.

## `load.Config`

`load.Config` exposes `Dir string`, the base directory for resolution, and `Tags []string`, build-condition names or injection entries written `<key>` or `<key>=<value>`.

## `build.Instance`

A `build.Instance` exposes `Err errors.Error`, nil or the loading error, and `ImportPath string`, the generated package import path.

## `format.Source`

Import `velnoralang.invalid/go/velnora/format`. The call `format.Source(b)` uses `func Source(b []byte, opt ...Option) ([]byte, error)` without options. It returns formatted VELNORA source bytes and nil error, or a non-nil formatting error.

## `format.Node`

The call `format.Node(node)` uses `func Node(n ast.Node, opt ...Option) ([]byte, error)` without options. Returns VELNORA source bytes for the supplied syntax node and nil error, or a non-nil formatting error.

## `parser.ParseFile`

Import `velnoralang.invalid/go/velnora/parser`. `parser.ParseFile` has signature `func ParseFile(filename string, src any, mode ...Option) (f *ast.File, err error)`. Source is a string or nil to read the named file. Calls use no options or `parser.ParseComments`. Returns a source-file node and nil, or a non-nil parse error.

## `parser.ParseComments`

`parser.ParseComments` is a parser `Option` for retaining source comments in the returned syntax.

## `ast.File`

Import `velnoralang.invalid/go/velnora/ast`. `ast.File` is a source-file node. Its public `Decls []Decl` holds top-level declarations.

`ast.Decl` is the declaration-node interface; `*ast.Field` is one of its implementations.

## `ast.Expr`

`ast.Expr` is the expression-node interface accepted by `BuildExpr` and returned by schema generation.

## `ast.Node`

`ast.Node` is the syntax-node interface exchanged with `Syntax`, `format.Node` and `ast.Walk`.

## `ast.Field`

`ast.Field` is a field-declaration node. Public members read by callers are `Label Label` and `Value Expr`.

## `ast.ImportDecl`

`ast.ImportDecl` is an import-declaration node with `Specs []*ImportSpec`.

## `ast.ImportSpec`

`ast.ImportSpec` has `Path *BasicLit` for the quoted import path.

## `ast.BasicLit`

`ast.BasicLit` exposes `Value string` holding the literal source spelling, including quotation marks for an import path.

## `ast.CommentGroup`

`func (g *CommentGroup) Text() string` returns comment content as text.

## `ast.LabelName`

`ast.LabelName(field.Label)` has signature `func LabelName(l Label) (name string, isIdent bool, err error)`. The name result is the field label’s text; a non-nil error reports a label that cannot supply such a name.

## `ast.Comments`

`ast.Comments(node)` has signature `func Comments(n Node) []*CommentGroup` and returns the source comments associated with that node.

## `ast.Walk`

`ast.Walk(node, before, nil)` has signature `func Walk(node Node, before func(Node) bool, after func(Node))`. The callback receives syntax nodes; its boolean selects whether their child nodes are visited.

## `modconfig.NewResolver`

Import `velnoralang.invalid/go/mod/modconfig`. `modconfig.NewResolver(nil)` has signature `func NewResolver(cfg *Config) (*Resolver, error)`. Returns a registry resolver and nil, or a non-nil configuration error.

## `modregistry.NewClientWithResolver`

Import `velnoralang.invalid/go/mod/modregistry`. `modregistry.NewClientWithResolver(resolver)` has signature `func NewClientWithResolver(resolver Resolver) *Client` and accepts the registry resolver.

## `modregistry.Client`

`func (c *Client) ModuleVersions(ctx context.Context, m string) ([]string, error)` accepts a context and module path and returns version strings and nil, or a non-nil error.

`func (c *Client) GetModule(ctx context.Context, m module.Version) (*Module, error)` returns a module handle and nil, or a non-nil error.

## `modregistry.Module`

`func (m *Module) ModuleFile(ctx context.Context) ([]byte, error)` returns the module metadata as VELNORA source bytes and nil, or a non-nil error.

## `modregistry.ErrNotFound`

`modregistry.ErrNotFound` is the exported not-found sentinel. A returned error denoting an unavailable module version satisfies `errors.Is(err, modregistry.ErrNotFound)`.

## `module.NewVersion`

Import `velnoralang.invalid/go/mod/module`. `module.NewVersion(path, version)` has signature `func NewVersion(path string, version string) (Version, error)`. Returns a module-version value and nil, or a non-nil error.

## `velnorago.Context`

Import `velnoralang.invalid/go/velnorago`. The context is constructed as `&velnorago.Context{}`.

`func (c *Context) Constrain(x interface{}, constraints string) error` accepts a pointer to a Go value and a VELNORA constraint string. Its error reports association failure; nil reports successful association.

`func (c *Context) Validate(x interface{}) error` accepts the Go value pointer and returns nil on validation success or a non-nil error on failure.

`func (c *Context) Complete(x interface{}) error` accepts a Go struct pointer as an input and output destination. Nil reports completion success; a non-nil error reports failure. The caller observes the destination’s fields after the call.

## `jsonschema.Extract`

Import `velnoralang.invalid/go/encoding/jsonschema`. `jsonschema.Extract` has signature `func Extract(data velnora.InstanceOrValue, cfg *Config) (*ast.File, error)`. The data argument is a `velnora.Value` containing a JSON Schema document. Returns VELNORA syntax as `*ast.File` and nil, or a non-nil extraction error.

## `jsonschema.Config`

`Root string` is the JSON reference identifying the selected schema location.

`SingleRoot bool` is the single-schema root selection switch.

`Roots []string` is the JSON references identifying selected schema locations.

`MapRef func(loc SchemaLoc) (importPath string, relPath velnora.Path, err error)` is the caller callback mapping a schema location to a VELNORA import path and relative VELNORA path, or an error.

`DefaultVersion Version` is the input schema dialect selection.

`Strict bool` is the combined strict-checking switch.

`StrictKeywords bool` is the keyword-checking switch.

`StrictFeatures bool` is the feature-checking switch.

## `jsonschema.SchemaLoc`

The `MapRef` callback receives `jsonschema.SchemaLoc`. The read members are `IsLocal bool`, indicating whether the location is in the supplied document, and `Path velnora.Path`, its location within that document, readable through `Path.String()`.

## `jsonschema.ParseVersion`

`jsonschema.ParseVersion` has signature `func ParseVersion(sv string) (Version, error)`. Its argument is a JSON Schema dialect URI; the return is a dialect value and nil, or a non-nil error.

## `jsonschema.VersionUnknown`

`jsonschema.VersionUnknown` is a `jsonschema.Version` constant carrying an unspecified dialect selection.

## `jsonschema.VersionOpenAPI`

`jsonschema.VersionOpenAPI` is a `jsonschema.Version` constant carrying the OpenAPI schema dialect selection.

## `jsonschema.GenerateConfig`

`Version Version` carries the target JSON Schema dialect.

`ExplicitOpen bool` is the explicit-open output selection switch.

## `jsonschema.Generate`

`jsonschema.Generate` has signature `func Generate(v velnora.Value, cfg *GenerateConfig) (ast.Expr, error)`. Returns a JSON Schema expression and nil error, or a non-nil generation error. The expression can be built as VELNORA and marshaled to a JSON schema document.

## `jsonschema.GenerateMany`

`jsonschema.GenerateMany` has signature `func GenerateMany(values []velnora.Value, sharedSchemaRoot string, cfg *GenerateConfig) ([]ast.Expr, map[string]ast.Expr, error)`. The input is an ordered list of schemas and a JSON reference prefix for shared definitions. The first result has one schema expression at each corresponding input position. The map associates shared definition names with schema expressions; the error is nil on success.

## `openapi.Extract`

Import `velnoralang.invalid/go/encoding/openapi`. `openapi.Extract` has signature `func Extract(data velnora.InstanceOrValue, c *Config) (*ast.File, error)`. The supplied value contains an OpenAPI document. The result is VELNORA source-file syntax and nil, or a non-nil error. Component definitions are addressed with `#<component-name>`.

## `openapi.Config`

`Version string` carries the OpenAPI document version.

`ExpandReferences bool` is the reference-expansion selection switch.

`StrictFeatures bool` is the strict-feature selection switch.

## `openapi.Gen`

`openapi.Gen` has signature `func Gen(inst velnora.InstanceOrValue, c *Config) ([]byte, error)`. Returns a JSON-encoded OpenAPI document and nil, or a non-nil error.

## `jsonschema.ExtractCRDs`

`jsonschema.ExtractCRDs` has signature `func ExtractCRDs(data velnora.Value, cfg *CRDConfig) ([]*ExtractedCRD, error)`. Calls pass a resource document value and nil configuration. Returns extracted resource descriptions and nil, or a non-nil error.

## `jsonschema.ExtractedCRD`

`Versions map[string]*ast.File` associates resource-version names with VELNORA schema source-file nodes. Building a version file yields the resource schema at the resulting value root.

`Data *CRDSpec` holds extracted resource description data. Its JSON representation is an object containing `spec` with `group` (string), `names` (object) and `scope` (string). The `names` object carries `kind`, `plural` and `singular` string fields.

## `protobuf.Config`

Import `velnoralang.invalid/go/encoding/protobuf`. `protobuf.Config` exposes `Root string`, the project root directory, and `Paths []string`, the Protobuf include directories.

`EnumMode string` carries the enum representation selection.

The `EnumMode` selection operands are `"int"` for numeric enum data and `"json"` for string enum data.

## `protobuf.Extract`

`protobuf.Extract` has signature `func Extract(filename string, src any, c *Config) (f *ast.File, err error)`. Calls supply a filename, Protobuf source as a string, and configuration. Returns VELNORA source-file syntax and nil, or a non-nil import error. Message definitions use `#<message-name>`. The enum identity map is addressed as `#<enum-name>_value` and has original enum names as keys and their integer identities as values.

## `protobuf.NewExtractor`

`protobuf.NewExtractor` has signature `func NewExtractor(c *Config) *Extractor` and accepts a configuration pointer.

## `protobuf.Extractor`

`func (b *Extractor) AddFile(filename string, src interface{}) error` is called with a filename and nil to read a Protobuf file. Returns nil or a non-nil import error.

`func (b *Extractor) Instances() (instances []*build.Instance, err error)` returns generated VELNORA package instances and nil, or a non-nil import error.

## `strings.Join`

VELNORA import path: `"strings"`. Member: `strings.Join`.

`Join: (elems: [...string], sep: string) -> string`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `strings.Split`

VELNORA import path: `"strings"`. Member: `strings.Split`.

`Split: (s: string, sep: string) -> [...string]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `strings.Replace`

VELNORA import path: `"strings"`. Member: `strings.Replace`.

`Replace: (s: string, old: string, new: string, n: int) -> string`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `strings.Repeat`

VELNORA import path: `"strings"`. Member: `strings.Repeat`.

`Repeat: (s: string, count: int) -> string`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `strings.ToUpper`

VELNORA import path: `"strings"`. Member: `strings.ToUpper`.

`ToUpper: (s: string) -> string`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `strings.ToLower`

VELNORA import path: `"strings"`. Member: `strings.ToLower`.

`ToLower: (s: string) -> string`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `strings.Trim`

VELNORA import path: `"strings"`. Member: `strings.Trim`.

`Trim: (s: string, cutset: string) -> string`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `strings.SliceRunes`

VELNORA import path: `"strings"`. Member: `strings.SliceRunes`.

`SliceRunes: (s: string, start: int, end: int) -> string`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `strings.ByteSlice`

VELNORA import path: `"strings"`. Member: `strings.ByteSlice`.

`ByteSlice: (b: bytes | string, start: int, end: int) -> bytes`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `strings.MinRunes`

VELNORA import path: `"strings"`. Member: `strings.MinRunes`.

`MinRunes(min: int) -> validator(string)`. A validator is supplied as a VELNORA constraint with `&`. Refusal is carried by the resulting VELNORA value’s error.

## `strings.MaxRunes`

VELNORA import path: `"strings"`. Member: `strings.MaxRunes`.

`MaxRunes(max: int) -> validator(string)`. A validator is supplied as a VELNORA constraint with `&`. Refusal is carried by the resulting VELNORA value’s error.

## `regexp.Match`

VELNORA import path: `"regexp"`. Member: `regexp.Match`.

`Match: (pattern: string, s: string) -> bool`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `regexp.Find`

VELNORA import path: `"regexp"`. Member: `regexp.Find`.

`Find: (pattern: string, s: string) -> string`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `regexp.FindAll`

VELNORA import path: `"regexp"`. Member: `regexp.FindAll`.

`FindAll: (pattern: string, s: string, n: int) -> [...string]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `regexp.FindSubmatch`

VELNORA import path: `"regexp"`. Member: `regexp.FindSubmatch`.

`FindSubmatch: (pattern: string, s: string) -> [...string]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `regexp.ReplaceAll`

VELNORA import path: `"regexp"`. Member: `regexp.ReplaceAll`.

`ReplaceAll: (pattern: string, src: string, repl: string) -> string`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `list.Concat`

VELNORA import path: `"list"`. Member: `list.Concat`.

`Concat: (a: [...]) -> [...]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `list.Repeat`

VELNORA import path: `"list"`. Member: `list.Repeat`.

`Repeat: (x: [...], count: int) -> [...]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `list.Reverse`

VELNORA import path: `"list"`. Member: `list.Reverse`.

`Reverse: (x: [...]) -> [...]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `list.Take`

VELNORA import path: `"list"`. Member: `list.Take`.

`Take: (x: [...], n: int) -> [...]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `list.Drop`

VELNORA import path: `"list"`. Member: `list.Drop`.

`Drop: (x: [...], n: int) -> [...]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `list.Slice`

VELNORA import path: `"list"`. Member: `list.Slice`.

`Slice: (x: [...], i: int, j: int) -> [...]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `list.FlattenN`

VELNORA import path: `"list"`. Member: `list.FlattenN`.

`FlattenN: (xs: _, depth: int) -> [...]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `list.Sort`

VELNORA import path: `"list"`. Member: `list.Sort`.

`Sort(list: [...], cmp: {x: _, y: _, less: bool}) -> [...]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

In the comparator struct, `x` and `y` are the comparison operands and `less` is the boolean comparison result.

## `list.SortStrings`

VELNORA import path: `"list"`. Member: `list.SortStrings`.

`SortStrings: (a: [...string]) -> [...string]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `list.SortStable`

VELNORA import path: `"list"`. Member: `list.SortStable`.

`SortStable(list: [...], cmp: {x: _, y: _, less: bool}) -> [...]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

In the comparator struct, `x` and `y` are the comparison operands and `less` is the boolean comparison result.

## `list.Sum`

VELNORA import path: `"list"`. Member: `list.Sum`.

`Sum: (xs: [...number]) -> number`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `list.Product`

VELNORA import path: `"list"`. Member: `list.Product`.

`Product: (xs: [...number]) -> number`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `list.Min`

VELNORA import path: `"list"`. Member: `list.Min`.

`Min: (xs: [...number]) -> number`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `list.Max`

VELNORA import path: `"list"`. Member: `list.Max`.

`Max: (xs: [...number]) -> number`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `list.MinItems`

VELNORA import path: `"list"`. Member: `list.MinItems`.

`MinItems(n: int) -> validator([...])`. A validator is supplied as a VELNORA constraint with `&`. Refusal is carried by the resulting VELNORA value’s error.

## `list.MaxItems`

VELNORA import path: `"list"`. Member: `list.MaxItems`.

`MaxItems(n: int) -> validator([...])`. A validator is supplied as a VELNORA constraint with `&`. Refusal is carried by the resulting VELNORA value’s error.

## `list.UniqueItems`

VELNORA import path: `"list"`. Member: `list.UniqueItems`.

`UniqueItems: validator([...])`. A validator is supplied as a VELNORA constraint with `&`. Refusal is carried by the resulting VELNORA value’s error.

## `list.MatchN`

VELNORA import path: `"list"`. Member: `list.MatchN`.

`MatchN(n: _, matchValue: _) -> validator([...])`. A validator is supplied as a VELNORA constraint with `&`. Refusal is carried by the resulting VELNORA value’s error.

## `math.Floor`

VELNORA import path: `"math"`. Member: `math.Floor`.

`Floor: (x: number) -> int`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `math.Ceil`

VELNORA import path: `"math"`. Member: `math.Ceil`.

`Ceil: (x: number) -> int`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `math.Trunc`

VELNORA import path: `"math"`. Member: `math.Trunc`.

`Trunc: (x: number) -> int`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `math.Round`

VELNORA import path: `"math"`. Member: `math.Round`.

`Round: (x: number) -> int`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `math.RoundToEven`

VELNORA import path: `"math"`. Member: `math.RoundToEven`.

`RoundToEven: (x: number) -> int`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `math.MultipleOf`

VELNORA import path: `"math"`. Member: `math.MultipleOf`.

`MultipleOf(y: number) -> validator(number)`. A validator is supplied as a VELNORA constraint with `&`. Refusal is carried by the resulting VELNORA value’s error.

## `struct.MinFields`

VELNORA import path: `"struct"`. Member: `struct.MinFields`.

`MinFields(n: int) -> validator({...})`. A validator is supplied as a VELNORA constraint with `&`. Refusal is carried by the resulting VELNORA value’s error.

## `struct.MaxFields`

VELNORA import path: `"struct"`. Member: `struct.MaxFields`.

`MaxFields(n: int) -> validator({...})`. A validator is supplied as a VELNORA constraint with `&`. Refusal is carried by the resulting VELNORA value’s error.

## `time.ToUnixNano`

VELNORA import path: `"time"`. Member: `time.ToUnixNano`.

`ToUnixNano: (value: string) -> int`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

The integer output is Unix time in nanoseconds.

## `time.Parse`

VELNORA import path: `"time"`. Member: `time.Parse`.

`Parse: (layout: string, value: string) -> string`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

Timestamp results are strings in the selected layout.

## `time.FormatString`

VELNORA import path: `"time"`. Member: `time.FormatString`.

`FormatString: (layout: string, value: string) -> string`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

Timestamp results are strings in the selected layout.

## `time.ParseDuration`

VELNORA import path: `"time"`. Member: `time.ParseDuration`.

`ParseDuration: (s: string) -> int`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

The integer output represents nanoseconds.

## `time.FormatDuration`

VELNORA import path: `"time"`. Member: `time.FormatDuration`.

`FormatDuration: (d: int) -> string`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

The integer argument represents nanoseconds.

## `time.Unix`

VELNORA import path: `"time"`. Member: `time.Unix`.

`Unix: (sec: int, nsec: int) -> string`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

The arguments are Unix seconds and a nanosecond offset; the output is a timestamp string.

## `time.ToUnix`

VELNORA import path: `"time"`. Member: `time.ToUnix`.

`ToUnix: (value: string) -> int`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

The integer output is Unix time in seconds.

## `time.Time`

VELNORA import path: `"time"`. Member: `time.Time`.

`Time: validator(string)`. A validator is supplied as a VELNORA constraint with `&`. Refusal is carried by the resulting VELNORA value’s error.

## `net.IP`

VELNORA import path: `"net"`. Member: `net.IP`.

`IP(ip: string | [...int]) -> bool; IP: validator(string | [...int])`. A validator is supplied as a VELNORA constraint with `&`. Refusal is carried by the resulting VELNORA value’s error.

## `net.IPv4`

VELNORA import path: `"net"`. Member: `net.IPv4`.

`IPv4(ip: string | [...int]) -> bool`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `net.IPv6`

VELNORA import path: `"net"`. Member: `net.IPv6`.

`IPv6(ip: string | [...int]) -> bool`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `net.ToIP4`

VELNORA import path: `"net"`. Member: `net.ToIP4`.

`ToIP4(ip: string | [...int]) -> [...int]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

The result is a VELNORA list of integer octets.

## `net.ToIP16`

VELNORA import path: `"net"`. Member: `net.ToIP16`.

`ToIP16(ip: string | [...int]) -> [...int]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

The result is a VELNORA list of integer octets.

## `net.ParseIP`

VELNORA import path: `"net"`. Member: `net.ParseIP`.

`ParseIP(s: string) -> [...int]`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

The result is a VELNORA list of integer octets.

## `net.IPString`

VELNORA import path: `"net"`. Member: `net.IPString`.

`IPString(ip: string | [...int]) -> string`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `net.IPCIDR`

VELNORA import path: `"net"`. Member: `net.IPCIDR`.

`IPCIDR(ip: string) -> bool; IPCIDR: validator(string)`. A validator is supplied as a VELNORA constraint with `&`. Refusal is carried by the resulting VELNORA value’s error.

## `md5.Sum`

VELNORA import path: `"crypto/md5"`. Member: `md5.Sum`.

`Sum: (data: bytes | string) -> bytes`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `sha1.Sum`

VELNORA import path: `"crypto/sha1"`. Member: `sha1.Sum`.

`Sum: (data: bytes | string) -> bytes`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `sha256.Sum224`

VELNORA import path: `"crypto/sha256"`. Member: `sha256.Sum224`.

`Sum224: (data: bytes | string) -> bytes`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `sha256.Sum256`

VELNORA import path: `"crypto/sha256"`. Member: `sha256.Sum256`.

`Sum256: (data: bytes | string) -> bytes`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `sha512.Sum384`

VELNORA import path: `"crypto/sha512"`. Member: `sha512.Sum384`.

`Sum384: (data: bytes | string) -> bytes`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `sha512.Sum512`

VELNORA import path: `"crypto/sha512"`. Member: `sha512.Sum512`.

`Sum512: (data: bytes | string) -> bytes`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `sha512.Sum512_224`

VELNORA import path: `"crypto/sha512"`. Member: `sha512.Sum512_224`.

`Sum512_224: (data: bytes | string) -> bytes`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `sha512.Sum512_256`

VELNORA import path: `"crypto/sha512"`. Member: `sha512.Sum512_256`.

`Sum512_256: (data: bytes | string) -> bytes`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `hmac.Sign`

VELNORA import path: `"crypto/hmac"`. Member: `hmac.Sign`.

`Sign: (hashName: string, key: bytes | string, data: bytes | string) -> bytes`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `ed25519.Valid`

VELNORA import path: `"crypto/ed25519"`. Member: `ed25519.Valid`.

`Valid(publicKey: bytes | string, message: bytes | string, signature: bytes | string) -> bool`. The return is a VELNORA value of the indicated type. An evaluation failure is carried by that value’s error.

## `encoding/base64.Encode`

VELNORA import path: `"encoding/base64"`. `Encode: (encoding: null, src: bytes | string) -> string`. The returned VELNORA value carries the result; evaluation errors are exposed on that value.

## `encoding/base64.Decode`

VELNORA import path: `"encoding/base64"`. `Decode: (encoding: null, s: string) -> bytes`. The returned VELNORA value carries the result; evaluation errors are exposed on that value.

## `encoding/hex.Encode`

VELNORA import path: `"encoding/hex"`. `Encode: (src: bytes | string) -> string`. The returned VELNORA value carries the result; evaluation errors are exposed on that value.

## `encoding/hex.Decode`

VELNORA import path: `"encoding/hex"`. `Decode: (s: string) -> bytes`. The returned VELNORA value carries the result; evaluation errors are exposed on that value.

## `encoding/json.UnmarshalStream`

VELNORA import path: `"encoding/json"`. `UnmarshalStream: (data: bytes | string) -> _`. The returned VELNORA value carries the result; evaluation errors are exposed on that value. The result is a list of decoded documents.

## `encoding/yaml.UnmarshalStream`

VELNORA import path: `"encoding/yaml"`. `UnmarshalStream: (data: bytes | string) -> _`. The returned VELNORA value carries the result; evaluation errors are exposed on that value. The result is a list of decoded documents.

## `encoding/json.Marshal`

VELNORA import path: `"encoding/json"`. `Marshal: (v: _) -> string`. The returned VELNORA value carries the result; evaluation errors are exposed on that value.

## `time.RFC3339`

VELNORA import path: `"time"`. `time.RFC3339` is a string-valued timestamp-layout constant accepted by the corresponding functions.

## `time.RFC3339Nano`

VELNORA import path: `"time"`. `time.RFC3339Nano` is a string-valued timestamp-layout constant accepted by the corresponding functions.

## `hmac.MD5`

VELNORA import path: `"crypto/hmac"`. `hmac.MD5` is a string-valued digest-selection constant accepted by the corresponding functions.

## `hmac.SHA1`

VELNORA import path: `"crypto/hmac"`. `hmac.SHA1` is a string-valued digest-selection constant accepted by the corresponding functions.

## `hmac.SHA224`

VELNORA import path: `"crypto/hmac"`. `hmac.SHA224` is a string-valued digest-selection constant accepted by the corresponding functions.

## `hmac.SHA256`

VELNORA import path: `"crypto/hmac"`. `hmac.SHA256` is a string-valued digest-selection constant accepted by the corresponding functions.

## `hmac.SHA384`

VELNORA import path: `"crypto/hmac"`. `hmac.SHA384` is a string-valued digest-selection constant accepted by the corresponding functions.

## `hmac.SHA512`

VELNORA import path: `"crypto/hmac"`. `hmac.SHA512` is a string-valued digest-selection constant accepted by the corresponding functions.

## `hmac.SHA512_224`

VELNORA import path: `"crypto/hmac"`. `hmac.SHA512_224` is a string-valued digest-selection constant accepted by the corresponding functions.

## `hmac.SHA512_256`

VELNORA import path: `"crypto/hmac"`. `hmac.SHA512_256` is a string-valued digest-selection constant accepted by the corresponding functions.

## `list.Descending`

VELNORA import path: `"list"`. `list.Descending` is the comparator value supplied to `list.Sort`.

## `velnora export`

`velnora export [inputs]` accepts VELNORA files, data files, package selectors and format-qualified input operands. Results use the selected output encoding.

`-e <expression>` selects an expression and can be repeated. Each selected result has its own document in the output stream.

`--out <encoding>` selects the output representation. This command selects concrete-data output.

`-o <encoding>:<filename>` names an output destination together with its encoding.

`-d <schema-expression>` identifies the schema bound to data inputs.

`-l <label-expression>` gives a computed placement label.

`-t <tag>` supplies a build-condition tag or `<key>=<value>` injection and can be repeated. `-T` requests system-variable injection.

`--language-version <version>` supplies the caller-selected VELNORA language version.

An INI export diagnostic carries the affected location in the slot ` at <path>:` on stderr, followed by explanatory text.

## `velnora eval`

`velnora eval --out velnora <inputs>` selects schema output and delivers VELNORA source text on stdout.

## `velnora import`

`velnora import [mode] [inputs]` accepts input filenames and optional input interpretation qualifiers. The mode `proto` selects Protobuf schema input. Generated documents are VELNORA source.

`-o <filename>` selects the generated VELNORA destination. `-o -` carries generated VELNORA source on stdout. `-f` requests overwrite of an existing output file.

`--list` selects list composition. Repeated `-l <label-expression>` arguments select nested placement labels. `--with-context` supplies contextual names to these expressions.

The expression context exposes `data` (the source record), `filename` (the source filename string), `index` (the zero-based record index) and `recordCount` (the total records in that input). Placement expressions can call `path.Base(filename)`.

`--files` writes separate generated VELNORA documents beside the input, using filenames with the `.velnora` extension.

Input conversion failures identify the source filename on stderr.

A placement-conflict diagnostic on stderr begins `<path>: <category>`; the category prefix is `conflicting values` or `invalid value`, followed by a space, colon or end of line.

## `velnora vet`

`velnora vet [inputs]` accepts configurations and schema-bound data inputs. Successful validation emits no stdout or stderr content.

`-c` explicitly requests concrete configuration validation; `-c=false` selects consistency validation.

Repeated `-d <schema-expression>` arguments select schemas.

`--list` selects list-shaped stream validation input.

A field diagnostic header begins `<path>: <category>` and can be followed by explanatory text. The fixed category prefix is `conflicting values` or `invalid value` for a conflict, `field is required` for a missing required field, and `incomplete value` for an unresolved value. Category details are separated from the prefix by a space or colon. Source-location lines accompany detailed diagnostics.

Detailed source-location lines use indented `./<relative-filename>:<line>:<column>` slots for relative inputs.

## `velnora fmt`

`velnora fmt [inputs]` accepts selected source files. The operand `-` reads source from stdin and delivers formatted source on stdout. Selected file operands are the destinations for file formatting.

`--check` carries a formatting mismatch as exit status `1` and writes a newline-delimited list of the affected relative input paths on stdout. The stdin input is identified by `-`. A clean check exits `0` and has empty stdout.

`--diff` delivers a unified diff on stdout. It can be combined with `--check`. A difference-only request exits `0`; with `--check` a formatting mismatch exits `1`. No differences produce empty stdout.

A source-formatting failure delivers no formatted document on stdout and reports its source location on stderr.

## `velnora def`

`velnora def [inputs]` delivers consolidated VELNORA source text on stdout.

`-e <expression>` selects the value represented by the output source.

`--inline-imports` selects import expansion for the output document.

## `velnora trim`

`velnora trim [inputs]` uses selected VELNORA source files as rewrite destinations. The operand `-` reads stdin and delivers rewritten VELNORA source on stdout.

`-n` selects simulation of the requested trim.

## `velnora fix`

`velnora fix [packages]` rewrites the selected module’s VELNORA source files.

`-f` selects partial conversion. `--exp=<name>[,<name>...]` requests named language migrations.

Conversion and loading failures identify the affected source filename on stderr.

The migration selectors are spelled `aliasv2` and `explicitopen`.

## `velnora get go`

`velnora get go [options] <package>` accepts a Go package selector. Generated Go declarations are VELNORA definitions named `#<Go-declaration-name>`.

`--local` selects source-package directories as generated-package destinations.

`--outfile <filename>` selects one generated VELNORA source file as the destination.

`--codec <codec>[,<codec>...]` supplies the field-encoding preference list.

Repeated `--omit <package>.<declaration>` or `--omit <package>.<type>.<method>` operands identify declarations or serialization methods to omit.

## `velnora get crd`

`velnora get crd [--group <group>] <files>` reads resource documents and writes generated VELNORA schemas.

For each generated resource version, the output path relative to the working directory is `<version>/<singular>.velnora`. Here `version` is the declared version name and `singular` is the resource’s singular name. The schema definition is named `#<kind>`.

## `velnora mod init`

`velnora mod init [--language-version <version>] <module>`. The operation’s completion is carried by its exit status and diagnostics.

`--language-version <version>` supplies the module’s declared VELNORA language version. The module description destination is `velnora.mod/module.velnora`.

## `velnora mod edit`

`velnora mod edit [options]`. The operation’s completion is carried by its exit status and diagnostics.

`--language-version <version>` names the declared language version.

`--module <module-path>` names the module identity.

`--require <module-path>@<version>` names a dependency requirement.

`--drop-require <module-path>@<major-version>` names a dependency requirement to remove.

`--replace <module-path>@<major-version>=<replacement>` names a local replacement entry.

`--drop-replace <module-path>@<major-version>` names a local replacement entry to remove.

A replacement operand is a relative directory path or a module path carrying a full version.

## `velnora mod rename`

`velnora mod rename <new-module-path>`. The operation’s completion is carried by its exit status and diagnostics.

## `velnora mod get`

`velnora mod get <module-path>@<version-query>`. The operation’s completion is carried by its exit status and diagnostics.

Version-query syntax is `@<semantic-version>`, `@v<major>`, `@v<major>.<minor>` or `@latest` after the module path.

## `velnora mod tidy`

`velnora mod tidy [--check] [--local-only]`. The operation’s completion is carried by its exit status and diagnostics.

`--check` selects a non-writing metadata check; a change-needed result is carried as command failure.

`--local-only` selects `velnora.mod/local-module.velnora` as the metadata edit destination.

## `velnora mod publish`

`velnora mod publish [--dry-run] <version>`. The operation’s completion is carried by its exit status and diagnostics.

`--dry-run` selects a publication preview.

## `velnora mod mirror`

`velnora mod mirror --from <registry> --to <registry> [--no-deps] <module>@<version>`. The operation’s completion is carried by its exit status and diagnostics.

`--from <registry>` names the source registry.

`--to <registry>` names the destination registry.

`--no-deps` selects copying of only the named module.

## `velnora mod registry`

`velnora mod registry <listen-address>` starts a local registry. The listen address is `<host>:<port>`; a caller can request port `0`.

The first stdout line is `listening on <address>` followed by LF. The placeholder is the bound host and numeric port.

The service exits `0` when terminated with SIGTERM.

## `velnora mod upgrade`

`velnora mod upgrade [--force] <version>` accepts a target VELNORA language version. Source files and `velnora.mod/module.velnora` are the rewrite destinations.

`--force` selects the forced module upgrade policy.

Review notices and unconverted-file diagnostics on stderr identify the affected source path.

## `velnora.mod/module.velnora`

The module description path is `velnora.mod/module.velnora`, relative to the module root. It is VELNORA source.

`module: <string>` carries the module identity. `language: {version: <string>}` carries the declared language version. The version string is a lowercase `v` followed by a canonical semantic version including its patch component.

`deps` is an object keyed by module path. Each entry’s `v` is its version string; `default` is a boolean default-major selector.

`source: {kind: <string>}` records the module source kind used in published module descriptions.

## `velnora.mod/local-module.velnora`

`velnora.mod/local-module.velnora` is the main module’s local dependency description, encoded as VELNORA source. It carries a `deps` object keyed by module path. A dependency entry’s `replaceWith string` names a replacement module or directory.

## `VELNORA_REGISTRY`

The environment variable `VELNORA_REGISTRY` carries registry routing configuration. A registry address is `<host>:<port>` with `+insecure` appended for an HTTP registry. Multiple entries are comma-separated; a path-specific entry is `<module-path-prefix>=<registry-address>` alongside the default registry address.

The registry-destination sentinel `none` denotes no registry.

## `VELNORA_EXPERIMENT`

The environment variable `VELNORA_EXPERIMENT` selects optional conversion features. The value `openapiv2` names whole-document OpenAPI conversion; the empty string supplies no experiment selection.

## `json`

The encoding name is `json` and the filename extension is `.json`. A JSON document represents an object, array or scalar. A JSON result stream consists of successive JSON documents separated by whitespace. Objects map names to values; arrays carry positional elements.

A VELNORA byte value is represented in JSON as a base64 string.

## `jsonl`

The encoding name is `jsonl` and the filename extension is `.jsonl`. Input is a stream with one JSON value on each record line. Exported output is a sequence of JSON documents separated by whitespace.

## `yaml`

The encoding name is `yaml` and the filename extension is `.yaml`. Input and output use YAML documents; a multi-document stream uses YAML document separators `---`.

## `toml`

The encoding name is `toml` and the filename extension is `.toml`. Input and output use TOML property assignments and tables for nested objects.

## `ini`

The encoding name is `ini` and the filename extension is `.ini`. A flavor qualifier is written `ini+flavor=<flavor>` for output and `ini+flavor=<flavor>:` before input filenames. The flavor names are `git`, `python`, `systemd` and `windows`. The document has global key/value assignments and named sections; Git uses its subsection syntax.

## `text`

Input is selected with `text:` before a filename; `.txt` identifies text files. `--out text` writes the string content as UTF-8 followed by one terminating LF to stdout.

## `binary`

Input is selected with `binary:` before a filename. `--out binary` delivers unframed bytes on stdout.

## `xml+koala`

The XML input interpretation qualifier is `xml+koala:` before the filename. The generic XML input qualifier is spelled `xml:`. Output encoding operands are spelled `xml` and `xml+koala`. A completed import carries VELNORA source through its selected destination; refusal uses the command failure carrier.

The imported VELNORA object has a field named `<root-element-name>` whose value is an element object. An element object has child fields named `<child-element-name>`, attribute fields named `$<attribute-name>` with string values, and a `$$` string field for leaf text. A single child name carries an element object; repeated children with that name carry a list of element objects. An empty element is an empty object. These names describe unqualified XML element and attribute names.

## `json+pb`

The input qualifier is `json+pb:` before a JSON filename; the output encoding name is `json+pb`. The data document follows the Protobuf JSON representation and is bound through the supplied VELNORA message schema.

## `textproto`

The input qualifier is `textproto:` before a filename; the output encoding is `textproto`. Documents follow Protobuf text format and are bound through the supplied VELNORA message schema.

## `openapi`

The input interpretation qualifier is `openapi:`; the output encoding name is `openapi`. A VELNORA schema at a document schema position is represented by a definition labeled `#` within the value at that position.

An OpenAPI result is a JSON document. `openapi` is its version string. `info` is document metadata; `paths` contains path entries. `components.schemas` maps component names to schema objects. Schema descriptions use `description string`; object schemas carry `properties` and `required`. A reference uses `$ref string` with a JSON Pointer URI fragment such as `#/<path>`. Schema constraints use the target OpenAPI schema dialect’s JSON vocabulary.

## `JSON Schema`

A generated JSON Schema is a JSON object. `$schema` carries its dialect URI: `http://json-schema.org/draft-07/schema#` or `https://json-schema.org/draft/2020-12/schema`. Dialect selection also accepts `http://json-schema.org/draft-04/schema#`, `http://json-schema.org/draft-06/schema#` and `https://json-schema.org/draft/2019-09/schema` as input identifiers.

Schema fields read by consumers are `type` (type name or type-name array), `const` (a JSON value), `enum` (an array of JSON values), `minimum`, `maximum`, `exclusiveMinimum`, `exclusiveMaximum` and `multipleOf` (numeric constraints), `minLength` and `maxLength` (integer string bounds), `pattern` (a pattern string), `properties` (named schemas), `required` (field-name strings), `additionalProperties` (boolean or schema), `items` (schema or positional schemas), `minItems` and `maxItems` (integer list bounds), `allOf`, `anyOf` and `oneOf` (schema arrays), `$ref` (reference URI), and `$defs` or `definitions` (objects of named schemas). The vocabulary follows the selected JSON Schema dialect.

## `velnora cmd`

`velnora cmd <name> [packages]` selects a workflow declared as `command: <name>: <task-or-task-struct>` in VELNORA tool source. Tool-source filenames end in `_tool.velnora`.

A task exposes `$id string` as its task-type identifier. `$after` accepts a VELNORA reference to a predecessor task or a list of such references. Task fields are accessed by ordinary VELNORA field selection.

Workflow failure diagnostics on stderr identify the affected task using `command.<workflow>.<task>`.

## `tool/exec.Run`

VELNORA import path: `"tool/exec"`. The task schema is `exec.Run` and is supplied as a VELNORA constraint with `&`.

`cmd` is the executable and argument list `[<executable>, <argument>, ...]`; `dir string` is the working directory; `env` is a map from environment names to strings; `stdin string` supplies input. `stdout string` and `stderr string` receive captured output. `success bool` receives process completion success; `mustSucceed bool` selects the completion policy.

## `tool/file.Read`

VELNORA import path: `"tool/file"`. The task schema is `file.Read` and is supplied as a VELNORA constraint with `&`.

`filename string` names the input file; `contents string` receives its contents.

## `tool/file.Create`

VELNORA import path: `"tool/file"`. The task schema is `file.Create` and is supplied as a VELNORA constraint with `&`.

`filename string` names the destination; `contents string` supplies the bytes of UTF-8 file content.

## `tool/file.Append`

VELNORA import path: `"tool/file"`. The task schema is `file.Append` and is supplied as a VELNORA constraint with `&`.

`filename string` names the destination; `contents string` supplies the content to append.

## `tool/file.Symlink`

VELNORA import path: `"tool/file"`. The task schema is `file.Symlink` and is supplied as a VELNORA constraint with `&`.

`filename string` names the symbolic link; `target string` supplies the link target. The created link is observable through the filesystem.

## `tool/file.Glob`

VELNORA import path: `"tool/file"`. The task schema is `file.Glob` and is supplied as a VELNORA constraint with `&`.

`glob string` carries the filename pattern; `files [...string]` receives the matched path strings.

## `tool/file.Mkdir`

VELNORA import path: `"tool/file"`. The task schema is `file.Mkdir` and is supplied as a VELNORA constraint with `&`.

`path string` names the directory; `createParents bool` selects parent-directory creation. The resulting directory is observable through the filesystem.

## `tool/file.MkdirTemp`

VELNORA import path: `"tool/file"`. The task schema is `file.MkdirTemp` and is supplied as a VELNORA constraint with `&`.

`dir string` selects the containing directory and `pattern string` supplies the directory-name pattern. `path string` receives the created directory’s path.

## `tool/file.RemoveAll`

VELNORA import path: `"tool/file"`. The task schema is `file.RemoveAll` and is supplied as a VELNORA constraint with `&`.

`path string` names the directory tree to remove. Its presence is observable through the filesystem.

## `tool/cli.Ask`

VELNORA import path: `"tool/cli"`. The task schema is `cli.Ask` and is supplied as a VELNORA constraint with `&`.

`prompt string` supplies prompt text. `response string` receives a line of caller input from stdin.

## `tool/cli.Print`

VELNORA import path: `"tool/cli"`. The task schema is `cli.Print` and is supplied as a VELNORA constraint with `&`.

`text string` supplies content printed to stdout.

## `tool/os.Getenv`

VELNORA import path: `"tool/os"`. The task schema is `os.Getenv` and is supplied as a VELNORA constraint with `&`.

The struct’s caller-selected field labels name environment variables. Each supplied string field receives the corresponding environment value.

## `tool/http.Do`

VELNORA import path: `"tool/http"`. The task schema is `http.Do`, supplied as a VELNORA constraint with `&`. `method string` names the HTTP method and `url string` supplies the URL.

`request.header` maps header names to strings or lists of strings, and `request.body string` supplies request content. The outgoing request carries that content and a `Content-Length` header counting its bytes. `response.status string` carries `<numeric-status> <reason-phrase>`, `response.statusCode int` carries the numeric code, `response.header` maps header names to lists of strings, and `response.body string` carries response content.
Response header keys use canonical MIME capitalization.

`followRedirects bool` selects redirect following. `timeout string` carries the caller’s duration.

`tls.caCert` accepts PEM certificate content as a string.

## `velnora lsp`

`velnora lsp` serves an editor connection on stdin and stdout. `velnora lsp --listen <address>` starts a shared server; `velnora lsp --remote <address>` connects an editor connection to that server. An address written `unix;<socket-path>` names a Unix-domain socket. The listening socket is created at that path. A failed remote connection returns a nonzero exit status and a diagnostic on stderr.

Messages use JSON-RPC 2.0. Each UTF-8 JSON body is preceded by the ASCII header `Content-Length: <byte-count>\r\n\r\n`, where the count is the body length in bytes. Requests contain `jsonrpc: "2.0"`, `id`, `method` and `params`; notifications omit `id`. Responses carry the request’s `id` and a `result` on success, or an `error` on failure. A client can answer a server request with the same `id` and `result: null`.

Document identifiers use file URIs in `uri`. A `position` is `{line: <integer>, character: <integer>}`: lines are zero-based and characters count UTF-16 code units from the line start. A `range` has `start` and `end` positions, with an exclusive end. A text edit has `range` and `newText`, the replacement string for that span.

## `initialize`

Request method `initialize` accepts `params` containing `processId: null`, `rootUri: <workspace-file-URI>`, `capabilities: <client-capabilities-object>` and `workspaceFolders: null`. Successful initialization is acknowledged through `result`. Client capabilities can be `{}` or include `textDocument: {codeAction: {resolveSupport: {properties: ["edit"]}}}` to accept actions carrying deferred edits.

## `initialized`

Notification method `initialized` accepts `params: {}`.

## `textDocument/didOpen`

Notification method `textDocument/didOpen` accepts `{textDocument: {uri: <file-URI>, languageId: "velnora", version: <integer>, text: <source-string>}}`.

## `textDocument/didChange`

Notification method `textDocument/didChange` accepts `{textDocument: {uri: <file-URI>, version: <integer>}, contentChanges: [{text: <replacement-source-string> }]}`. The source string carries the full document contents.

## `textDocument/publishDiagnostics`

The server sends notification method `textDocument/publishDiagnostics` with `params` containing `uri` and `diagnostics`, an array of diagnostic objects. Each diagnostic carries a source `range`, whose `start.line` locates it. An optional `version` in `params` identifies the document revision described by the notification. An empty diagnostic array is written as `[]`.

## `textDocument/documentSymbol`

Request method `textDocument/documentSymbol` accepts `{textDocument: {uri: <file-URI>}}`. The result is an array of symbol objects with `name`, the symbol label, and `range`, the source span enclosing its declaration and value.

## `textDocument/prepareRename`

Request method `textDocument/prepareRename` accepts `{textDocument: {uri: <file-URI>}, position: <position>}`. The result is a source range, an object with a `range` member containing that span, or `null` to signal that no rename is available.

## `textDocument/rename`

Request method `textDocument/rename` accepts `{textDocument: {uri: <file-URI>}, position: <position>, newName: <string>}`.

The result is a workspace edit. It carries `changes`, an object mapping file URIs to arrays of text edits, or `documentChanges`, an array of `{textDocument: {uri: <file-URI>}, edits: <text-edit-array>}` entries. A text edit carries `range` and `newText`.

## `textDocument/definition`

Request method `textDocument/definition` accepts `{textDocument: {uri: <file-URI>}, position: <position>}`. Its result is an array of locations represented by `{uri: <file-URI>, range: <range>}` or `{targetUri: <file-URI>, targetSelectionRange: <range>}`. The URI names the definition’s file and the range identifies its source span.

A result with no locations is `null` or an empty array `[]`.

A definition request on an explicit import alias in its import declaration identifies a package declaration in the imported package.

## `textDocument/references`

Request method `textDocument/references` accepts `{textDocument: {uri: <file-URI>}, position: <position>, context: {includeDeclaration: <boolean>}}`. The result is an array of `{uri: <file-URI>, range: <range>}` locations identifying references or declarations.

## `textDocument/formatting`

Request method `textDocument/formatting` accepts `{textDocument: {uri: <file-URI>}, options: {tabSize: <integer>, insertSpaces: <boolean>}}`. The result is an array of text edits, each with `range` and `newText`, or `null` when there are no edits.

## `.velnora`

The VELNORA source encoding is `velnora` and its filename extension is `.velnora`. Source can contain `package <identifier>`, `import "<import-path>"` or `import <alias> "<import-path>"`, and a parenthesized import block. A package name can qualify an import as `"<import-path>:<package-name>"`. Filename forms include `<name>_test.velnora` and names beginning with `.` or `_`.

Source values use `null`, `true`, `false`, numeric literals, `"<string-content>"`, `'<byte-content>'`, `{<declarations>}` and `[<expressions>]`. Literal syntax includes escapes, triple-quoted multiline content and hash-delimited raw strings. Expressions use parentheses and the operators `+`, `-`, `*`, `/`, `<`, `<=`, `>`, `>=`, `==`, `!=`, `=~`, `!~`, `&&`, `||` and `!`.

Constraints use `_`, `_|_`, `bool`, `int`, `float`, `number`, `string`, `bytes`. Constraint expressions use `<expression> & <expression>`, `<expression> | <expression>`, unary bounds, and `*<expression>` as a default marker. Fields use `<label>: <expression>`, `<label>?: <expression>` or `<label>!: <expression>`. Labels include identifiers, quoted strings, `#<identifier>`, `_<identifier>` and `_#<identifier>`. Pattern fields use `[<label-constraint>]: <expression>`. Open list syntax is `[<prefix>, ...<constraint>]`, and open structs use `...`.

Selection uses `<value>.<label>` and `<value>[<index-or-label>]`. Dynamic labels use `(<expression>): <expression>`. Local bindings use `let <identifier> = <expression>`. Alias spellings include `<label>~(<identifier>): <expression>`. A comprehension uses clauses `for <identifier> in <expression>` or `for <key>, <value> in <expression>`, `if <expression>` and `let <identifier> = <expression>` followed by `{<declarations-or-expression>}`. The same clauses can appear inside a list. Interpolation embeds `\(<expression>)` inside string or byte literals. Struct declarations can contain `<expression>` or `<expression>...` embeddings.

Numeric literals use decimal digits with an optional fractional part and `e<signed-exponent>` suffix. String literals use `"<content>"`, `"""<newline><content><newline>"""` or `#"<content>"#` delimiters. Escape forms include `\n`, `\u<four-hex-digits>` and `\x<two-hex-digits>`; the latter denotes a byte in a byte literal.

Line comments use `// <text>`. Field attributes use `@<name>(<argument>, <key>=<value>)`, with quoted or unquoted arguments. Nested field shorthand is `<label>: <label>: <expression>`.

Legacy alias source forms are `<identifier>=<label>: <expression>` and `<label>: <identifier>=<expression>`.

## `@if`

The file attribute `@if(<boolean-expression>)` precedes `package <identifier>`. The condition expression uses tag identifiers, parentheses, `&&`, `||` and `!`.

## `@ignore`

The file attribute `@ignore()` precedes the package clause.

## `@tag`

A field attribute is written `@tag(<name>)` with optional comma-separated arguments `type=<type>`, `short=<name>|<name>` and `var=<system-name>`. The type operands are spelled `string`, `int`, `number` and `bool`. A shorthand list supplies injection names. System-variable names are `now`, `os`, `arch`, `cwd`, `username`, `hostname` and `rand`. The `now` string uses RFC3339 timestamp notation.

## `@version`

The source-file language declaration is `@version(<language-version>)` in the file preamble.

## `@extern`

The file-preamble attribute `@extern(embed)` names the file-embedding facility.

## `@embed`

A field embeds a named file through `@embed(file="<path>")`. The explicit encoding argument is written `type=<encoding>`. Pattern selection uses `@embed(glob="<pattern>")` with the optional bare argument `allowEmptyGlob`. File and pattern paths are relative to the referring source file’s directory and use forward slashes.

A pattern result is a VELNORA struct whose field labels are the matched relative file paths, normalized with forward slashes, and whose values are the corresponding decoded documents.

## `.proto`

Protobuf schema inputs have extension `.proto` and use Protobuf source syntax. The package-import metadata is written `option go_package = "<package-import-path>";`.

VELNORA field annotations are declared through `import "velnoraproto/velnora.proto";`. Field options use `(velnora.val) = "<VELNORA-expression>"` and `(velnora.opt).required = <boolean>` within Protobuf option brackets.

## `path.Base`

VELNORA import path: `"path"`. The call `path.Base(<path-string>)` returns a string-valued VELNORA result; evaluation errors are exposed through that value.

## `close`

The predeclared VELNORA function `close(<struct-expression>)` returns a struct-valued VELNORA result; evaluation errors are exposed through that value.

## `velnora.Option`

`velnora.Option` is the option value type used in `[]velnora.Option` and passed to value methods with variadic `...Option` parameters.

## `jsonschema.Version`

`jsonschema.Version` is the dialect-selection type returned by `ParseVersion` and held by schema conversion configurations.

## `.go`

Go source files use the `.go` extension.

A Go struct field carries a VELNORA annotation as `velnora:"<constraint-expression>"`. Field encoding annotations use Go struct-tag notation `json:"<name>[,<option>]"`, `yaml:"<name>[,<option>]"` or `toml:"<name>[,<option>]"`. The omission markers read by conversion are `omitempty` and `omitzero`; an ignored name is written `"-"`.

The codec-selection operands for Go source import are spelled `json`, `jsonv2`, `yaml` and `toml`.

The JSON tag option `string` is written `json:"<name>,string"`. The YAML tag option `inline` is written `yaml:",inline"`.

## `textDocument.hover`

Request method `textDocument/hover` accepts `params` with `textDocument: {uri: <file-URI>}` and `position: <position>`. Its result is `null` or a hover object with `contents: {kind: "markdown", value: <Markdown-string>}`.

For a documented field, the Markdown string carries the declaration's documentation before the label `Unified with:`. The constraint slot after that label is a VELNORA expression in an inline code span, ``Unified with: `<expression>` ``, or a VELNORA fenced block, `Unified with:` followed by a newline and a block delimited by three backticks with opening language tag `velnora`. Documentation may include source links. The expression is VELNORA source, accepted through the VELNORA source entry.

In this Markdown form, the constraint code span or fenced block is the final section. Line breaks can use LF or CRLF. Whitespace can separate the label from that section.

## `textDocument.codeAction`

Request method `textDocument/codeAction` accepts `params` containing `textDocument: {uri: <file-URI>}`, `range: <range>` and `context: {diagnostics: []}`. The result is an array of action objects. An action's `kind` identifies its operation; `refactor.rewrite.convertToStruct` identifies surrounding-struct expansion. The action carries its text changes as an `edit` WorkspaceEdit, or carries opaque `data` that is returned unchanged with the action to `codeAction/resolve`.

A WorkspaceEdit carries either `changes: {<file-URI>: [<text-edit>, ...]}` or `documentChanges: [{textDocument: {uri: <file-URI>, version: <integer-or-null>}, edits: [<text-edit>, ...]}, ...]`. Each text edit has `range` and `newText`.

## `codeAction/resolve`

Request method `codeAction/resolve` accepts a previously returned action object as `params`, including its `kind` and opaque `data`. Its result is the action object with an `edit` WorkspaceEdit carrying the text changes. WorkspaceEdit representations are `changes: {<file-URI>: [<text-edit>, ...]}` or `documentChanges: [{textDocument: {uri: <file-URI>, version: <integer-or-null>}, edits: [<text-edit>, ...]}, ...]`.

## `ast.StructLit`

`ast.StructLit` is a struct-literal expression node from `velnoralang.invalid/go/velnora/ast`. Its public fields are `Elts []Decl`, `Lbrace token.Pos` and `Rbrace token.Pos`. The brace positions identify explicit surrounding braces in source.
