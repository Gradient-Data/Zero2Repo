# Zelquora

Zelquora is a plain text, double-entry bookkeeping engine for producing accounting reports and exports.

### FP-01: Journal transactions

- Read transactions with dates or timestamps, account postings and optional descriptions, codes, comments and metadata from a journal. Dates use the configured default time; timestamps without a zone use the configured timezone. Explicit offsets identify the actual instant, with precision up to nanoseconds.
- Transaction posting values must balance to zero. When the final posting omits its amount, determine the balancing amount in the common value commodity. Reject an unbalanced transaction and malformed journal data.
- Preserve hierarchical account names and commodity units on postings. Support both unit prices and total prices for postings, so that transactions involving different commodities can balance by their stated values while reports retain the original quantities and commodities.
- A unit price gives the value of one unit of the posting commodity; a total price gives the value of the entire posting. The balancing value of a posting without a price is its amount in its own commodity. Reject a transaction whose posting values have different value commodities.
- Reject an explicitly stated zero posting amount, a negative unit price, a negative total price for a positive posting amount, a nonnegative total price for a negative posting amount, or a posting priced in its own commodity.
- Accept transaction UUIDs, external reference IDs, hierarchical tags and point locations as metadata. Reject duplicate tags and repeated declarations of the same metadata kind within a transaction, and reject empty external reference IDs. External reference ID uniqueness is disabled unless enabled in configuration. When enabled, reject repeated IDs anywhere in the input journal, even if a transaction filter would exclude them; transactions without an external reference ID remain permitted.
- Accept geographic points in the coordinate form of RFC 5870 (2010), using WGS 84 latitude and longitude and optional altitude in metres. Reject latitude outside minus 90 to 90 degrees, longitude outside minus 180 to 180 degrees, altitude below minus 6,378,137 metres, and geographic URI parameters.

- Accept decimal journal amounts and prices with no more than 28 fractional digits, provided that the magnitude of the integer formed by removing the decimal point and leading zeros is no greater than 79,228,162,514,264,337,593,543,950,335. Refuse decimal inputs outside these bounds. Preserve exact decimal sums and price products within these bounds; computations exceeding these bounds are outside the supported arithmetic domain.
- Support a fixed offset or a named geographic timezone for transaction times without an explicit zone. Use UTC when neither is specified; refuse configurations specifying both or an invalid zone or offset. Named zones apply their seasonal offset changes; a fixed offset does not change seasonally. Reject invalid calendar dates, invalid times and timestamps with more than nine fractional second digits.
- Permit postings without a commodity only when the configuration allows unnamed commodities; otherwise refuse them. With a commodity chart enabled, unnamed commodities are disallowed unless explicitly permitted. Disabling the commodity chart allows unnamed commodities by default. Keep unnamed balances separate from balances in every named commodity.

### FP-02: Journal storage and configuration

- Read a single journal file or all files with the selected extension recursively beneath a filesystem journal directory. Reject inaccessible input or malformed configuration.
- Read all files with the selected extension recursively beneath the selected journal directory at the Git revision identified by a reference or commit, without substituting uncommitted working tree content. Reject unavailable repository or revision data. A revision with no matching journal files is an empty journal.
- Apply command-line settings over corresponding configuration settings. Reject conflicting input selections and incomplete combinations of output directory and output name. Supplying a Git repository on the command line requires a journal directory, extension and either a reference or a commit, but not both. Supplying a filesystem root on the command line requires a journal directory and extension; supplying a filesystem extension requires a journal directory. Configuration may contain settings for both storage backends; the storage selection chooses which backend to read. A complete command-line input selection replaces the configured input selection. A command-line Git commit or reference replaces the configured revision.
- The generated starter configuration disables strict validation, auditing, external reference ID uniqueness and market valuation. It uses midnight as the default time and UTC as the transaction and report timezone.
- Create a new journal setup or initialize one in the current directory, supplying a usable configuration and starter journal. Refuse a new setup when its destination already exists. Initialization in an existing directory is refused when either the configuration directory or journal directory already exists.

- Resolve configured filesystem roots, Git repositories, chart files and price files, and command-line filesystem roots and Git repositories, relative to the configuration file location. Resolve command-line journal file and price-file paths relative to the current working directory. A filesystem journal directory is relative to the selected filesystem root; a Git journal directory is relative to the repository tree root.

### FP-03: Transaction validation

- In strict mode, reject transactions using accounts, named commodities or tags absent from their configured charts. Charting an account does not authorize postings to uncharted ancestors or descendants. With strict mode disabled, accept valid names without requiring chart membership.
- In strict mode, require the target commodity for market valuation and the balancing account of a requested equity export to be charted.

### FP-04: Transaction selection

- Select whole transactions using conditions on timestamp, code, description, UUID, external reference ID, tags or transaction comments, and on posting account, comment, amount or commodity. A posting condition selects a transaction when a posting satisfies that condition. Transactions excluded by the filter contribute nothing to reports or exports.
- Combine transaction conditions with conjunction, disjunction and negation. Conjunction and disjunction require at least two child conditions; refuse combinations with fewer children. Each posting condition may be satisfied by a different posting in the same transaction. A timestamp lower bound includes its boundary and an upper bound excludes its boundary.
- Select locations within a latitude and longitude bounding box, including points with altitude. A three-dimensional box additionally requires altitude within its bounds and excludes points without altitude; both forms exclude transactions without locations.
- Reject malformed filter definitions and invalid regular expressions.
- Match code, description, external reference ID, tags, transaction comments, posting account, posting comment and posting commodity against the supplied regular expression; each expression must match the entire relevant field. Tags and transaction comments match when any individual tag or comment matches. A missing optional field does not match. A UUID condition matches the same UUID. An amount condition compares the posting amount with the supplied value using equality, strictly less than, or strictly greater than, and also requires that posting's account to match the supplied expression.
- Geographic box boundaries are inclusive. A box whose west boundary is greater than its east boundary crosses the antimeridian and includes longitudes on either side of it.
- Reject a request whose journal or transaction filter yields no transactions.

- Refuse bounding boxes with latitude outside minus 90 to 90 degrees, longitude outside minus 180 to 180 degrees, or a northern boundary south of the southern boundary. Three-dimensional boxes also refuse a lower altitude below minus 6,378,137 metres or an upper altitude below the lower altitude.

### FP-05: Account selection

- Select report and equity export accounts using full-name regular expression matches; an account is selected when any expression matches, and an empty selector list selects all accounts. If no selectors are supplied at any level, select all accounts. A selector matching only a parent does not select its descendants. An empty command-line selection selects all accounts. A command-line selector overrides configured per-report, equity and global selectors; otherwise a per-report or equity selector overrides the configured global selector.
- Reject invalid account selector expressions.

### FP-06: Commodity market valuation

- Given price records and a target commodity, value postings using a direct recorded conversion to that target. Each price record supplies a time, source commodity, target commodity and price per unit. Offer the latest recorded price, the latest price strictly before a supplied time, and the price at or most recently before each transaction time. Recorded transaction costs do not determine these market rates. Price timestamps use the journal time and timezone rules. Conflicting prices for the same commodity pair at the same instant are outside the supported price data domain.
- Keep the original commodity and amount when no applicable direct price exists; do not infer reverse rates or conversion chains. Postings without a commodity are not converted.
- Reject a given-time lookup without its time and reject a supplied lookup time for a different lookup mode. Reject malformed or inaccessible price data when a price lookup mode is enabled. Reject an enabled lookup without a target commodity; when lookup is disabled, report original quantities.
- For an applicable direct price, multiply the posting quantity by the recorded price per unit to obtain its value in the target commodity.

### FP-07: Balance Report

- Produce account balances from the selected transactions, separately by commodity. Each account has its own sum of amounts posted directly to it. Flat balances show accounts with direct postings. Tree balances additionally show ancestor accounts and, for each account, the sum of its own and all descendant postings. Preserve accounts with a zero balance when they have postings, and preserve zero-valued ancestors in tree view.
- Allow balance values to be inverted by reversing their signs, and apply market valuation when requested.

- Account selection controls which balance accounts are displayed. A displayed account's descendant total includes all descendants in the selected transactions, including descendants not displayed by the account selector. Report a total for each commodity equal to the sum of the displayed accounts' own direct balances, without counting descendant totals again. When no accounts match, produce an empty balance result.
- Use tree view when no balance view is specified; refuse unsupported balance views.

### FP-08: Balance Group Report

- Produce balances grouped by transaction time using calendar year, calendar month, calendar date, week or week date. Determine weeks and week dates according to ISO 8601-1:2019 from the transaction date in the configured report timezone. Compute calendar group boundaries in that same timezone and provide flat or tree account balances for each group. Each group contains only that period's balances, with no carry-over from previous groups.
- Use the balance report's own-balance, descendant-total, zero-balance, account-selection and commodity-total rules within each group. Apply inversion and requested market valuation to each group. Omit groups with no matching accounts and omit periods with no transactions.

- Use tree view when no grouped balance view is specified; refuse unsupported views and grouping modes.

### FP-09: Register Report

- Produce a chronological register of the selected transactions and their selected postings, with a running balance per account and commodity starting from zero. Retain separate transaction entries even when their recorded attributes are identical. Omit transactions with no selected postings. Show each transaction's time and its recorded code, description, UUID, external reference ID, location, tags and transaction comments, together with each selected posting's account, original amount, original commodity and comment.
- A running balance includes the current posting and earlier postings in the register for that same account and resulting commodity. Market valuation changes the amounts contributing to running balances while retaining the original posting quantities; contributions converted to the same account and commodity share one running balance. For valuation at transaction time, show the applicable rate on converted postings. Inversion reverses the signs of displayed posting amounts and running balances. Display transaction times in the configured report timezone, with date, seconds or full precision as selected; the default display is date only.

### FP-10: Accounting exports

- Export all postings of the selected transactions, retaining their times, recorded metadata, quantities, commodities, comments and transaction balancing values independently of report account selectors, market valuation and inversion. For transactions without an inferred zero posting, the exported journal can be read again to recover this information. Transactions with an inferred zero posting are outside the journal export round-trip guarantee.
- Export nonzero selected account balances as balanced equity transactions, separately by commodity. When the selected balances for a commodity have a nonzero sum, use the configured equity account for the balancing posting. When at least one selected balance is nonzero, the exported journal can be read again to reproduce the selected balances in accounts other than the balancing account. Omit a balancing posting when the commodity sum is zero. When all selected balances are zero, produce no equity transactions.
- Export the distinct posting account names appearing in the selected transactions as a reusable chart of accounts, independently of report account selectors. Do not add ancestors that have no postings.

- Equity exports use each selected account's own balance, without duplicating descendant totals, and apply requested valuation and inversion. Date each equity transaction at the latest timestamp in the selected transaction set and preserve the full available decimal precision, independent of report display precision.

### FP-11: Audit information

- In audit mode, provide a transaction set checksum and set size for the transactions used in accounting, and identify each report's account selection with a checksum for a nonempty selector or an indication that all accounts are selected. Reject missing or duplicate transaction UUIDs anywhere in the input journal when transaction set checksums are enabled, even if a transaction filter would exclude the offending transactions. Account selection does not change the transaction set checksum or set size.
- Support SHA-256, SHA-512/256 and SHA-512 as specified by FIPS 180-4 (2015), and SHA3-256 and SHA3-512 as specified by FIPS 202 (2015). Refuse unsupported checksum algorithms. Compute the transaction set checksum over the UTF-8 encoding of canonical lowercase UUID strings as defined by RFC 9562 (2024), sorted in ascending lexicographic order and each followed by a line feed, using the selected algorithm. Compute a nonempty account selector checksum over the UTF-8 encoding of selector expressions sorted in ascending lexicographic order and each followed by a line feed, using the same algorithm.
- For Git journal input, expose the selected commit, author, author timestamp and subject with the report, allowing the same revision to be selected again even without checksum auditing.

### FP-12: Report delivery

- Generate the requested Balance Report, Balance Group Report and Register Report in text or JSON, and deliver requested reports and exports to the selected output location. Without an output destination, display reports directly as text. A file destination may request text, JSON or both formats together; use text when no file format selection is supplied. Permit reports and exports to be disabled independently.
- Reject unsupported report, export or output format selections, and report output write failures.
- Report numbers use configurable minimum and maximum decimal places, each from zero through 28 inclusive, with the minimum no greater than the maximum; refuse settings outside that range. Round values to the displayed precision using nearest rounding with exact ties away from zero. Display rounding must not change the underlying balances or journal exports. Requests are within the supported report formatting domain only when every displayed value's integer digits, decimal point when the minimum is nonzero, and minimum fractional digits together occupy at most 32 characters, excluding the sign.
