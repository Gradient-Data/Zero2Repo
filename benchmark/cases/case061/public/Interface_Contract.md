# Interface Contract

Run `target/release/zelquora` from the product root. Text files and captured output use UTF-8. Successful commands exit `0`. Rejected data, configuration, setup destinations or output writes exit `1` with a diagnostic on stderr. Command-line syntax errors, including incomplete or conflicting argument combinations and unsupported report, export or format arguments, exit `2` with a diagnostic on stderr. Filter definitions, account expressions and Git revisions are data even when supplied on the command line. Reports without a file destination appear on stdout.

## `zelquora`

Both `kernel.input.git.repo` and `--input.git.repository` accept a Git working tree root or its `.git` directory.

The command accepts `--config <path>`, `--input.file <path>`, `--input.fs.path <path>`, `--input.fs.dir <directory>`, `--input.fs.ext <extension>`, `--input.git.repository <path>`, `--input.git.dir <directory>`, `--input.git.ext <extension>`, `--input.git.ref <reference>`, `--input.git.commit <commit>`, `--output.dir <directory>`, `--output.prefix <prefix>`, `--api-filter-def <JSON>`, `--price.before <timestamp>`, `--pricedb <path>`, `--accounts <expressions...>`, `--invert`, `--reports <selection...>`, `--exports <selection...>` and `--formats <selection...>`.

`new <directory>` creates a setup in the named directory; `init` creates one in the current directory. The setup configuration is `conf/zelquora.toml` and the journal directory is `txns`.

With a file destination, reports are named `<prefix>.bal.json`, `<prefix>.balgrp.json`, `<prefix>.reg.json`, `<prefix>.bal.txt`, `<prefix>.balgrp.txt`, and `<prefix>.reg.txt`; exports are `<prefix>.identity.txn`, `<prefix>.equity.txn`, and `<prefix>.accounts.toml`.

## `configuration`

The configuration file is TOML. Its fields are:

- `kernel.strict`, `kernel.audit.mode`, `kernel.audit.hash`, `kernel.ext-id.unique`, `kernel.timestamp.default-time`, `kernel.timestamp.timezone.name`, and `kernel.timestamp.timezone.offset`.
- `kernel.input.storage`, `kernel.input.fs.path`, `kernel.input.fs.dir`, `kernel.input.fs.ext`, `kernel.input.git.repo`, `kernel.input.git.dir`, `kernel.input.git.ext`, and `kernel.input.git.ref`.
- `transaction.accounts.path`, `transaction.commodities.path`, and `transaction.tags.path`.
- `price.db-path` and `price.lookup-type`.
- `report.report-timezone`, `report.scale.min`, `report.scale.max`, `report.formats`, `report.accounts`, `report.targets`, `report.commodity`, `report.balance.title`, `report.balance.type`, `report.balance.accounts`, `report.balance-group.title`, `report.balance-group.type`, `report.balance-group.group-by`, `report.balance-group.accounts`, `report.register.title`, `report.register.accounts`, and `report.register.timestamp-style`.
- `export.targets`, `export.equity.equity-account`, and `export.equity.accounts`.

Value spellings: `price.lookup-type` is `none`, `last-price`, `given-time` or `txn-time`; `report.balance.type` and `report.balance-group.type` are `flat` or `tree`; `report.balance-group.group-by` is `year`, `month`, `date`, `iso-week` or `iso-week-date`; `report.register.timestamp-style` is `date`, `seconds` or `full`; `report.formats` entries are `txt` or `json`; `report.targets` entries are `balance`, `balance-group` or `register`; `export.targets` entries are `identity`, `equity` or `accounts`. `kernel.timestamp.default-time` is a TOML local time, `kernel.timestamp.timezone.offset` is `±HH:MM`, and zone names are IANA identifiers. The `--reports`, `--exports` and `--formats` flags take the same spellings as space-separated values; `--reports` and `--exports` accept an empty string for an empty selection. For `--accounts`, a single empty-string argument denotes the empty selector list.

Chart files are TOML: `accounts`, `commodities` and `tags` are arrays of strings in their respective files; the commodity chart also accepts `permit-empty-commodity` as a boolean. A chart path can be `none`.

`kernel.strict`, `kernel.audit.mode`, and `kernel.ext-id.unique` are booleans. `kernel.input.storage` is `fs` or `git`. `kernel.audit.hash` is a string containing the algorithm name. Path, directory, extension, reference, title, selector and commodity fields are strings; selector and target lists are arrays of strings, and scale fields are integers.

## `filter`

`--api-filter-def` takes a JSON object with a `txnFilter` member. Each condition is an object keyed by its kind. `TxnFilterTxnCode`, `TxnFilterTxnDescription`, `TxnFilterTxnExtId`, `TxnFilterTxnTags`, `TxnFilterTxnComments`, `TxnFilterPostingAccount`, `TxnFilterPostingComment`, and `TxnFilterPostingCommodity` contain a string `regex`. `TxnFilterTxnUUID` contains `uuid`. `TxnFilterPostingAmountEqual`, `TxnFilterPostingAmountLess`, and `TxnFilterPostingAmountGreater` contain `regex` and numeric `amount`. `TxnFilterTxnTSBegin` contains `begin`; `TxnFilterTxnTSEnd` contains `end`; both are `YYYY-MM-DDTHH:MM:SS[.<fraction>](Z|±HH:MM)` strings. `TxnFilterAND` and `TxnFilterOR` contain `txnFilters`, an array of conditions; `TxnFilterNOT` contains a `txnFilter` condition. `TxnFilterBBoxLatLon` contains decimal strings `south`, `west`, `north`, `east`; `TxnFilterBBoxLatLonAlt` additionally contains `depth` and `height`.

## `journal`

Journal input and journal exports are UTF-8 text. A transaction header carries a date or timestamp, optional parenthesized code and optional description introduced by `'` and extending to the end of the header line. Indented posting lines have `<account> <amount> [<commodity>] [@ <unit price> <value commodity> | = <total price> <value commodity>] [; <comment>]`; the final posting can omit its amount. Indented comments begin with `;`. Indented metadata lines use `# uuid: <UUID>`, `# ext-id: <text>`, `# tags: <tag>[, <tag>...]`, and `# location: geo:<latitude>,<longitude>[,<altitude>]`. Price records have `P <timestamp> <source commodity> <price> <target commodity>`. A date is `YYYY-MM-DD`; a timestamp is `YYYY-MM-DDTHH:MM:SS[.<fraction>][Z|±HH:MM]`; price records and `--price.before` accept either form.

## `reports`

JSON balance reports contain `balances` and `deltas` arrays. A balance row has `account` (string), `accountSum` (decimal string), optional `accountTreeSum` (decimal string), and optional `commodity` (string). A delta row has `delta` (decimal string) and optional `commodity` (string). An absent commodity denotes the unnamed commodity.

JSON grouped balance reports contain `groups`, an array of objects with `title`, `balances`, and `deltas`; their rows have the balance and delta forms above. Group titles are `YYYY-MM-DD` (date), `YYYY-MM` (month), `YYYY` (year), `YYYY-Www` (ISO week) or `YYYY-Www-D` (ISO week date), using the ISO week-numbering year for week titles.

JSON register reports contain `transactions`, an array of objects with `displayTime`, `txn`, and `postings`. `displayTime` is `YYYY-MM-DD` for date style, `YYYY-MM-DD HH:MM:SS` for seconds style, and `YYYY-MM-DD HH:MM:SS.<fraction>` for full style. `txn.timestamp` is an ISO date-time with an offset and optional bracketed zone. The optional `txn` fields `code`, `description`, `uuid`, `extId` are strings; `tags` and `comments` are string arrays; `location` has decimal strings `lat`, `lon`, and optional `alt`. Each posting has `account`, decimal strings `amount` and `runningTotal`, and optional strings `commodity`, `baseCommodity`, `rate`, and `comment`; `rate` is a decimal string. On a converted posting, `baseCommodity` identifies the original commodity and `commodity` identifies the resulting commodity.

Report `metadata.items` contains objects keyed by `TxnSetChecksum`, `AccountSelectorChecksum`, or `GitInputReference`. The checksum objects contain `hash` with `algorithm` and `value` strings: For digest checksums, `algorithm` is the configured algorithm name and `value` is its hexadecimal encoding. `TxnSetChecksum` also contains integer `size`. The all-accounts indication is `select all` in `hash.value`. `GitInputReference` contains strings `commit`, `author`, `date`, and `subject`; `commit` is the full hexadecimal commit ID, `author` is `<name> <<email>>`, and `date` uses `YYYY-MM-DD HH:MM:SS ±HHMM`.

Text reports put the configured title on a line of its own. Each grouped balance period starts with its group title on a line of its own, using the JSON group-title forms. Balance rows are whitespace-delimited `<own amount> [<tree amount>] <commodity> <account>`; register posting rows are `<account> <amount> <running total> <commodity>`.

The account chart export is TOML containing `accounts`, an array of account-name strings.
