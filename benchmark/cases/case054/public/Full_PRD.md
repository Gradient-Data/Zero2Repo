# Virela Full PRD

Virela is a command-line, double-entry accounting system that reads text journals and produces financial reports, data exports, and tools for working with accounting records.

### FP-01: Commodity quantities and arithmetic

- Accept signed decimal quantities with user-defined commodities, including currencies, securities, and units of time, and quantities without a commodity. Support decimal-point and decimal-comma input conventions selected by the caller. Retain distinct commodities separately when adding them into an account balance.

- Preserve exact arithmetic on finite decimal inputs through addition, subtraction, multiplication, and division by a nonzero quantity, independently of the precision used to display a result. Refuse division by zero as an arithmetic failure.

- Arithmetic constrained to an individual-amount result requires matching commodities for addition and subtraction unless one operand has no commodity. A commodity-bearing left operand retains its commodity when the right operand has none; a commodityless left operand yields the numerical sum or difference without a commodity when the right operand has one. Refuse incompatible individual-amount arithmetic as an arithmetic failure. For operands other than percentages, multiplication and division retain the left operand's commodity when both operands have commodities, and otherwise retain the commodity of the operand that has one. A percentage used as the right operand is treated as its fraction of one hundred. Percentage multiplication keeps the left commodity when present and otherwise the percentage commodity; percentage division keeps the left operand's commodity, including its absence.

- Apply declared commodity equivalences to convert quantities between equivalent units without changing their represented quantity. Built-in time equivalences are sixty seconds per minute and sixty minutes per hour. Journal quantities in equivalent units are normalized to the smallest equivalent unit; callers may request that unit for reporting or select an equivalent target unit.

- Provide numeric absolute value, negation, minimum, maximum, truncation toward zero at the commodity's display precision, floor, ceiling, and rounding to a requested decimal place. Rounding to a requested decimal place chooses the nearest value, with exact halfway cases rounded away from zero; negative decimal-place requests round to tens and larger powers of ten.

- Permit a commodity declaration to fix its fractional precision for rounded rendering and zero tests. For commodities with fractional ordinary journal amounts and no fixed precision, use the greatest number of fractional decimal places supplied in those amounts. Rounded rendering does not change quantities used by subsequent calculations. Permit an explicit reporting precision cap without changing the underlying quantities.

- Allow extraction of an amount's numerical quantity without its commodity and calculation of one quantity as a percentage of another nonzero quantity.

### FP-02: Calendar dates and reporting periods

- Interpret calendar dates and timestamps with time-of-day precision, and permit a caller-selected input date convention. Refuse nonexistent calendar dates and unrecognizable date expressions as invalid dates.

- Interpret today, yesterday, and tomorrow relative to the reporting date, and relative offsets in days, weeks, months, quarters, and years. A caller-supplied reporting date replaces the current local date for these calculations; otherwise use the current local date. A reporting date supplied without a time denotes midnight.

- Resolve a specified calendar year, month, or day, and the current, previous, or next day, week, month, quarter, or year, into its corresponding date range. Date ranges include their beginning and exclude their ending.

- Support reporting intervals of one day, one week, two weeks, one month, two months, one quarter, and one year, and caller-specified positive multiples of days, weeks, months, quarters, and years. Date interval summaries at their interval beginning. Refuse unrecognized interval expressions as invalid periods.

- When no beginning is explicitly supplied, align week intervals to Sunday by default and allow any day of the week to be selected instead, and align month, quarter, and year intervals to their calendar beginnings. An explicitly supplied beginning is preserved as the interval origin for weeks, months, quarters, and years, including when explicit-origin alignment is requested.

### FP-03: Journal input and command sessions

- Read native journals from one or more caller-selected files or from standard input. Combine their transactions into the requested report without modifying the input journals. A missing requested file causes an input failure identifying that file; an unreadable requested file causes an input failure.

- Accept transactions containing a date, a payee or description, and postings to named accounts. Account hierarchies may contain user-chosen descendants, and accounts and commodities need not be declared in advance under ordinary journal reading. Refuse malformed transaction records as journal-input failures that identify their source location.

- Include referenced journals as part of the surrounding journal, including nested includes and wildcard selections. Resolve a relative include against the containing journal's directory. Refuse an explicitly named missing include as an input failure identifying the reference.

- Ignore standalone and block comments as accounting activity. A journal-supplied default year supplies the year for subsequent dates that omit it, while a date with an explicit year retains that year.

- Accept reporting settings from initialization files, environment settings, and explicit command arguments, with initialization settings overriding environment defaults and explicit command arguments overriding both. Explicitly selected journal files replace files supplied by those defaults; multiple explicitly selected files are combined. An isolated invocation uses its explicit arguments while disregarding initialization settings, environment defaults, and the default price-history file.

- Allow multiple commands in an interactive session or a caller-supplied command script. In an interactive session, pushed option settings apply to subsequent reports until popped, after which the preceding settings apply again. An unknown command or option is refused as an invocation failure. After a rejected command in an interactive session, subsequent commands remain usable.

- Read a GPG-encrypted journal when the corresponding decryption key is available locally, exposing its accounting contents while leaving the encrypted input intact. Missing decryption material or unsuccessful decryption causes a decryption failure.

- Initialization files may supply reporting settings and declarations, but must not contain ordinary, automated, or periodic transactions; such contents cause an initialization-input failure.

### FP-04: Value expressions and reusable calculations

- Evaluate caller-supplied expressions over empty values, booleans, integers, dates, timestamps, amounts, balances containing several commodities, strings, regular-expression patterns, and ordered sequences. Return the calculated value for a standalone expression and allow expression results to supply journal amounts, predicates, report amounts, report totals, sorting, and formatted content.

- Apply arithmetic, comparisons, regular-expression matching, logical negation, conjunction, disjunction, and conditional selection to their operands. Expression addition of amounts with different commodities produces a balance retaining each commodity separately. Arithmetic multiplication and division bind more tightly than addition and subtraction; arithmetic binds more tightly than comparisons, and comparisons bind more tightly than conjunction, which binds more tightly than disjunction. Explicit grouping overrides this precedence. An unselected conditional branch has no observable effect. When the left operand is false for conjunction or true for disjunction, the right operand has no observable effect.

- Treat empty values, false booleans, zero integers, and empty strings as false in predicates, and true booleans, nonzero integers, nonempty strings, and valid dates and timestamps as true. A sequence is true exactly when at least one member is true. Caller-created commodity amounts and their ordinary arithmetic results use zero at their reporting precision for truth tests, with caller-selected full-precision quantities using exact zero instead; a balance is true when at least one of its commodity quantities is true. Refuse a pattern used directly as a truth value as an evaluation failure.

- Allow named values, reusable caller-defined calculations, anonymous calculations, and ordered expression sequences whose result is the final expression's value. An assignment in a repeatedly evaluated report expression retains its value for that expression's later postings without sharing that assignment with a different report expression. Before its first assignment, a self-referenced report value is empty; minimum and maximum with one empty operand return the other operand.

- Expose a posting's account, payee, date, and amount to expression calculations. Account lookups distinguish an account's own balance from its balance including descendants. A standalone account lookup with no match produces a false value; an absent account requested from a posting calculation causes an evaluation failure. A transaction-wide condition can require either some or all of its postings to satisfy a caller-supplied predicate.

- Regular-expression extraction returns the matched text when the pattern has no capture groups, or an ordered sequence containing the full match followed by captures in their textual order when groups are present. Unmatched optional groups contribute empty strings, and a pattern that does not match produces a false result. Sequence positions count from zero; access outside the sequence produces an empty value. Access at position zero to a non-sequence returns that value unchanged. Permit callers to distinguish sequences from other values.

- Refuse malformed expressions, unresolved names used as calculations, incompatible operand types, and invalid pattern expressions as expression failures. Standalone failures identify the failed expression; a report calculation failure may instead identify the unresolved calculation name in a posting context.

- Provide explicit value conversions. Booleans convert numerically to one or zero; an empty value converts to numerical zero or an empty string. Integers convert to commodityless amounts, integers and amounts convert to balances, and a balance converts to a single amount only when empty or containing one commodity, yielding zero when empty. Numerical amount-to-integer conversion rounds to the nearest integer, choosing the even integer at an exact halfway case. Interpret integer text made of decimal digits with an optional leading minus sign, and parse textual amounts, dates, timestamps, and patterns using their respective input conventions. A date becomes a timestamp at midnight; a timestamp becomes its calendar date. Converting to a sequence leaves an existing sequence unchanged, makes an empty sequence from an empty value, and otherwise makes a single-element sequence. Convert each supported expression value type to its textual representation. Boolean conversion uses the same truth rules as predicates. Refuse conversions outside these supported cases or text that cannot be interpreted as the requested type as evaluation failures.

- Allow string concatenation, repetition by a nonnegative integer, lexical string comparisons, and trimming of leading and trailing spacing. Expose the effective reporting settings to calculations, including whether a selected setting is enabled and its supplied value.

### FP-05: Transaction details and metadata

- Preserve transaction codes, transaction notes, posting-specific notes, and primary and auxiliary dates as accessible accounting information. A posting's reportable notes include its own notes and its transaction's notes. A posting may override its transaction's dates; otherwise it inherits them. Reporting uses primary dates by default, with an explicit auxiliary-date selection using available auxiliary dates and falling back to primary dates where absent.

- Support uncleared, pending, and cleared states, with uncleared as the default. A transaction state supplies the state of its postings unless a posting supplies its own state.

- Associate valueless tags, textual tag values, and expression-valued typed metadata with transactions and individual postings, exposing them for querying, reporting, and calculations. Posting metadata overrides transaction metadata with the same name, while other transaction metadata remains accessible from its postings. A missing metadata value is empty, while a presence query distinguishes a missing tag from a valueless tag. Refuse malformed typed metadata expressions as expression failures.

- Apply tags and optional values to a scoped block of transactions, with nested blocks retaining the applicable outer tags. End a block's contribution when that block closes.

- A posting-specific payee supplied as metadata replaces its transaction payee for posting reports, payee inventories, and payee grouping.

### FP-06: Double-entry balancing and reconciliation

- Require the real postings of a transaction to balance at the applicable commodity precision, accounting for commodity costs and exchanges. Infer exactly one omitted amount within a balancing group from the other postings, including separate balancing quantities for different commodities. Refuse an unmatched nonzero balance or more than one unresolved omitted amount in a group as an accounting-balance failure.

- Allow unbalanced virtual postings without requiring their amounts to sum to zero. Require balanced virtual postings to balance at the applicable commodity precision separately from real postings; an amount omitted from either balancing group is inferred only from that group's amounts. A nonzero unresolved group is refused as an accounting-balance failure.

- Use an explicitly designated default balancing account to supply the balancing posting for a transaction that supplies only one posting.

- Verify a supplied account-balance assertion against the balance after that posting, considering that account's own postings rather than descendants. A commodity-qualified assertion checks that commodity; an assertion of zero without a commodity checks that the account is empty across commodities. A discrepancy causes a balance-assertion failure; an explicit request to disable balance assertions permits the journal without that refusal.

- For assertions and balance assignments on ordinary real postings in journals containing real postings only, consider preceding journal entries no later than the posting's primary date, together with preceding postings in the same transaction. Selecting file-order checking instead includes all preceding entries regardless of date. Entries later in the journal do not contribute to an earlier assertion or assignment.

- When an account posting specifies a target balance and omits its amount, infer the adjustment needed to reach that balance. Permit the transaction's other balancing amount to be omitted, and refuse the resulting transaction if the required adjustment conflicts with its other specified amounts.

- Accept a posting cost as either a per-unit price or a total transaction cost, using the quantity's corresponding total cost when balancing the transaction. A posting cost in the same commodity as its amount is refused as an invalid cost. A two-posting exchange of unannotated quantities in different commodities can balance without an explicit rate when their signs are opposite, using the rate implied by those quantities. For explicit per-unit prices supplied with fractional digits, also accept a transaction that balances when each posting's total cost is rounded separately to the fractional precision supplied for its per-unit price, using the same rounding as a requested decimal place.

### FP-07: Declarations, normalization, and journal checks

- Declare accounts, including nested descendant declarations, commodities, payees, and metadata tags for subsequent journal use. Resolve declared account and commodity aliases to their canonical identities; account aliases can be disabled. An alias for the complete account name takes precedence over an alias for a hierarchy component. Ordinary expansion replaces an alias in the first hierarchy component once; recursive expansion permits aliases in further components and repeated expansion. For recursive component aliases, an account name that already contains that alias's canonical account prefix is not expanded by that alias again. A recursive alias cycle is refused as an alias-resolution failure.

- Apply a scoped account prefix to subsequent postings and stop applying it when the scope ends.

- Replace a payee with a declared canonical payee when its alias pattern matches, or when its supplied transaction identifier has a declared payee mapping. A declared account's payee patterns replace a posting account designated for unclassified activity with that declared account when the payee matches; other posting accounts are retained.

- With declaration-warning checking selected, undeclared accounts, commodities, and tags produce warnings while valid accounting data remains reportable. With declaration-error checking selected, the same condition is refused as an undeclared-item failure. Payee checking is added only when explicitly requested, and commodity-only checking applies the selected warning or refusal solely to undeclared commodities.

- Evaluate a standalone journal condition against the accounting activity preceding that condition, account conditions on postings to that account, and tag conditions on uses that supply a tag value. A false warning condition produces a warning and permits valid data; a false assertion condition causes a journal-validation failure. Valueless tags do not invoke tag-value conditions.

- Make declared account notes and metadata accessible to account calculations. A descendant inherits a parent's account metadata unless it supplies its own value for the same tag.

- Recognize metadata used for posting-specific payees, import identities, custom valuations, and transaction fingerprints without requiring separate tag declarations. Automated accounts resolved through account-name substitutions do not require separate account declarations; fixed literal account names in automated templates remain subject to declaration checking. With declaration checking selected, an ordinary literal posting amount with more fractional digits than its commodity's fixed declared precision produces the selected warning or refusal, even when the commodity is declared.

### FP-08: Time keeping

- Turn paired timelog check-ins and check-outs into account activity equal to their elapsed duration in seconds, including intervals crossing dates, subject to explicitly requested billing rounding. Anchor unsplit activity at its check-in timestamp and each daily segment at its own starting timestamp. Retain the supplied account, description, and notes, and allow multiple accounts to have active check-ins concurrently.

- With multiple check-ins active, allow a check-out to select an active account explicitly and refuse an explicitly supplied nonmatching account as a timelog-input failure. A check-out with no active check-in or a timestamp before its check-in is refused as a timelog-input failure. Refuse another check-in to an already active account as a timelog-input failure.

- Allow durations to be split for reporting at day boundaries. When billing increments are requested, round each positive recorded duration upward to a multiple of the caller's specified number of minutes. When splitting at day boundaries and billing rounding are both selected, round each daily segment separately.

- A check-out marked as completed produces cleared time activity; other check-outs produce uncleared activity. Expose recorded check-in and check-out timestamps for time-based reporting and calculations.

- For a check-in without a supplied check-out, report elapsed activity up to the reporting time when the check-in is not in the future. A future check-in contributes no elapsed activity.

### FP-09: Automated postings

- Apply a previously declared automated transaction to each ordinary posting that matches its predicate, adding the rule's postings to that posting's transaction. Nonmatching postings do not trigger that rule. Each matched rule's generated real postings and balanced virtual postings must balance independently in their respective groups; an unresolved imbalance is refused as an accounting-balance failure.

- In an automated posting, interpret a commodityless amount as a multiplier of the matched posting's amount, retaining its commodity and price information so its cost scales proportionally. Permit amount expressions and generated account names to use the matched posting's accounting details and the account balances established by preceding transactions. An automated posting without a specified amount is refused as an invalid automated transaction.

- Apply an automated transaction's notes and metadata to each matched posting, and carry an automated posting's notes and metadata to its generated posting. An explicitly supplied cleared or pending template state applies when the containing transaction is uncleared; a cleared or pending containing transaction instead supplies the generated posting's state.

- Allow unique names for automated transactions and enable, disable, or delete named rules through name-pattern selection. Disabled rules do not affect subsequent transactions until re-enabled; deleted rules cannot be re-enabled. Refuse a duplicate name belonging to an existing rule, including a disabled rule, as an invalid declaration, and warn when a control pattern matches no rule.

### FP-10: Report queries and selection

- Select accounting postings by account, payee, transaction code, note, commodity, tag presence, and tag value, using patterns or value-expression predicates. Combine conditions with conjunction, disjunction, negation, and explicit grouping. Negation binds more tightly than conjunction, which binds more tightly than disjunction. A valid condition with no matches yields no matching activity; malformed conditions are refused as query failures.

- Limit calculations to postings on or after a selected beginning and before a selected ending, including time-of-day boundaries for timestamped activity. Allow reporting periods and the reporting date to supply date limits, and allow a current-only selection that omits activity after the reporting date.

- Distinguish calculation filtering from display filtering: a calculation filter excludes activity from totals, whereas a display filter hides rows while retaining that activity's contribution to running totals.

- Select cleared postings, pending postings, or not-yet-cleared postings; the last category includes both pending and uncleared states. A real-only selection omits virtual postings while retaining real automated postings. An actual-only selection omits automated postings while retaining manually entered virtual postings.

- Permit selection of the other postings in transactions containing a match, or all postings in those transactions including the matching side.

### FP-11: Account balances and posting registers

- Report the balances of selected accounts and aggregate descendant activity into parent totals, retaining a separate amount for each commodity. Offer a grand total, with caller control to suppress it, and omit zero accounts by default while allowing them to be included.

- Provide hierarchical and flat balance views, using the hierarchical view by default, caller-selected account depth, and whole-report or predicate-selected account collapsing. In a flat view, an account with displayed descendants shows its own activity; an account whose descendants are all hidden shows their accumulated balance as well. Collapsing an account replaces its displayed descendants with their combined total.

- Produce a posting register showing the selected activity's dates, payees, accounts, amounts, and running balances. Posting reports and exports preserve journal order when no sorting is requested. Permit caller-supplied ascending or descending expression sorting, ordered comparisons of several sort keys, sorting within transactions, and transaction-level sorting without separating the postings of a transaction. When transaction-level and within-transaction sorting are both requested, apply both sort orders at their respective scopes.

- A cleared-account report distinguishes total balances from cleared balances and identifies each account's most recent cleared posting date. An account without cleared activity has no most recent cleared date.

- Allow report amounts and totals to be replaced by caller-supplied expressions, amounts to be inverted, and positive and negative activity to be presented separately as debits and credits.

- Accumulate unrounded calculated amounts by default, independently of their printed precision. When per-posting rounding is requested, round each calculated amount to its commodity's display precision before summing, so that totals reflect the sum of those rounded amounts.

### FP-12: Price history and commodity valuation

- Accept dated or timestamped commodity prices from journals and a caller-selected price-history file, and record prices implied by ordinary commodity exchanges. A price whose date is omitted uses the reporting time. An exchange marked not to establish a market price still supplies its transaction cost without adding that price to history.

- Value a quantity in an explicitly requested target commodity using the latest applicable known price no later than the valuation time. When alternative conversion routes exist and one has a strictly more recent oldest participating price than every other route, use that route. Support inverse prices and conversion through a shared intermediary when no direct price exists. If the required conversion cannot be determined, retain the original commodity amount in reports instead of inventing a rate.

- Leave quantities in their original commodities by default. For market-valued balance reports, use the reporting date; for market-valued registers, use posting dates and include changes needed to reconcile holdings to their later valuation. Between successive postings, show a revaluation at each intervening price date that changes the holdings' value, and reconcile the final holdings at the reporting date. Permit historical-only valuation, hiding revaluation rows while retaining their contribution to the displayed running valuation, and displaying revaluation rows alone with their market-valued running totals.

- When an ordered list of target commodities is supplied, leave holdings already in that list unchanged and convert other holdings to the first target for which a conversion is available. A source-specific conversion request affects only that source commodity. Without an explicit target, market valuation leaves commodities used as transaction purchase currencies unconverted.

- Allow caller-supplied valuation expressions for individual postings, accounts, and commodities, and defaults for accounts, commodities, and all valuations. Prefer posting-specific valuation over account valuation, account valuation over commodity valuation, and commodity valuation over the general default; an explicit account or commodity valuation supersedes the corresponding default. A custom valuation receives the source commodity, valuation time, and requested target commodity or its absence, and supplies the per-unit price used to value the quantity; an explicitly returned price is used even if its commodity differs from the requested target. An amount-valued typed posting metadata expression instead supplies the already calculated total value of that posting; a textual posting valuation price is per unit.

- Report price histories, optionally selecting only each commodity's latest price, and permit price-history output to be read back as native price records. Permit inverse price records to be included explicitly and produce a Graphviz description of the known commodity pricing relationships. Refuse malformed price records and a price relating a commodity to itself as price-input failures.

- When quote refresh is requested, obtain missing or stale prices from a caller-supplied local quote provider and retain successful quotes in the selected price-history file. A quote is stale when its age relative to the requested valuation time reaches the selected freshness interval, whose default is twenty-four hours. Commodities explicitly excluded from quotation are not refreshed.

- A quote provider that exits unsuccessfully or returns no output produces a warning, while previously available price history remains usable for valuation.

### FP-13: Lots, cost basis, and investment gains

- Accept explicit lot prices, dates, and notes. Distinguish lots by the annotations selected for reporting, and permit reporting holdings either with those distinctions or combined by commodity.

- Use quantity and acquisition price to determine lot cost basis, and recognize the difference between that basis and disposal proceeds as capital gain or loss. Support exchanging two commodities valued in a common base currency and express the gain or loss in that common currency. A transaction without the necessary balancing gain or loss is refused as an accounting-balance failure. A disposal’s reported cost is its signed acquisition basis, and its reported gain is allocated proceeds less the positive basis consumed, positive for profit and opposite in sign to the balancing gain or loss posting.

- With automatic lot matching enabled, match an unannotated negative commodity quantity against available positive lots of that commodity in the same account, using either oldest-first or newest-first acquisition ordering. Use an explicit lot date when supplied and otherwise the lot's earliest acquisition transaction date. Holdings come from preceding journal transactions, with earlier disposals in the same transaction reducing the available holdings for later disposals. Explicitly annotated disposals retain their supplied lot identity, and matching is disabled by default.

- Split a disposal that spans multiple available lots across those lots, allocating its total proceeds proportionately to the quantities consumed. Keep a quantity exceeding the available lots as an unmatched disposal rather than consuming nonexistent holdings. Unmatched excess carries its sale price as basis and has no matched gain. Refuse an unsupported matching policy as an invalid option value.

- Permit oldest-first and newest-first lot display independently of disposal policy. Offer a combined lot price weighted by each lot's held quantity. A fixated lot price determines that lot's valuation even when market history changes.

- Report cost basis, market value, and unrealized gain or loss. By default measure gain against acquisition cost; when a gain-baseline date is selected, value older acquisitions at that date and retain acquisition cost for newer ones. An open-position profit-or-loss report shows each actual lot posting's unrealized gain or loss at the reporting date without adding revaluation postings.

- Allow a scoped fixed commodity price to apply to the lot quantities within that scope; quantities outside the scope retain their ordinary price treatment.

### FP-14: Grouped and summarized reports

- Summarize selected posting amounts by reporting interval, payee, day of week, or a caller-supplied grouping expression. Report subtotals attributable to each group, with an option for cumulative totals across intervals and an option for one subtotal over all selected activity. Interval subtotal rows in a single register share its running balance. Separately headed expression groups start a new running balance unless cumulative grouping is selected; cumulative grouping changes the running total, not the individual group subtotal.

- Produce running averages of selected posting amounts and each amount's deviation from its running average. In a balance report, offer each displayed descendant's proportion of its parent total as a percentage.

- Pivot account activity by a selected metadata value, either retaining the original account hierarchy beneath that value or replacing it with the metadata-based grouping.

- Permit registers to collapse a transaction's postings into summarized activity and to limit displayed activity to caller-selected first or last portions. Positive first and last limits count transactions and retain all selected postings of the chosen transactions.

### FP-15: Report customization and accounting data export

- Render reports using caller-supplied templates containing literal text, accounting information, and calculated expression results. Support separate report-specific templates, caller-selected date rendering, alignment, field widths, truncation, and conditional color or bold emphasis. Truncating nonempty ASCII text to a smaller positive character width returns nonempty text no longer than that width. Refuse malformed templates as formatting failures.

- Export the complete transactions containing selected postings as native journal text that can be read again, preserving their accounting meaning. Permit explicit materialization of inferred amounts and inclusion of automated postings. Ordinary native exports omit automated postings unless their inclusion is requested. For transactions read from a source file that remains available, permit original transaction text to be requested instead of normalized text.

- Produce opening-balance transactions from selected account balances, offset by an equity account, so those balances can be carried into a new journal. Retain the commodities and quantities being carried forward.

- Export selected accounting activity as CSV, XML, or Emacs Lisp data while preserving the relevant dates, payees, accounts, amounts, and commodities. For CSV text containing embedded quotation marks, support caller-selected RFC 4180 (October 2005) quoting through a report template. XML output additionally distinguishes transaction membership, posting states, virtual activity, metadata, and selected lot annotations. Permit date-and-amount or date-and-total data for plotting.

- Direct report output to the caller's selected writable output file or available pager, and allow direct output without a pager. When an output file and pager are both selected, the output file takes precedence.

- Produce anonymized reports that replace identifying account and payee names while retaining the reported activity, dates, states, numerical quantities, and commodity distinctions. Each source commodity has a consistent label within a report. Replace each account consistently and preserve distinctions between separate accounts and between different source payees. Payee replacement is consistent within a transaction.

- Generate opaque, implementation-local chained transaction fingerprints and accept them on a subsequent read by the same implementation to verify transaction integrity; unchanged fingerprinted transactions remain readable. Verification depends on the preceding transaction history: covered amount changes, transaction reordering, and splicing a fingerprinted suffix onto a different covered predecessor history cause an integrity-verification failure when the retained fingerprints no longer match. Fingerprint selection does not prescribe a cryptographic primitive, a canonical transaction byte representation, or equal digests across implementations.

- Permit a tabular posting report whose columns are caller-selected accounting values or calculated expressions in caller-selected order, with an optional condition selecting which postings contribute rows.

### FP-16: Journal inventories and statistics

- List the distinct accounts, payees, commodities, and tags represented by selected journal activity. Include declared but unused accounts unless the account-name or depth selection excludes them; posting-specific filters do not remove an otherwise selected declared account.

- Offer occurrence counts for listed accounts, payees, commodities, and tags, counting matching postings, and allow tag inventories to expose their associated values. Commodity occurrence counts apply to ordinary inventories without retained lot-price annotations; a commodity appearing as both an amount's lot price and its posting cost counts once for that posting.

- Summarize matching activity with its date range and inclusive count of calendar dates from earliest through latest selected posting, distinct-account count, posting count, uncleared-posting count, and recency relative to the reporting date. Distinguish postings in the last seven days, the last thirty days, and the current calendar month. The seven- and thirty-day windows include the reporting date and the date exactly seven or thirty calendar days earlier. These windows and the current-month count exclude future postings. When a non-future posting exists, days since the last posting is measured from the most recent such posting.

### FP-17: Budgeting and forecasting

- Accept periodic transaction definitions whose amounts and accounts recur according to a reporting period. These definitions contribute no actual activity to an ordinary report; budgeting and forecasting explicitly use their scheduled occurrences.

- Compare actual activity with scheduled budget amounts over the selected dates. A budget report exposes actual amounts, budgeted amounts, their difference, and the proportion of a nonzero budget consumed. Balance views of budgeted accounts show actual activity minus scheduled budget. Permit reports restricted to budgeted accounts, reports including both budgeted and unbudgeted activity, and reports containing only unbudgeted activity; activity in a descendant can use its ancestor's budget category.

- Forecast future activity from periodic definitions starting with the applicable current period, together with actual activity unless forecast-only output is requested. Generate occurrences according to each definition's frequency and bounded dates. Without explicit sorting, registers accumulate actual activity in journal order before scheduled activity; scheduled activity follows occurrence dates, retaining posting order within a definition's occurrence. Permit a date condition to bound balance forecasts and a date or running-total condition to bound register forecasts.

- Stop extending a forecast schedule once its continuation condition fails. For a running-total continuation condition, the combined contribution of selected scheduled postings sharing an occurrence date determines whether forecasting continues; an individual posting failing the condition is omitted from displayed forecast activity. By default omit occurrences more than 1,825 days beyond the reporting date; a caller-selected horizon replaces this bound using 365 days per requested year. Refuse an unrecognizable periodic schedule as an invalid period.

### FP-18: CSV transaction conversion

- Convert a caller-supplied CSV file with a descriptive header into balanced native transactions, preserving CSV record order. Recognize dates, posting dates, payees or descriptions, transaction codes, signed amounts or separate debit and credit amounts, costs, totals, and notes. Signed amounts and credits retain their signs, while a positive debit becomes negative and an already negative debit remains negative. At most one amount, credit, or debit column may have a nonempty value in a record; conflicting values cause a conversion-input failure. Costs supply total posting costs, and totals specify target balances on the balancing account. Generated postings are cleared. A commodityless imported amount uses the declared default commodity when one exists; a cost in the same commodity as its amount is ignored as redundant. Respect the caller's input date convention and delimiter selection; refuse uninterpretable required dates or amounts as conversion-input failures identifying the affected record.

- Preserve columns not recognized as accounting information as transaction metadata. Permit a caller-selected balancing account and amount inversion, and use an unknown category when no account classification is supplied or determined. Place the imported signed amount, after requested inversion, and its nonredundant total cost on the classified or unknown category posting. The balancing account receives the offsetting amount and any imported target balance.

- Apply supplied payee normalization and declared payee-to-account mappings during conversion. When historical account matching is requested and an earlier journal transaction has the same payee, reuse its corresponding account classification.

- With import provenance requested, attach the original CSV record, the current local date as its import date, and a record identifier distinguishing different original record texts to the generated transaction. Omit a converted record when the supplied existing journal already contains its record identifier, permitting repeated imports without re-emitting those transactions.

### FP-19: Transaction drafting from journal history

- Generate native transaction text from a caller's payee description, optional draft date, account selections, and amounts. When the journal's historical transactions share the supplied payee, use the last transaction in journal order as the template; a literal payee fragment contained in the sole historical transaction's payee also selects that transaction. Retain the selected template's accounts and amounts when no replacement postings are supplied, and use caller-supplied replacements and an inferable balancing amount when postings are supplied.

- Resolve abbreviated account selections against the historical template's accounts and permit explicit source and destination selections. When no historical template matches, allow drafting from sufficiently specified accounts and amounts, using the declared default commodity when a commodity cannot otherwise be determined.

- Return the drafted transaction without appending it to the input journal. When drafting arguments are supplied, refuse a draft without a payee, or with neither supplied postings nor a matching historical transaction, as a transaction-drafting failure.

- Default the draft date to the reporting date and mark its postings uncleared. Copy a historical template's code, notes, and metadata unless the caller replaces the code or notes, but omit its import identity so that the draft represents a new transaction.

### FP-20: Python accounting access and extensions

- Provide Python access to journals read from files or supplied text, allowing traversal of transactions, their postings, associated accounts, commodities, dates, states, notes, and metadata. Traversal follows journal transaction and posting order. Invalid journal input is refused as a journal-reading failure. Reading a replacement journal or closing and reopening journals allows subsequent work with the new journal's contents.

- Allow Python callers to query a journal using report selection and calculation settings, obtain matching postings, and reach each posting's containing transaction. Expose report-calculated display amounts separately from the postings' original quantities, so conversion or custom amount calculations are available without replacing source amounts.

- Allow Python queries to return reporting-interval summaries with their calculated dates and amounts remaining accessible while the caller retains the result.

- Let Python callers create and calculate with commodity amounts and balances, inspect commodity identities and aliases, and supply dated commodity prices.

- Make calculations defined by embedded or explicitly imported Python available to accounting value expressions, allowing their returned values to affect journal and report calculations. An unsuccessful import or a Python calculation that raises a failure is exposed as an extension-evaluation failure.
