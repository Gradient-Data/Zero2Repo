# Interface Contract

The Rust package is `velnora`, supplied by the package root containing `Cargo.toml`. Consumers link the library with its default Cargo features enabled.

The library uses `Result<T>` for `std::result::Result<T, VelnoraError>`.

## `Schema`

Available as `velnora::schema::Schema`.

`Schema::builder() -> SchemaBuilder`.

`get_field(&self, field_name: &str) -> Result<Field>` returns the named field handle.

`Schema` supports Serde serialization to a JSON value representing the schema.

`Schema` supports `Clone`.

## `SchemaBuilder`

Available as `velnora::schema::SchemaBuilder`.

`add_u64_field(&mut self, field_name: &str, options: impl Into<NumericOptions>) -> Field`.

`add_i64_field(&mut self, field_name: &str, options: impl Into<NumericOptions>) -> Field`.

`add_f64_field(&mut self, field_name: &str, options: impl Into<NumericOptions>) -> Field`.

`add_bool_field(&mut self, field_name: &str, options: impl Into<NumericOptions>) -> Field`.

`add_date_field(&mut self, field_name: &str, options: impl Into<DateOptions>) -> Field`.

`add_ip_addr_field(&mut self, field_name: &str, options: impl Into<IpAddrOptions>) -> Field`.

`add_text_field(&mut self, field_name: &str, options: impl Into<TextOptions>) -> Field`.

`add_facet_field(&mut self, field_name: &str, options: impl Into<FacetOptions>) -> Field`.

`add_bytes_field(&mut self, field_name: &str, options: impl Into<BytesOptions>) -> Field`.

`add_json_field(&mut self, field_name: &str, options: impl Into<JsonObjectOptions>) -> Field`.

`build(self) -> Schema`.

## `Field`

Available as `velnora::schema::Field`.

`Field` is a `Copy` handle supplied to document, term and query APIs.

## `STORED`

Available as `velnora::schema::STORED`.

`STORED` is a schema option flag accepted by the field constructors. Flags and compatible field options compose with the `|` operator.

## `INDEXED`

Available as `velnora::schema::INDEXED`.

`INDEXED` is a schema option flag accepted by the field constructors. Flags and compatible field options compose with the `|` operator.

## `FAST`

Available as `velnora::schema::FAST`.

`FAST` is a schema option flag accepted by the field constructors. Flags and compatible field options compose with the `|` operator.

## `TEXT`

Available as `velnora::schema::TEXT`.

`TEXT` names the analyzed-text preset and is a `TextOptions` constant, usable as field options, with compatible `|` options and `From` conversions to `TextOptions` and `JsonObjectOptions`.

## `STRING`

Available as `velnora::schema::STRING`.

`STRING` names the whole-value-text preset and is a `TextOptions` constant, usable as field options, with compatible `|` options and `From` conversions to `TextOptions` and `JsonObjectOptions`.

## `TextOptions`

Available as `velnora::schema::TextOptions`; supports `Default`, `From` for text option constants, and composition with compatible schema flags using `|`.

`set_indexing_options(self, indexing: TextFieldIndexing) -> TextOptions`.

`set_stored(self) -> TextOptions`.

`set_fast(self, tokenizer_name: impl ToString) -> TextOptions`.

## `TextFieldIndexing`

Available as `velnora::schema::TextFieldIndexing`; supports `Default`.

`set_tokenizer(self, tokenizer_name: &str) -> TextFieldIndexing`.

`set_index_option(self, index_option: IndexRecordOption) -> TextFieldIndexing`.

## `IndexRecordOption`

Available as `velnora::schema::IndexRecordOption`.

The enum exposes `Basic`, `WithFreqs`, and `WithFreqsAndPositions`, and supports equality comparison.

## `NumericOptions`

Available as `velnora::schema::NumericOptions`; supports `Default`.

`set_fast(self) -> NumericOptions`.

`set_indexed(self) -> NumericOptions`.

## `DateOptions`

Available as `velnora::schema::DateOptions`; supports `Default`.

`set_fast(self) -> DateOptions`.

`set_indexed(self) -> DateOptions`.

`set_precision(self, precision: DateTimePrecision) -> DateOptions`.

## `IpAddrOptions`

Available as `velnora::schema::IpAddrOptions`; supports `Default`.

`set_fast(self) -> IpAddrOptions`.

`set_indexed(self) -> IpAddrOptions`.

## `BytesOptions`

Available as `velnora::schema::BytesOptions`; supports `Default`.

`set_fast(self) -> BytesOptions`.

`set_indexed(self) -> BytesOptions`.

## `DateTimePrecision`

Available as `velnora::schema::DateTimePrecision`.

The enum exposes `Seconds`, `Milliseconds`, `Microseconds`, and `Nanoseconds`.

## `JsonObjectOptions`

Available as `velnora::schema::JsonObjectOptions`, with `From` conversion from text options.

`set_expand_dots_enabled(self) -> JsonObjectOptions`.

`set_fast(self, tokenizer_name: impl ToString) -> JsonObjectOptions`.

## `FacetOptions`

Available as `velnora::schema::FacetOptions`.

`FacetOptions::default() -> FacetOptions`.

## `VelnoraDocument`

Available as `velnora::VelnoraDocument` and `velnora::schema::VelnoraDocument`.

`VelnoraDocument::new() -> VelnoraDocument`.

`add_text(&mut self, field: Field, value: impl AsRef<str>) -> ()`.

`add_u64(&mut self, field: Field, value: u64) -> ()`.

`add_i64(&mut self, field: Field, value: i64) -> ()`.

`add_f64(&mut self, field: Field, value: f64) -> ()`.

`add_bool(&mut self, field: Field, value: bool) -> ()`.

`add_date(&mut self, field: Field, value: DateTime) -> ()`.

`add_ip_addr(&mut self, field: Field, value: std::net::Ipv6Addr) -> ()`.

`add_bytes(&mut self, field: Field, value: &[u8]) -> ()`.

`add_facet(&mut self, field: Field, value: impl Into<Facet>) -> ()`.

`add_object(&mut self, field: Field, value: std::collections::BTreeMap<String, OwnedValue>) -> ()`.

`add_pre_tokenized_text(&mut self, field: Field, value: PreTokenizedString) -> ()`.

`parse_json(schema: &Schema, doc_json: &str) -> Result<VelnoraDocument, DocParsingError>`. The JSON carrier is an object keyed by schema field names; a field is represented by a single value or an array. Text is a JSON string or a serialized `PreTokenizedString`; numbers and booleans use JSON scalars, JSON objects use objects, dates and IP addresses use strings, and bytes use standard base64 strings.

`get_first(&self, field: Field) -> Option<impl Value>` and `get_all(&self, field: Field) -> impl Iterator<Item = impl Value>` expose field values.

## `Value`

Available as `velnora::schema::Value`; import this trait to use document-value accessors.

`as_u64(&self) -> Option<u64>` provides the typed value.

`as_str(&self) -> Option<&'a str>` provides the typed value.

`as_datetime(&self) -> Option<DateTime>` provides the typed value.

`as_ip_addr(&self) -> Option<std::net::Ipv6Addr>` provides the typed value.

`as_bytes(&self) -> Option<&'a [u8]>` provides the typed value.

`as_value(&self) -> ReferenceValue` provides a borrowed value convertible with `.into()` to `OwnedValue`.

## `OwnedValue`

Available as `velnora::schema::OwnedValue`; supports `Clone`, equality, and conversion from document reference values.

The used variants are `Str(String)`, `PreTokStr(PreTokenizedString)`, `I64(i64)`, `U64(u64)`, `F64(f64)`, `Bool(bool)`, `Date(DateTime)`, `IpAddr(std::net::Ipv6Addr)`, `Bytes(Vec<u8>)`, `Facet(Facet)`, and `Object(Vec<(String, OwnedValue)>)`.

Serde serialization of numeric `OwnedValue` values produces JSON numbers.

## `DocParsingError`

Available as `velnora::schema::DocParsingError`.

Document parsing errors expose `InvalidJson(_)` for a document-format error and `ValueError(field_name, _)` for a field-value error; `field_name` is a `String` identifying the field.

## `DateTime`

Available as `velnora::DateTime`.

`DateTime::from_timestamp_secs(value: i64) -> DateTime` takes a signed Unix-epoch timestamp in seconds.

`DateTime::from_timestamp_nanos(value: i64) -> DateTime` takes a signed Unix-epoch timestamp in nanoseconds.

`into_timestamp_secs(self) -> i64` returns a signed Unix-epoch timestamp in seconds.

`into_timestamp_millis(self) -> i64` returns a signed Unix-epoch timestamp in milliseconds.

`into_timestamp_micros(self) -> i64` returns a signed Unix-epoch timestamp in microseconds.

`into_timestamp_nanos(self) -> i64` returns a signed Unix-epoch timestamp in nanoseconds.

## `Index`

Available as `velnora::Index`.

`Index::create_in_ram(schema: Schema) -> Index`.

`Index::create_in_dir(path: impl AsRef<std::path::Path>, schema: Schema) -> Result<Index>` creates directory-backed index state at the caller-supplied path.

`Index::open_in_dir(path: impl AsRef<std::path::Path>) -> Result<Index>` opens directory-backed index state at the caller-supplied path.

`schema(&self) -> Schema`.

`writer<D>(&self, memory_budget_in_bytes: usize) -> Result<IndexWriter<D>>`; the document type used is `VelnoraDocument`, and can be inferred from `IndexWriter`.

`writer_with_num_threads<D>(&self, num_threads: usize, overall_memory_budget_in_bytes: usize) -> Result<IndexWriter<D>>` accepts the same document type.

`reader(&self) -> Result<IndexReader>`.

`reader_builder(&self) -> IndexReaderBuilder`.

`tokenizers(&self) -> &TokenizerManager`.

`fast_field_tokenizer(&self) -> &TokenizerManager`.

## `IndexWriter`

Available as `velnora::IndexWriter<D = VelnoraDocument>`.

`add_document(&self, document: D) -> Result<u64>`.

`commit(&mut self) -> Result<u64>`.

`delete_term(&self, term: Term) -> u64`.

`rollback(&mut self) -> Result<u64>`.

## `IndexReaderBuilder`

Available as `velnora::IndexReaderBuilder`.

`reload_policy(self, reload_policy: ReloadPolicy) -> IndexReaderBuilder` and `try_into(self) -> Result<IndexReader>`.

## `ReloadPolicy`

Available as `velnora::ReloadPolicy`.

The used enum variant is `ReloadPolicy::Manual`.

## `IndexReader`

Available as `velnora::IndexReader`.

`reload(&self) -> Result<()>`.

`searcher(&self) -> Searcher`.

## `Searcher`

Available as `velnora::Searcher`.

`search<C: Collector>(&self, query: &dyn Query, collector: &C) -> Result<C::Fruit>` returns the collector's result type.

`doc::<VelnoraDocument>(&self, address: DocAddress) -> Result<VelnoraDocument>`.

`schema(&self) -> &Schema`.

`segment_readers(&self) -> &[SegmentReader]`.

## `SegmentReader`

Available as `velnora::SegmentReader`.

`max_doc(&self) -> u32` supplies the exclusive upper endpoint of segment document identifiers.

`fast_fields(&self) -> &FastFieldReaders`.

`inverted_index(&self, field: Field) -> Result<Arc<InvertedIndexReader>>`.

## `InvertedIndexReader`

Available as `velnora::InvertedIndexReader`.

`read_postings(&self, term: &Term, option: IndexRecordOption) -> std::io::Result<Option<SegmentPostings>>`.

A nonempty postings list is returned already positioned at its first document: `doc()` and the requested occurrence information are usable without advancing.

## `DocSet`

Available as `velnora::DocSet`; import the trait for the postings document accessor.

`doc(&self) -> u32` returns the current document identifier or `TERMINATED`.

## `TERMINATED`

Available as `velnora::TERMINATED`.

`TERMINATED` is a `u32` sentinel for the absence of a current document in a document cursor.

## `Postings`

Available as `velnora::postings::Postings`; import the trait for these postings accessors.

`term_freq(&self) -> u32` returns the current document's occurrence count.

`positions(&mut self, output: &mut Vec<u32>) -> ()` writes the current document's token positions into `output`.

## `FastFieldReaders`

Available through `SegmentReader::fast_fields()`.

`u64(&self, field: &str) -> Result<Column<u64>>`.

`i64(&self, field: &str) -> Result<Column<i64>>`.

`f64(&self, field: &str) -> Result<Column<f64>>`.

`bool(&self, field: &str) -> Result<Column<bool>>`.

`date(&self, field: &str) -> Result<Column<DateTime>>`.

`ip_addr(&self, field: &str) -> Result<Column<std::net::Ipv6Addr>>`.

`str(&self, field: &str) -> Result<Option<StrColumn>>`.

`bytes(&self, field: &str) -> Result<Option<BytesColumn>>`.

## `Column`

The typed fast-field column returned by `FastFieldReaders`.

`values_for_doc(&self, doc_id: u32) -> impl Iterator<Item = T>` provides the selected document's typed values.

## `StrColumn`

The string fast-field column returned by `FastFieldReaders::str`.

`term_ords(&self, doc_id: u32) -> impl Iterator<Item = u64>` supplies value handles for the document.

`ord_to_str(&self, ord: u64, output: &mut String) -> std::io::Result<bool>` writes the string associated with the handle; the boolean indicates whether it was found.

## `BytesColumn`

The bytes fast-field column returned by `FastFieldReaders::bytes`.

`term_ords(&self, doc_id: u32) -> impl Iterator<Item = u64>` supplies value handles for the document.

`ord_to_bytes(&self, ord: u64, output: &mut Vec<u8>) -> std::io::Result<bool>` writes the bytes associated with the handle; the boolean indicates whether it was found.

## `Term`

Available as `velnora::Term`. `Term` supports `Clone`.

`Term::from_field_text(field: Field, value: &str) -> Term`.

`Term::from_field_i64(field: Field, value: i64) -> Term`.

`Term::from_field_u64(field: Field, value: u64) -> Term`.

`Term::from_field_f64(field: Field, value: f64) -> Term`.

`Term::from_field_bool(field: Field, value: bool) -> Term`.

`Term::from_field_date(field: Field, value: DateTime) -> Term`.

`Term::from_field_ip_addr(field: Field, value: std::net::Ipv6Addr) -> Term`.

`Term::from_field_bytes(field: Field, value: &[u8]) -> Term`.

`Term::from_facet(field: Field, value: &Facet) -> Term`.

`Term::from_field_json_path(field: Field, json_path: &str, expand_dots_enabled: bool) -> Term` accepts dot-separated paths, with `\.` representing a dot within a path component.

`append_type_and_str(&mut self, value: &str) -> ()` supplies a JSON-path text value.

`append_type_and_fast_value<T>(&mut self, value: T) -> ()` accepts `i64`, `u64`, `f64`, `bool`, or `DateTime` JSON-path values.

## `convert_to_fast_value_and_append_to_json_term`

Available as `velnora::json_utils::convert_to_fast_value_and_append_to_json_term`.

`convert_to_fast_value_and_append_to_json_term(term: &Term, text: &str, truncate_date_for_search: bool) -> Option<Term>` supplies a typed JSON-path term from literal text.

## `Query`

Available as `velnora::query::Query`.

Public query values implement `Query` and can be passed as `&dyn Query` or held as `Box<dyn Query>`.

## `TermQuery`

Available as `velnora::query::TermQuery`.

`TermQuery::new(term: Term, segment_postings_options: IndexRecordOption) -> TermQuery`.

## `AllQuery`

Available as `velnora::query::AllQuery`.

`AllQuery` is a unit struct used as a query.

## `EmptyQuery`

Available as `velnora::query::EmptyQuery`.

`EmptyQuery` is a unit struct used as a query.

## `BoostQuery`

Available as `velnora::query::BoostQuery`.

`BoostQuery::new(query: Box<dyn Query>, boost: f32) -> BoostQuery`.

## `FuzzyTermQuery`

Available as `velnora::query::FuzzyTermQuery`.

`FuzzyTermQuery::new(term: Term, distance: u8, transposition_cost_one: bool) -> FuzzyTermQuery`.

Argument rejection is returned as `Err(VelnoraError::InvalidArgument(_))`.

## `RegexQuery`

Available as `velnora::query::RegexQuery`.

`RegexQuery::from_pattern(regex_pattern: &str, field: Field) -> Result<RegexQuery>`.

Expression rejection is returned as `Err(VelnoraError::InvalidArgument(_))`.

## `RangeQuery`

Available as `velnora::query::RangeQuery`.

`RangeQuery::new(lower_bound: std::ops::Bound<Term>, upper_bound: std::ops::Bound<Term>) -> RangeQuery`. Bounds use `Included(term)`, `Excluded(term)`, or `Unbounded`.

An unsupported range request is returned as `Err(VelnoraError::InvalidArgument(_))`.

## `TermSetQuery`

Available as `velnora::query::TermSetQuery`.

`TermSetQuery::new(terms: impl IntoIterator<Item = Term>) -> TermSetQuery`.

## `ExistsQuery`

Available as `velnora::query::ExistsQuery`.

`ExistsQuery::new(field: String, json_subpaths: bool) -> ExistsQuery`; `field` is a field name or a dotted JSON path, and `json_subpaths` selects inclusion of descendant paths.

A field resolution failure is returned as `VelnoraError::FieldNotFound(_)`, and a fast-access schema failure as `VelnoraError::SchemaError(_)`.

## `BooleanQuery`

Available as `velnora::query::BooleanQuery`.

`BooleanQuery::new(subqueries: Vec<(Occur, Box<dyn Query>)>) -> BooleanQuery`.

`BooleanQuery::with_minimum_required_clauses(subqueries: Vec<(Occur, Box<dyn Query>)>, minimum_number_should_match: usize) -> BooleanQuery`.

## `Occur`

Available as `velnora::query::Occur`.

The enum exposes `Must` (required), `Should` (optional), and `MustNot` (prohibited), and supports `Copy`.

## `PhraseQuery`

Available as `velnora::query::PhraseQuery`.

`PhraseQuery::new(terms: Vec<Term>) -> PhraseQuery`.

`PhraseQuery::new_with_offset(terms: Vec<(usize, Term)>) -> PhraseQuery`; each pair supplies a requested token position and a term.

`set_slop(&mut self, value: u32) -> ()` supplies the positional allowance.

A phrase-search schema failure is returned as `Err(VelnoraError::SchemaError(_))`.

## `TopDocs`

Available as `velnora::collector::TopDocs`.

`TopDocs::with_limit(limit: usize) -> TopDocs` and `and_offset(self, offset: usize) -> TopDocs` configure result pagination. A rejected limit is signalled by a Rust panic.

`order_by_score(self) -> impl Collector<Fruit = Vec<(f32, DocAddress)>>`; each tuple contains a relevance score and document address.

`order_by_fast_field::<T>(self, fast_field: impl ToString, order: Order) -> impl Collector<Fruit = Vec<(Option<T>, DocAddress)>>`, for `T` equal to `u64`, `i64`, or `f64`. The first tuple member is the selected sort value, with `None` for an absent value.

Field resolution failure is returned as `VelnoraError::FieldNotFound(_)`; a sort-field schema failure is returned as `VelnoraError::SchemaError(_)`.

## `Order`

Available as `velnora::Order`.

The enum exposes `Asc` for ascending order and `Desc` for descending order.

## `Count`

Available as `velnora::collector::Count`.

`Count` is a unit collector whose result is `usize`, the matching document count.

## `DocAddress`

Available as `velnora::DocAddress`.

`DocAddress` is the document handle carried in search-result tuples and accepted by `Searcher::doc`.

## `Token`

Available as `velnora::tokenizer::Token`; supports `Clone`, equality, and Serde serialization.

Public fields are `text: String`, `position: usize`, `offset_from: usize`, `offset_to: usize`, and `position_length: usize`. Offsets are UTF-8 byte indices into the source; `offset_from` is inclusive and `offset_to` exclusive. `position` is the token position and `position_length` its span in token positions. Serialized token objects use these same field names.

## `PreTokenizedString`

Available as `velnora::tokenizer::PreTokenizedString`.

Public fields are `text: String` and `tokens: Vec<Token>`; the type supports Serde serialization as an object with `text` and `tokens`, and equality.

## `PreTokenizedStream`

Available as `velnora::tokenizer::PreTokenizedStream`.

`PreTokenizedString` converts with `.into()` to `PreTokenizedStream`, which implements `TokenStream`.

## `Tokenizer`

Available as `velnora::tokenizer::Tokenizer`.

A caller-defined tokenizer implements `Tokenizer: 'static + Clone + Send + Sync`, declares `type TokenStream<'a>: TokenStream`, and implements `fn token_stream<'a>(&'a mut self, text: &'a str) -> Self::TokenStream<'a>`.

## `TokenStream`

Available as `velnora::tokenizer::TokenStream`.

`advance(&mut self) -> bool` indicates whether a token is available, and `token(&self) -> &Token` returns that token.

## `TextAnalyzer`

Available as `velnora::tokenizer::TextAnalyzer`; supports `Clone` and `From<T>` for a tokenizer `T`.

`TextAnalyzer::builder<T: Tokenizer>(tokenizer: T) -> TextAnalyzerBuilder<T>`.

`token_stream<'a>(&'a mut self, text: &'a str) -> BoxTokenStream<'a>` returns a `TokenStream`.

## `TextAnalyzerBuilder`

Returned by `TextAnalyzer::builder`.

`filter(self, token_filter: impl TokenFilter) -> TextAnalyzerBuilder<...>` returns a builder for the supplied filter.

`dynamic(self) -> TextAnalyzerBuilder` supplies a builder usable across filter selections.

`build(self) -> TextAnalyzer`.

## `TokenizerManager`

Available as `velnora::tokenizer::TokenizerManager`; supports `Default` and `Clone`.

`get(&self, tokenizer_name: &str) -> Option<TextAnalyzer>`. Built-in analyzer names are `default`, `raw`, `whitespace`, and `en_stem`.

`register(&self, tokenizer_name: &str, tokenizer: impl Into<TextAnalyzer>) -> ()`.

## `SimpleTokenizer`

Available as `velnora::tokenizer::SimpleTokenizer`.

`SimpleTokenizer::default() -> SimpleTokenizer`; this type implements `Tokenizer`.

## `WhitespaceTokenizer`

Available as `velnora::tokenizer::WhitespaceTokenizer`.

`WhitespaceTokenizer::default() -> WhitespaceTokenizer`; this type implements `Tokenizer`.

## `RawTokenizer`

Available as `velnora::tokenizer::RawTokenizer`.

`RawTokenizer::default() -> RawTokenizer`; this type implements `Tokenizer`.

## `NgramTokenizer`

Available as `velnora::tokenizer::NgramTokenizer`.

`NgramTokenizer::new(min_gram: usize, max_gram: usize, prefix_only: bool) -> Result<NgramTokenizer>`; this type implements `Tokenizer`. Rejected configuration is returned as `VelnoraError::InvalidArgument(_)`.

## `LowerCaser`

Available as `velnora::tokenizer::LowerCaser`.

`LowerCaser` is a unit value accepted by the analyzer builder's `filter` method.

## `StopWordFilter`

Available as `velnora::tokenizer::StopWordFilter`.

`StopWordFilter::remove(words: impl IntoIterator<Item = String>) -> StopWordFilter` returns a value accepted by `filter`.

## `RemoveLongFilter`

Available as `velnora::tokenizer::RemoveLongFilter`.

`RemoveLongFilter::limit(length_limit: usize) -> RemoveLongFilter` supplies a token byte-length limit and returns a value accepted by `filter`.

## `Stemmer`

Available as `velnora::tokenizer::Stemmer`.

`Stemmer::new(language: Language) -> Stemmer` returns a value accepted by `filter`.

## `Language`

Available as `velnora::tokenizer::Language`.

The enum exposes `Arabic`, `Danish`, `Dutch`, `English`, `Finnish`, `French`, `German`, `Greek`, `Hungarian`, `Italian`, `Norwegian`, `Portuguese`, `Romanian`, `Russian`, `Spanish`, `Swedish`, `Tamil`, `Turkish`.

## `Facet`

Available as `velnora::schema::Facet`; supports `Clone`, equality and `From<&str>`.

`Facet::root() -> Facet`; `is_root(&self) -> bool` reports whether a facet is the root.

`Facet::from_text(path: &impl AsRef<str>) -> Result<Facet, FacetParseError>`; textual paths use `/` as the absolute-path marker and component separator and `\` to escape a separator within a component, written `\/` for a literal slash.

`Facet::from_path(path: impl IntoIterator<Item = impl AsRef<str>>) -> Facet`; each item is a path component.

`to_path(&self) -> Vec<&str>` returns the component sequence.

## `FacetParseError`

Available as `velnora::schema::FacetParseError`.

The facet parsing failure carrier is `FacetParseError::FacetParseError(_)`.

## `FacetCollector`

Available as `velnora::collector::FacetCollector`.

`FacetCollector::for_field(field_name: impl ToString) -> FacetCollector`.

`add_facet(&mut self, facet: impl Into<Facet>) -> ()`; this collector returns `FacetCounts`.

## `FacetCounts`

The result of searching with `FacetCollector`.

`get(&self, facet: impl Into<Facet>) -> impl Iterator<Item = (&Facet, u64)>`; each pair contains a child facet and its document count.

## `QueryParser`

Available as `velnora::query::QueryParser`.

`QueryParser::for_index(index: &Index, default_fields: Vec<Field>) -> QueryParser`.

`set_conjunction_by_default(&mut self) -> ()`.

`parse_query(&self, query: &str) -> Result<Box<dyn Query>, QueryParserError>`.

Query text uses `field:literal` and `field:(expression)` for field selection; double quotes enclose a phrase or a literal requiring quoting. Boolean syntax uses `AND`, `OR`, parentheses, and clause prefixes `+` and `-`. Range syntax is `field:[lower TO upper]` or `field:{lower TO upper}`; set syntax is `field: IN [literal ...]`. `field:*` denotes field existence and `*` denotes all documents. A phrase can carry `~allowance`; a term or expression can carry `^boost`. JSON field paths use dots. Typed date, address, bytes and facet literals use strings in the forms accepted by their corresponding field inputs.

## `QueryParserError`

Available as `velnora::query::QueryParserError`.

`SyntaxError(_)` denotes a syntax failure; `UnsupportedQuery(_)` an unsupported query; `FieldDoesNotExist(_)` a field resolution failure; `FieldNotIndexed(_)` an unindexed-field query; `NoDefaultFieldDeclared` a missing default-field selection; `AllButQueryForbidden` an excluded-only query; and `FieldDoesNotHavePositionsIndexed(_)` an unavailable-position query.

Typed-literal errors expose `ExpectedInt(_)`, `ExpectedFloat(_)`, `ExpectedBool(_)`, `ExpectedBase64(_)`, `IpFormatError(_)`, `FacetFormatError(_)`, and `DateFormatError(_)`.

`UnknownTokenizer { .. }` denotes an unavailable analyzer.

The enum also exposes the unit variant `RangeMustNotHavePhrase`, a range-bound phrase error.

## `Aggregations`

Available as `velnora::aggregation::agg_req::Aggregations`; supports Serde deserialization from a JSON object keyed by caller-chosen aggregation names.

Each named definition is an object containing its operation and optional `aggs`, an object of nested named definitions. Operation names are `value_count`, `sum`, `min`, `max`, `avg`, `stats`, `range`, `histogram`, `date_histogram`, `terms`, and `filter`.

Metric operation values are objects with `field: string` and optional `missing: number`. `field` names a schema field or dotted JSON path.

`range` takes an object with `field: string` and `ranges: array`; each range entry has optional numeric `from` and `to` bounds.

`histogram` takes an object with `field: string`, `interval: number`, and optional `offset: number`, `min_doc_count: integer`, and `extended_bounds: {"min": number, "max": number}`.

`date_histogram` takes an object with `field: string`, `fixed_interval: string`, and optional `offset: string`, `min_doc_count: integer`, and `extended_bounds: {"min": number, "max": number}`. Interval and offset strings consist of a quantity followed by a unit token: `ms`, `s`, `m`, `h`, or `d`. `calendar_interval: string` is also a recognized request field.

`terms` takes an object with `field: string` and optional `size: integer`, `min_doc_count: integer`, `missing: number or string`, `order: object`, `segment_size: integer`, and `show_term_doc_count_error: boolean`. `order` maps `_key`, `_count`, or the name of a nested metric to `asc` or `desc`.

`filter` takes a query-language string.

## `AggregationLimitsGuard`

Available as `velnora::aggregation::AggregationLimitsGuard`.

`AggregationLimitsGuard::new(memory_limit: Option<u64>, bucket_limit: Option<u32>) -> AggregationLimitsGuard`; the memory parameter accepts `None`, and the bucket parameter accepts `None` or a supplied maximum returned bucket count.

## `AggContextParams`

Available as `velnora::aggregation::AggContextParams`.

`AggContextParams::new(limits: AggregationLimitsGuard, tokenizers: TokenizerManager) -> AggContextParams`.

## `AggregationCollector`

Available as `velnora::aggregation::AggregationCollector`.

`AggregationCollector::from_aggs(agg: Aggregations, context: AggContextParams) -> AggregationCollector`; its search result is `AggregationResults`.

## `AggregationResults`

The result returned by `AggregationCollector` supports Serde serialization to a JSON object keyed by the caller's aggregation names.

Each single-metric result is `{"value": number or null}`. A `stats` result is `{"count": integer, "sum": number, "min": number or null, "max": number or null, "avg": number or null}`; fields carry the value count, sum, minimum, maximum, and mean.

A range, histogram, date histogram or terms result has `buckets: array`. Histogram and date histogram bucket objects contain `key: number` (the lower endpoint) and `doc_count: integer`. Range bucket objects contain `doc_count` and numeric `from` and `to` when the respective bound is present; an unbounded endpoint is omitted.

Terms bucket objects contain `key: number or string` and `doc_count: integer`. Numeric keys use JSON numbers, text keys use strings, boolean keys use numeric `0` and `1`, and IP keys use address strings. With both `order` and `show_term_doc_count_error` omitted, or with `show_term_doc_count_error: true`, the terms result contains `doc_count_error_upper_bound: integer`, the document-count error bound.

A filter result object contains `doc_count: integer`. Nested results appear directly inside the corresponding bucket object under their caller-chosen aggregation names.

## `AggregationError`

Available as `velnora::aggregation::AggregationError`.

The used variants are `InvalidRequest(_)`, `DateHistogramParseError(_)`, and `BucketLimitExceeded { .. }`, denoting an invalid definition, a date-histogram definition error, and an exceeded bucket maximum respectively. They are carried by `VelnoraError::AggregationError(...)`.

## `SnippetGenerator`

Available as `velnora::snippet::SnippetGenerator`.

`SnippetGenerator::create(searcher: &Searcher, query: &dyn Query, field: Field) -> Result<SnippetGenerator>`.

`set_max_num_chars(&mut self, max_num_chars: usize) -> ()` supplies a fragment-length selection.

`snippet(&self, text: &str) -> Snippet` and `snippet_from_doc(&self, doc: &VelnoraDocument) -> Snippet`.

## `Snippet`

Returned by `SnippetGenerator`.

`fragment(&self) -> &str` returns the selected source fragment; `fragment_range(&self) -> std::ops::Range<usize>` gives its inclusive start and exclusive end as UTF-8 byte offsets in the source text.

`highlighted(&self) -> &[std::ops::Range<usize>]` gives highlighted spans as inclusive-start, exclusive-end UTF-8 byte ranges relative to the fragment.

`is_empty(&self) -> bool` reports whether the snippet is empty.

`to_html(&self) -> String` returns HTML with highlighted spans enclosed in `<b>` and `</b>` tags without attributes.

The ranges returned by `fragment_range` and `highlighted` expose `start: usize` and `end: usize` fields.

## `VelnoraError`

Available as `velnora::VelnoraError`.

`SchemaError(_)` denotes a schema/configuration failure; `FieldNotFound(_)` a field resolution failure; `InvalidArgument(_)` an argument failure; `AggregationError(...)` carries an aggregation failure.

Writer ownership failure is `LockFailure(LockError::LockBusy, _)`. Missing index opening is `OpenReadError(OpenReadError::FileDoesNotExist(_))`.

For an aggregation definition rejected during deserialization, the failure is a Serde deserialization error. A definition rejected during search can return `InvalidArgument(_)`, `AggregationError(InvalidRequest(_))`, or `AggregationError(DateHistogramParseError(_))`. A non-fast aggregation field can instead return `SchemaError(_)`.

## `LockError`

Available as `velnora::directory::error::LockError`. The unit variant `LockBusy` denotes an index already held for writing.

## `OpenReadError`

Available as `velnora::directory::error::OpenReadError`. The variant `FileDoesNotExist(_)` denotes a missing index file.
