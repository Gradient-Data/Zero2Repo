# Interface Contract

The executable is `build/virela`, addressed relative to the product root; its command syntax is `build/virela [options] [<command> [arguments]]`. Omitting the command opens a command session of newline-separated commands on stdin; `--script <path>` supplies the same command records from a file. Each command writes its ordinary result form. Session command refusals use `Error:` on stderr. Commands receive journal input from selected files or `stdin`. Report results go to `stdout`; diagnostics go to `stderr`. Input and output text use UTF-8.

Successful operations exit `0`. A single rejected batch operation or input exits `1`; integrity verification failures use a positive exit status. Error diagnostics have the marker `Error:` followed by explanatory text. Warnings have the marker `Warning:` followed by explanatory text and accompany successful report output. A clean successful report has empty `stderr`. Initialization failures use `Exception during initialization:` on `stderr` and exit `1`.

File-read diagnostics carry the source pathname when identifying a missing file. Journal parse context uses `While parsing file "<path>", line <integer>:`. Expression diagnostics carry the failed expression or unresolved calculation name. Posting context has the header `While handling posting from <source>:`; typed-expression parsing context is marked `While parsing value expression:`. Decryption failures use `Error: Decryption error:` followed by explanatory text.

Python 3 callers import `virela` with the product's `build` directory on `sys.path`.

The process environment includes `HOME` for user configuration paths, `TZ` for local calendar time, `VIRELA_FILE` for journal selection, `VIRELA_DATE_FORMAT` for date rendering, and `GNUPGHOME` for decryption credentials.

## Shared options

| Option | Argument | Caller supplies |
| --- | --- | --- |
| `--args-only` | — | configuration isolation |
| `--now` | `<date or timestamp>` | reporting time |
| `--init-file` | `<path>` | initialization file |
| `--script` | `<path>` | command script |
| `--date-format` | `<format>` | rendered date format |
| `--input-date-format` | `<format>` | input date format |
| `--decimal-comma` | — | decimal convention |
| `--decimal-places` | `<integer>` | reporting precision |
| `--no-rounding` | — | amount rendering |
| `--base` | — | equivalent-unit reporting |
| `--exchange` | `<commodity selection>` | target valuation |
| `-X` | `<commodity selection>` | target valuation |
| `--begin` | `<date or timestamp>` | selection beginning |
| `-b` | `<date>` | selection beginning |
| `--end` | `<date or timestamp>` | selection ending |
| `-e` | `<date>` | selection ending |
| `--period` | `<period expression>` | reporting period |
| `--align-intervals` | — | interval origin |
| `--start-of-week` | `<weekday>` | calendar week origin |
| `--monthly` | — | monthly report interval |
| `--limit` | `<expression>` | calculation predicate |
| `--display` | `<expression>` | display predicate |
| `--current` | — | current selection |
| `--cleared` | — | cleared selection |
| `--pending` | — | pending selection |
| `--uncleared` | — | uncleared selection |
| `--real` | — | real selection |
| `--actual` | — | actual selection |
| `--related` | — | counterpart selection |
| `--related-all` | — | transaction selection |
| `--amount` | `<expression>` | display amount calculation |
| `--total` | `<expression>` | display total calculation |
| `--invert` | — | amount inversion |
| `--dc` | — | debit/credit presentation |
| `--round` | — | posting rounding |
| `--flat` | — | flat account presentation |
| `--depth` | `<integer>` | account depth |
| `--collapse` | — | collapsed presentation |
| `--collapse-if` | `<expression>` | account collapse predicate |
| `--no-total` | — | grand-total suppression |
| `--empty` | — | zero-activity presentation |
| `--sort` | `<expression>` | report sorting |
| `--sort-xacts` | `<expression>` | sorting within transactions |
| `--sort-all` | `<expression>` | posting sorting |
| `--aux-date` | — | auxiliary reporting dates |
| `--no-aliases` | — | alias control |
| `--recursive-aliases` | — | alias expansion |
| `--strict` | — | declaration warnings |
| `--pedantic` | — | declaration refusals |
| `--strict-commodity` | — | commodity declaration warnings |
| `--pedantic-commodity` | — | commodity declaration refusals |
| `--check-payees` | — | payee declaration checking |
| `--permissive` | — | balance assertion control |
| `--check-in-file-order` | — | reconciliation ordering |
| `--day-break` | — | time activity dates |
| `--time-round` | `<minutes>` | time billing increment |
| `--price-db` | `<path>` | price history file |
| `--market` | — | market valuation |
| `-V` | — | market valuation |
| `--basis` | — | cost basis |
| `-B` | — | cost basis |
| `-H` | — | historical valuation |
| `--no-revalued` | — | revaluation display |
| `--revalued-only` | — | revaluation selection |
| `--value-expr` | `<expression>` | general valuation expression |
| `--commodity-value-expr` | `<expression>` | commodity valuation expression |
| `--account-value-expr` | `<expression>` | account valuation expression |
| `--latest` | — | price history selection |
| `--both-directions` | — | price record directions |
| `--download` | — | quote refresh |
| `--price-exp` | `<duration>` | quote freshness |
| `--lot-prices` | — | lot price annotations |
| `--lot-dates` | — | lot date annotations |
| `--lot-notes` | — | lot note annotations |
| `--lots` | — | lot annotations |
| `--lot-matching` | `<policy>` | disposal policy |
| `--lots-fifo` | — | lot presentation order |
| `--lots-lifo` | — | lot presentation order |
| `--average-lot-prices` | — | combined lot presentation |
| `--gain` | — | gain reporting |
| `--gain-since` | `<date>` | gain baseline |
| `--plopen` | — | open-position gain reporting |
| `--by-payee` | — | payee grouping |
| `--dow` | — | weekday grouping |
| `--subtotal` | — | subtotal presentation |
| `--group-by` | `<expression>` | group key |
| `--group-by-cumulative` | — | group accumulation |
| `--average` | — | average reporting |
| `--deviation` | — | deviation reporting |
| `--percent` | — | parent proportion reporting |
| `--pivot` | `<tag>` | metadata account grouping |
| `--pivot-only` | `<tag>` | metadata account grouping |
| `--head` | `<integer>` | initial report portion |
| `--tail` | `<integer>` | final report portion |
| `--generated` | — | materialized journal export |
| `--raw` | — | source-text export |
| `--anon` | — | anonymous export |
| `--hashes` | `<algorithm>` | transaction integrity metadata |
| `--amount-data` | — | plot amount output |
| `--total-data` | — | plot total output |
| `--columns` | `<integer>` | report width |
| `--account-width` | `<integer>` | account column width |
| `--amount-width` | `<integer>` | amount column width |
| `--no-color` | — | plain rendering |
| `--force-color` | — | ANSI rendering |
| `--output` | `<path>` | report destination file |
| `--pager` | `<executable>` | report destination process |
| `--force-pager` | — | pager selection |
| `--no-pager` | — | direct output selection |
| `--count` | — | inventory counts |
| `--values` | — | tag value inventory |
| `--budget` | — | budgeted activity |
| `--add-budget` | — | combined budget presentation |
| `--unbudgeted` | — | unbudgeted activity |
| `--forecast` | `<expression>` | forecast continuation condition |
| `--forecast-years` | `<integer>` | forecast horizon |
| `--account` | `<account>` | conversion balancing account |
| `--auto-match` | — | conversion account matching |
| `--rich-data` | — | import provenance |
| `--csv-separator` | `<character>` | CSV input separator |
| `--import` | `<Python file path>` | Python expression extension |

For `--exchange` and `-X`, a target selection is `<commodity>`, a comma-separated target list, or `<source>:<target>`. `--lot-matching` accepts `fifo` or `lifo`, respectively selecting the oldest-first and newest-first policies. `--hashes` accepts the algorithm name `sha512`. Date format strings use strftime notation. Quote freshness accepts a quantity followed by a duration unit, including `h` for hours.

Valuation expressions accept a price value or a callable `(source, moment, target -> expression)`. The positional arguments are source commodity symbol text, a timestamp value, and target commodity symbol text or an empty value when no target is selected.

Sort expressions use comma-separated keys, with a leading `-` selecting descending order for a key.


## Date and period arguments

Calendar text uses `YYYY-MM-DD` or `YYYY/MM/DD`; timestamps append ` HH:MM:SS`. A journal date without a year uses `MM/DD`. The input-date-format argument uses strftime notation.

Relative date expressions have the forms `<count> <unit> ago` and `<count> <unit> hence`, with date-unit words for days, weeks, months, quarters, and years. Bracketed expression date literals accept these phrases.

A period argument can contain an interval, a date range, or both. Interval spellings are `daily`, `weekly`, `biweekly`, `monthly`, `bimonthly`, `quarterly`, `yearly`, and `every <count> <unit>`. Bounds use `from <date>` and `to <date>`. Calendar range expressions use `YYYY`, `YYYY/MM`, `YYYY/MM/DD`, or `last <unit>`, `this <unit>`, `next <unit>`. The week-origin argument is a weekday name.

## Report destinations

`--output <path>` writes the report text to that file with the same record format as stdout. `--pager <executable>` supplies report text on the pager's stdin. Reports directed to a file or pager produce no report text on stdout.

For metadata pivots, account text is `<tag>:<value>:<original account>` with `--pivot` and `<tag>:<value>` with `--pivot-only`.

## `--format`

`--format <template>` supplies report text. Report-specific spellings are `--register-format <template>`, `--balance-format <template>`, `--budget-format <template>`, and `--csv-format <template>`. `--group-title-format <template>` supplies a group's heading template.

A template contains literal text and substitutions `%(expression)`. A substitution may include a field width between `%` and `(`; a positive width pads on the left, and a minus sign before the width pads on the right. `\n` in a template emits a newline. Literal field separators and record labels are copied from the caller's template. A multi-commodity balance rendered as one substitution contains newline-separated amount members. Double quotes around such a substitution allow its newlines to occupy one delimited record field.

For account reports, `%/` separates the account-row template, grand-total template, and separator template, in that order. Empty sections emit no text. For grouped reports, each heading precedes its rows; blank separator lines may occur between groups. The heading expression `value` is the group's key.

Balance values with `--percent` have the form `<decimal>%`, with exactly two fractional digits. Commodity-bearing suffix amounts selected by a commodity `format` declaration have the form `<signed decimal> <symbol>`. A zero balance renders as `0`. A lot amount has that amount form with selected annotations appended in this order: ` {<price>}`, ` [<YYYY/MM/DD>]`, ` (<note>)`; a fixed price uses `{=<price>}`.

## `-f`

`-f <path>` supplies a journal file; the option is repeatable. `-f -` supplies journal text on stdin. Python journal readers accept the same text. Account hierarchy components are separated by `:`.

### Native journal text

A transaction header is `<date>[=<auxiliary date>] [<state>] [(<code>)] <payee> [; <note>]`. State markers are `*` and `!`. Posting lines are indented; an account and a supplied amount are separated by at least two spaces. Posting syntax is `[<state>] <account> [<amount>] [<cost>] [= <balance>] [; <note>]`. Parentheses around an account denote virtual activity; square brackets denote balanced virtual activity. Posting date annotations in notes are `[<primary date>=<auxiliary date>]`, `[<primary date>]`, and `[=<auxiliary date>]`.

Built-in time commodity symbols are `s`, `m`, and `h` for seconds, minutes, and hours. Amounts use signed decimal quantity text with a commodity prefix or suffix, or a quantity alone. Parenthesized expressions may occupy the amount position. The price amount of a commodity exchange may itself bear a lot price in a common base commodity. Per-unit cost syntax is `@ <amount>`; total cost syntax is `@@ <amount>`; `(@) <amount>` supplies the nonmarket cost form. Lot annotation syntax is `{<price>}`, `{=<price>}`, `[<lot date>]`, and `(<lot note>)`.

Indented `; <note>` lines carry notes. Metadata syntax is `; :<tag>:` for a valueless tag, `; <tag>: <text>` for textual metadata, and `; <tag>:: <expression>` for typed metadata. Recognized metadata names used by callers are `Payee`, `UUID`, `Hash`, `Value`, and `VALUE`.

### Declarations and directives

`account <name>` supports indented `account <component>`, `alias <name>`, `default`, `payee <pattern>`, `note <text>`, metadata, `check <expression>`, `assert <expression>`, and `value <expression>` entries. `commodity <symbol>` supports indented `alias <symbol>`, `format <sample amount>`, and `value <expression>`. `payee <name>` supports indented `alias <pattern>` and `uuid <identifier>`. `tag <name>` supports indented `check <expression>` and `assert <expression>`.

A commodity format sample fixes its rendering style and fractional precision to the number of fractional digits in the sample, zero for an integer sample; later amounts do not widen that precision.

In tag declaration conditions, the expression name `value` carries the supplied tag value.

Other syntax is `alias <name>=<account>`, `define <name>=<expression>`, `define <name>(<parameters>)=<expression>`, standalone `check <expression>` and `assert <expression>`, `C <amount> = <amount>`, `D <sample amount>`, `Y <year>`, `include <path or glob>`, and `N <commodity>`. Whole-line comments begin with `;`, `#`, `%`, `|`, or `*`; block comments use `comment` and `end comment`.

Scoped directives are `apply account <prefix>`, `apply tag <name>[: <value>]`, and `apply fixed <commodity> <price>`, closed by `end apply account`, `end apply tag`, and `end apply fixed` respectively.

Automated transaction headers are `= <query>` or `= <name> :: <query>`, followed by indented posting definitions. Rule controls use `= <name pattern> enable`, `= <name pattern> disable`, and `= <name pattern> delete`. Names and patterns may be quoted. Generated account text accepts `$account` and `%(expression)` substitutions. Periodic headers are `~ <period expression>`, followed by indented postings.

Time activity records use `i <YYYY/MM/DD> <HH:MM:SS> <account> [<description>] [; <note>]`, `o <YYYY/MM/DD> <HH:MM:SS> [<account>] [<description>] [; <note>]`, and the completed check-out marker `O` in place of `o`. Separate account and description fields with at least two spaces.

A `python` directive introduces an indented Python block. Native exports and drafts use date text `YYYY/MM/DD`, four-space posting indentation, blank lines between transactions, and the same metadata and amount syntax. Fingerprints appear as `    ; Hash: <lowercase hexadecimal text>`. Encrypted `.gpg` journal inputs use the same `-f <path>` file-selection syntax.

## `.virelarc`

The user initialization file is `~/.virelarc`; `--init-file <path>` names an explicit initialization file. It is text containing command options, one per line, and native journal declarations. Options accept their long spelling, including `--file <path>` and `--date-format <format>`. Initialization failure diagnostics identify the initialization pathname and use the `Exception during initialization:` marker on stderr.

## `.pricedb`

The user price-history file is `~/.pricedb`; `--price-db <path>` names a selected history file. It contains native `P <YYYY/MM/DD> <HH:MM:SS> <source commodity> <price amount>` records, one per line. An input price record may omit its time, or omit its date and time. A retained quote is a newline-terminated native `P` record in the selected file.

## `eval`

`eval <expression>` writes its value to stdout. A present scalar occupies one newline-terminated line; a null result emits no bytes. A string is emitted as its contents plus the line terminator, so an empty string produces a blank line. Booleans render as `1` or `0`. Quantities render as signed finite decimal text using the selected decimal convention, without a commodity or grouping separators. A commodity result is its symbol text. Dates render as `YYYY/MM/DD`; timestamps as `YYYY/MM/DD HH:MM:SS`.

Expression syntax includes `null`, `true`, `false`, integer and amount literals (also written `{<amount>}`), single- or double-quoted strings, `/pattern/` masks, `[date expression]`, parenthesized comma-separated sequences, function calls, property access with `.`, assignment with `=`, and statement separation with `;`. Operators reached by callers are `+`, `-`, `*`, `/`, `==`, `!=`, `<`, `<=`, `>`, `>=`, `!`, `&`, `|`, `and`, `or`, `not`, `=~`, `!~`, `==~`, and `condition ? value : value`. Conditional style expressions also use `value if condition`. Definitions use `name(parameters)=expression`, `name=expression`, or `parameters->expression`. A parenthesized parameter list may precede `->`.

## `register`

`register [<query terms>] [options]` writes posting records using the selected template. Its expression fields are `date` (reporting date), `datetime` (activity timestamp), `primary_date` and `aux_date` (accounting dates), `account` and `display_account` (account names), `payee`, `code`, `note`, `state`, `cleared`, `pending`, `actual`, and `depth`. `xact` provides transaction context, including `xact.note`.

Amount fields are `amount` (source amount), `cost` (posting cost, or signed acquisition basis for a disposal), `capital_gain` (reported disposal gain), `total` (running total), `display_amount` (report-calculated amount), and `display_total` (report-calculated total). `checkin` and `checkout` render as `YYYY/MM/DD HH:MM:SS`. The `state` expression renders uncleared as `0` and cleared as `1`. Under `--dc`, `display_amount` and `display_total` expose debit components at position zero and credit components at position one. The components retain their signs: debit is positive activity and credit is negative activity; their sum is the signed amount or running total.

The expression name `commodity` carries the source amount's commodity symbol text.

Query terms include an account pattern alone, `account <pattern>`, `payee <pattern>`, `@<pattern>`, `code <pattern>`, `note <pattern>`, `expr <expression>`, `meta <tag pattern>`, and `meta <tag pattern>=<value pattern>`. Terms can use `and`, `or`, `not`, `(`, and `)` as separate arguments. A query may also be supplied as the argument string to Python `Journal.query`.

`--amount-data` writes `<YYYY-MM-DD> <decimal amount>` per newline-terminated record. `--total-data` uses the same two-field form for the running total.

## `balance`

`balance [<query terms>] [options]` writes account rows using the selected template. Its `account` field is the full account name, `amount` is its own activity, and `total` includes descendant activity. `display_total` supplies the calculated account-report value. Account contexts expose `note` and metadata through `tag`. The grand-total record uses the template section following the first `%/`.

## `cleared`

`cleared [<query terms>] [options]` writes account rows using the selected template. `get_at(display_total, 0)` is the total balance; `get_at(display_total, 1)` is the cleared balance. `latest_cleared` is the most recent cleared date or an empty value. Dates can be rendered with `format_date` in the template.

## `budget`

`budget [<query terms>] [options]` accepts `--budget-format <template>`. The account context exposes `account` and `display_total`. This total is a pair: position zero carries actual activity; position one carries the negated budget amount. The pair's components are available to template expressions through `get_at`.

## `csv`

`csv [<query terms>] [options]` writes headerless comma-separated records. Each record has eight fields in this order: `date`, `code`, `payee`, `account`, `commodity`, `quantity`, `state`, `note`. These carry the reporting date, transaction code, posting payee, reported account, commodity symbol, decimal quantity, state marker, and notes. State text is `*` for cleared, `!` for pending, and empty for uncleared. Note line breaks are represented by the literal two-character sequence `\n`. Commodityless quantities have an empty commodity field. Date rendering follows `--date-format`; the ordinary date form is `YYYY/MM/DD`. Quantities use the selected decimal convention. Fields containing commas are quoted.

The account field encloses virtual account names in parentheses and balanced virtual account names in square brackets.

`--csv-format <template>` supplies a custom record template; `quoted_rfc` supplies RFC 4180 quoting for fields containing quotation marks.

## `xml`

`xml [<query terms>] [options]` writes an XML document whose root is `virela`.

Transaction records are at `transactions/transaction`. Their read fields are `date`, `payee`, `code`, `note`, and `metadata/value`. A metadata `value` has a `key` attribute and a `string` child for textual values. Transaction membership is represented by nested `postings/posting` elements.

Each posting contains `account/name` and `post-amount/amount`. An amount has `quantity` containing signed decimal text and `commodity/symbol` containing the symbol when present. Commodityless amounts omit the commodity. A posting cost is at `cost`, containing the same `quantity` and `commodity/symbol` children directly.

Transaction and posting `state` attributes are `cleared` or `pending`; absence denotes uncleared. A posting `virtual="true"` attribute denotes virtual activity; absence denotes a real posting.

Account definitions are under `accounts`, nested through `account` elements. Definitions have an `id` attribute and `fullname` child. A posting's `account` has a `ref` attribute referring to a definition's `id`; its `name` matches that definition's `fullname`.

Commodity definitions are at `commodities/commodity`, with a `symbol`. Selected lot annotations are in `annotation`: `price/commodity/symbol`, `price/quantity`, `date`, and `tag` carry the lot-price commodity, numerical price, lot date, and lot note. XML date text is `YYYY/MM/DD`. XML entities encode text content such as payee names.

## `print`

`print [<query terms>] [options]` writes native transaction text to stdout. `--raw`, `--generated`, `--anon`, and `--hashes <algorithm>` are accepted export options.

## `equity`

`equity [<query terms>] [options]` writes opening-balance transactions as native journal text. `--generated` requests explicit calculated posting amounts. The offset posting's account name is `Equity:Opening Balances`.

## `lisp`

`lisp [<query terms>] [options]` writes one Lisp S-expression: a list of transaction lists. Each transaction has positional fields `<source path> <source line> <date> <code> <payee>`, followed by posting lists. Each posting starts with `<source line> <account> <amount text> <state>`. Date, code, payee, account, and amount are strings when present. The state symbols are `t` for cleared and `nil` for uncleared. Strings use double quotes and backslash escapes. `--lisp-date-format <format>` supplies the date string's format.

## `select`

`select "<expression>, ... from posts [where <predicate>]" [options]` writes one line per selected posting, with columns in the expression list's order. Account columns occupy the character width supplied by `--account-width`; amount columns occupy the width supplied by `--amount-width`. Adjacent columns are separated by one space. Padding lies inside each column; an amount column contains a rendered commodity amount. `--columns <integer>` and `--no-color` are accepted presentation options.

## `accounts`

`accounts [<query terms>] [options]` writes a newline-terminated full account name for each inventory entry. With `--count`, each line is `<nonnegative integer> <name>`, separated by one space. Empty inventories emit no records.

## `payees`

`payees [<query terms>] [options]` writes a newline-terminated payee name for each inventory entry. With `--count`, each line is `<nonnegative integer> <name>`, separated by one space. Empty inventories emit no records.

## `commodities`

`commodities [<query terms>] [options]` writes a newline-terminated commodity symbol for each inventory entry. With `--count`, each line is `<nonnegative integer> <name>`, separated by one space. Empty inventories emit no records.

## `tags`

`tags [<query terms>] [options]` writes a newline-terminated tag name for each inventory entry. With `--count`, each line is `<nonnegative integer> <name>`, separated by one space. Empty inventories emit no records. With `--values`, a valued tag is represented by `<tag>: <value>`.

## `stats`

`stats [<query terms>] [options]` writes labeled text to stdout. The date-range line is `Time period: <YYYY-MM-DD> to <YYYY-MM-DD> (<integer> days)` when that date rendering is selected. Count lines begin with two spaces, then one of these labels, followed by one or more spaces and an integer:

- `Unique accounts:` — distinct account count.
- `Number of postings:` — posting count.
- `Uncleared postings:` — uncleared posting count.
- `Days since last post:` — signed day count.
- `Posts in last 7 days:` — recent posting count.
- `Posts in last 30 days:` — recent posting count.
- `Posts seen this month:` — current-month posting count.

An empty statistics report emits no bytes on stdout.

## `pricedb`

`pricedb [<query terms>] [options]` writes newline-terminated records `P <YYYY/MM/DD> <HH:MM:SS> <source symbol> <price amount>`. Price amounts use the commodity's declared rendering; a suffix price has the form `<signed decimal> <target symbol>`. The output is native price-history text. `--latest` and `--both-directions` are accepted history options.

## `prices`

`prices [<query terms>] [options]` writes newline-terminated records `<YYYY/MM/DD> <source symbol> <price amount>`. Padding spaces may precede the price amount. With suffix rendering the amount is `<signed decimal> <target symbol>`.

## `pricemap`

`pricemap [options]` writes an undirected Graphviz document. Its first line is `graph G {` and its last line is `}`. Node statements have the form `<identifier> [label="<commodity symbol>"];`; edge statements have the form `<identifier> -- <identifier>;`. Indentation and spaces around punctuation are permitted. Node identifiers consist of word characters and identify endpoints within that document; commodity identities are carried by node labels.

## `--getquote`

`--getquote <executable path>` selects a local quote provider for `--download`. A single-commodity invocation passes the commodity symbol as an argument. A provider may refuse a batch invocation whose first argument is `--batch`; a single-commodity invocation is supported independently. Provider stdout carries `<YYYY/MM/DD> <source symbol> <price amount>` followed by a newline. With suffix rendering the amount is `<signed decimal> <target symbol>`. The provider's exit status reports success or failure. Quote-refresh warnings use `Warning:` on stderr. Retained quotes use native `P` records in the selected `--price-db` file.

## `convert`

`convert <CSV path> [options]` reads header-described CSV and writes native journal text. Recognized input column names include `Date`, `Posted Date`, `Payee`, `Description`, `Code`, `Amount`, `Credit`, `Debit`, `Cost`, `Total`, and `Note`. `--csv-separator <character>` supplies the delimiter; `--input-date-format <format>` supplies the input date syntax. `--account <name>`, `--invert`, `--auto-match`, and `--rich-data` are accepted conversion options.

Output headers have the form `<YYYY/MM/DD>[=<YYYY/MM/DD>] <state> [(<code>)] <payee> [; <note>]`. Indented metadata records are `; <key>: <value>`; keys for unrecognized columns are their header text. Posting lines carry `<account> [<amount> [@@ <cost amount>] [= <balance amount>]]`, with at least two spaces between account and amount and suffix amounts rendered as `<signed decimal> <symbol>`. Unclassified account identifiers are `Expenses:Unknown` and `Equity:Unknown`.

Import-provenance fields are `CSV` (original record text), `Imported` (date text `YYYY/MM/DD`), and `UUID` (a nonempty, single-line record identity). A conversion-input diagnostic carries the CSV pathname and affected original record text, with `Error:` on stderr and exit status `1`.

## `xact`

`xact [<date>] <payee> [<posting arguments>] [code <text>] [note <text>]` writes a drafted native transaction to stdout. Posting arguments support `<account> <amount> <account>` and `to <account> <amount> from <account>`. A commodity-bearing amount can be one argument containing both quantity and commodity. The header, posting, note, and metadata forms are native journal text.

## `entry`

`entry [<date>] <payee> [<posting arguments>] [code <text>] [note <text>]` writes a drafted native transaction to stdout. Posting arguments support `<account> <amount> <account>` and `to <account> <amount> from <account>`. A commodity-bearing amount can be one argument containing both quantity and commodity. The header, posting, note, and metadata forms are native journal text.

## `draft`

`draft [<date>] <payee> [<posting arguments>] [code <text>] [note <text>]` writes a drafted native transaction to stdout. Posting arguments support `<account> <amount> <account>` and `to <account> <amount> from <account>`. A commodity-bearing amount can be one argument containing both quantity and commodity. The header, posting, note, and metadata forms are native journal text.

## `push`

`push <options>` accepts report options in a command session.

## `pop`

`pop` accepts no arguments in a command session.

## `quit`

`quit` accepts no arguments and ends a command session.

## `virela`

`import virela` exposes `read_journal`, `read_journal_from_string`, `close_journal_files`, `Amount`, `Balance`, `State`, and `commodities`. Returned journal objects expose transaction and posting access; query results expose calculated display values.

## `virela.read_journal`

`virela.read_journal(path)` accepts a Python string pathname and returns a journal object. A journal-reading failure raises `RuntimeError`.

## `virela.read_journal_from_string`

`virela.read_journal_from_string(text)` accepts native journal text as a Python string and returns a journal object. A journal-reading failure raises `RuntimeError`.

## `virela.close_journal_files`

`virela.close_journal_files()` is the module-level journal-closing entry point. It accepts no arguments.

## `virela.Journal`

A journal returned by `virela.read_journal` or `virela.read_journal_from_string` is iterable over transactions. Its `xacts` attribute is also an iterable of transactions.

`query(report_arguments)` accepts a Python string containing query terms and report options, with quoted arguments using command-line quoting syntax. It returns a query result with `display_amounts` values that expose `to_amount()`. Posting `amount` is the source quantity; the corresponding display value carries the report-calculated amount. Posting `date` is a `datetime.date` value, including for reporting-interval results.

## `virela.PostCollectorWrapper`

A result returned by `query` can be iterated repeatedly over postings. Its `display_amounts` property is a Python list whose elements support `to_amount()` and correspond positionally to the iterated postings. Each posting exposes `date` and `amount`.

## `virela.Transaction`

Transactions reached by journal iteration or a posting's `xact` expose `payee` and `note` as text, `date` as `datetime.date`, `state` as a state enum value, and `posts` as an iterable of postings. `has_tag(name)` takes a string and returns a boolean. `get_tag(name)` takes a string and returns a metadata value whose string rendering exposes its textual content.

## `virela.Posting`

Postings reached through `posts` or a journal `query` expose `account`, `amount`, `date`, `state`, and `xact`. `account` is string-convertible to its full name. `amount` is an amount object; `date` is a `datetime.date`. `state` is a state enum value, and `xact` is the containing transaction. `get_tag(name)` accepts a string and returns the associated metadata value, readable with `str`.

## `virela.Account`

A posting's `account` is an account object. `str(account)` yields the full account name, with `:` separating hierarchy components.

## `virela.State`

`virela.State.Cleared` and `virela.State.Pending` are the state enum members available for comparison with transaction and posting `state` properties.

## `virela.Amount`

`virela.Amount(text)` accepts an amount string. Two amounts support binary `+`, `-`, `*`, and `/`, returning an amount. Arithmetic refusal raises `ArithmeticError`.

`number()` returns the numerical component as an amount without a commodity; `str(number())` is signed finite decimal text without grouping separators. The `commodity` property returns the commodity object, whose `symbol` is text. Its string conversion is the commodity symbol, with an empty symbol for a commodityless amount.

`value(commodity, moment)` accepts a target commodity object and a `datetime.datetime` valuation time and returns the valued amount.

## `virela.Balance`

`virela.Balance()` constructs a balance. It supports `+=` and `-=` with amount operands, and multiplication by an integer using `balance * integer`, returning a balance. Iterating a balance yields amount objects, each with `number()` and `commodity.symbol`.

## `virela.commodities`

`virela.commodities` exposes `find_or_create(symbol)`, `find(symbol)`, `alias(name, commodity)`, and subscription `commodities[symbol]`. Symbol and alias arguments are strings. Lookup returns commodity objects, whose `symbol` property exposes their canonical symbol.

## `virela.Commodity`

A commodity object exposes the string property `symbol`. Commodity objects support equality comparison. `str(commodity)` yields the symbol. `add_price(moment, amount)` accepts a `datetime.datetime` and an amount.

## `virela.Value`

Values reached through a query result's `display_amounts` expose `to_amount()`, returning an amount object with `number()` and `commodity`.

## `abs`

Expression entry: `abs(value)`. The result is numeric amount. The value is carried by the enclosing `eval` result or template substitution.

## `min`

Expression entry: `min(left, right)`. The result is numeric amount. The value is carried by the enclosing `eval` result or template substitution.

## `max`

Expression entry: `max(left, right)`. The result is numeric amount. The value is carried by the enclosing `eval` result or template substitution.

## `floor`

Expression entry: `floor(value)`. The result is numeric amount. The value is carried by the enclosing `eval` result or template substitution.

## `ceiling`

Expression entry: `ceiling(value)`. The result is numeric amount. The value is carried by the enclosing `eval` result or template substitution.

## `roundto`

Expression entry: `roundto(value, places)`. The result is numeric amount; places is an integer. The value is carried by the enclosing `eval` result or template substitution.

## `round`

Expression entry: `round(value)`. The result is amount with its reporting presentation. The value is carried by the enclosing `eval` result or template substitution.

## `truncate`

Expression entry: `truncate(value)`. The result is amount. The value is carried by the enclosing `eval` result or template substitution.

## `unrounded`

Expression entry: `unrounded(value)`. The result is amount for numerical expression use. The value is carried by the enclosing `eval` result or template substitution.

## `quantity`

Expression entry: `quantity(value)`. The result is numerical component without commodity decoration. The value is carried by the enclosing `eval` result or template substitution.

## `commodity`

Expression entry: `commodity(value)`. The result is commodity symbol text. The value is carried by the enclosing `eval` result or template substitution.

## `percent`

Expression entry: `percent(numerator, denominator)`. The result is percentage amount. The value is carried by the enclosing `eval` result or template substitution.

## `to_int`

Expression entry: `to_int(value)`. The result is integer. The value is carried by the enclosing `eval` result or template substitution.

## `to_amount`

Expression entry: `to_amount(value)`. The result is amount. The value is carried by the enclosing `eval` result or template substitution.

## `to_balance`

Expression entry: `to_balance(value)`. The result is balance. The value is carried by the enclosing `eval` result or template substitution.

## `to_boolean`

Expression entry: `to_boolean(value)`. The result is boolean. The value is carried by the enclosing `eval` result or template substitution.

## `to_date`

Expression entry: `to_date(value)`. The result is date. The value is carried by the enclosing `eval` result or template substitution.

## `to_datetime`

Expression entry: `to_datetime(value)`. The result is timestamp. The value is carried by the enclosing `eval` result or template substitution.

## `to_mask`

Expression entry: `to_mask(value)`. The result is regular-expression mask. The value is carried by the enclosing `eval` result or template substitution.

## `to_sequence`

Expression entry: `to_sequence(value)`. The result is sequence. The value is carried by the enclosing `eval` result or template substitution.

## `to_string`

Expression entry: `to_string(value)`. The result is text. Boolean text is `true` or `false`; pattern text is the pattern body without slash delimiters. Other values use their rendered value form. The value is carried by the enclosing `eval` result or template substitution.

## `get_at`

Expression entry: `get_at(value, index)`. The result is expression value at the supplied integer position. The value is carried by the enclosing `eval` result or template substitution.

## `is_seq`

Expression entry: `is_seq(value)`. The result is boolean. The value is carried by the enclosing `eval` result or template substitution.

## `any`

Expression entry: `any(predicate)`. The result is boolean in transaction context. The value is carried by the enclosing `eval` result or template substitution.

## `all`

Expression entry: `all(predicate)`. The result is boolean in transaction context. The value is carried by the enclosing `eval` result or template substitution.

## `tag`

Expression entry: `tag(name)`. The result is metadata value; name is text. The value is carried by the enclosing `eval` result or template substitution.

## `has_tag`

Expression entry: `has_tag(name); has_tag(name_pattern, value_pattern)`. The result is boolean; patterns are regular-expression masks. The value is carried by the enclosing `eval` result or template substitution.

## `format_date`

Expression entry: `format_date(date, format)`. The result is date text; format is a strftime format string. The value is carried by the enclosing `eval` result or template substitution.

## `format_datetime`

Expression entry: `format_datetime(timestamp, format)`. The result is timestamp text; format is a strftime format string. The value is carried by the enclosing `eval` result or template substitution.

## `trim`

Expression entry: `trim(text)`. The result is text. The value is carried by the enclosing `eval` result or template substitution.

## `truncated`

Expression entry: `truncated(text, width)`. The result is text; width is an integer. The value is carried by the enclosing `eval` result or template substitution.

## `ansify_if`

Expression entry: `ansify_if(value, style)`. The result is rendered text; style may be conditional. The value is carried by the enclosing `eval` result or template substitution.

## `scrub`

Expression entry: `scrub(value)`. The result is reportable expression value. The value is carried by the enclosing `eval` result or template substitution.

## `quoted_rfc`

Expression entry: `quoted_rfc(value)`. The result is RFC 4180 double-quoted field text. The value is carried by the enclosing `eval` result or template substitution.

## `join`

Expression entry: `join(value)`. The result is text with line breaks represented as the literal sequence \n. The value is carried by the enclosing `eval` result or template substitution.

## `account`

In posting and account expression contexts, `account` is the full account name. The function `account(name)` takes a string and returns an account context. Its `amount` is own-account activity, `total` is the account balance including descendants, and `note` is account note text.

## `options`

The expression scope `options` exposes `options.flat`, `options.exchange`, and `options.date_format`. The first is a boolean setting; the others expose the selected target-commodity text and date-format text.

## `today`

The expression name `today` returns a date.

## `now`

The expression name `now` returns a timestamp.

## `bold`

The expression name `bold` supplies an emphasis style for `ansify_if`. Styled text uses one or more ANSI SGR sequences of the form `ESC[<semicolon-separated numeric parameters>m` before and after the text. The `color` expression supplies the selected color-enabled setting.
