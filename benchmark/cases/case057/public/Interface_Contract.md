# Interface Contract

Run `./velmora` and `./velmoratool` from the product directory; both executables are available there. They are process entry points. Files and HTTP text use UTF-8.

HTTP requests address a configured listener. HTTP header names are case-insensitive; normalized names include `authorization`, `content-type`, `content-encoding`, `accept`, and `accept-encoding`. Outgoing nonempty request bodies use `Content-Length` byte counts; `Transfer-Encoding` is absent from these requests. Route paths are relative to the configured web route prefix. API query arguments are URL encoded; repeated arguments retain their separate values. API requests also used by the operator clients accept POST form arguments.

The JSON API uses `status` with `success` or `error`, and `data` for the result. Failures carry `errorType` and a nonempty diagnostic string `error`. Nonfatal annotations use arrays of nonempty diagnostic strings named `warnings` and `infos`. HTTP 200 carries successful JSON results. HTTP 400 with `bad_data` denotes malformed API input; HTTP 422 with `execution` denotes execution failure or an operation unavailable in Agent mode; HTTP 422 with `cost_limit` denotes a query cost rejection; HTTP 503 with `timeout` denotes a query deadline failure; HTTP 500 with `unavailable` denotes an unavailable API capability.

Label maps are JSON objects with string names and string values. A series metric name occupies `__name__`. Query timestamps are JSON numbers in Unix seconds. Sample values are JSON strings containing numeric text; nonfinite numbers are spelled `NaN`, `+Inf`, and `-Inf`. Status and inspection timestamps use RFC3339 text. Duration strings use number/unit components, including `ms`, `s`, `m`, `h`, and `d`. Byte-size strings carry a number and a byte unit such as `B`, `KB`, or `TB`.

Commands expose an integer exit status and separate `stdout` and `stderr` channels. Command result documents and tables are on stdout; failure diagnostics are on stderr. Diagnostic sentences carry the indicated context.

## `velmora`

### Invocation

`./velmora [<flags>]`

Flags with arguments accept `--name=<value>`. The following flags form the process interface:

| Flag | Argument |
| --- | --- |
| `--config.file` | configuration file path |
| `--storage.tsdb.path` | server database directory |
| `--storage.agent.path` | Agent database directory |
| `--web.listen-address` | listening host and port; repeatable |
| `--web.route-prefix` | route prefix |
| `--web.external-url` | public URL |
| `--web.config.file` | web security configuration path |
| `--web.console.templates` | console directory |
| `--web.console.libraries` | console library directory |
| `--scrape.discovery-reload-interval` | duration |
| `--storage.tsdb.block-reload-interval` | duration |
| `--storage.tsdb.retention.time` | duration |
| `--storage.tsdb.retention.size` | byte size |
| `--web.remote-write-receiver.accepted-protobuf-messages` | repeatable message selection: `prometheus.WriteRequest` or `io.prometheus.write.v2.Request` |
| `--storage.remote.read-sample-limit` | integer sample limit |
| `--query.lookback-delta` | duration |
| `--query.timeout` | duration |
| `--query.max-samples` | integer sample budget |
| `--web.search.max-limit` | integer search ceiling |
| `--web.max-notifications-subscribers` | integer subscriber limit |
| `--rules.alert.for-grace-period` | duration |
| `--rules.alert.for-outage-tolerance` | duration |
| `--rules.alert.resend-delay` | duration |
| `--alertmanager.notification-queue-capacity` | integer capacity |
| `--config.auto-reload-interval` | duration |
| `--log.format=json` | JSON logging selection |

Boolean switches are `--agent`, `--web.enable-lifecycle`, `--web.enable-admin-api`, `--web.enable-otlp-receiver`, `--web.enable-remote-write-receiver`, and `--config.auto-reload`.

`--enable-feature=<names>` accepts comma-separated feature names and can be repeated. Names reached through this interface are `native-histograms`, `exemplar-storage`, `metadata-wal-records`, `promql-experimental-functions`, `query-cost`, `search-api`, `zstd-scrape`, `otlp-deltatocumulative`, and `otlp-native-delta-ingestion`.

### Process outcomes

Clean graceful termination exits 0. A startup configuration rejection exits 1 or 2 and reports a diagnostic on stderr; Agent configuration rejection uses 2. A startup flag incompatible with the selected mode exits 3 and reports a diagnostic on stderr. `SIGTERM` is the graceful process control; `SIGHUP` is the configuration reload control. The database directory is the reusable storage input on a later invocation.

With JSON logging, stderr consists of newline-delimited JSON records. The fields read are `level`, whose error marker is `ERROR`, and `err`, a nonempty diagnostic on configuration rejection. A feature-list parsing rejection has a stderr line labeled `Error parsing feature list:` followed by its diagnostic.

The server database is the directory selected by `--storage.tsdb.path`. Its files are visible through the host filesystem directory and file-allocation metadata.

## `--config.file`

The path passed to `--config.file` contains a YAML mapping; JSON mappings are also accepted YAML input. The mapping has these sections:

| Key | Value shape |
| --- | --- |
| `global` | global-settings mapping |
| `scrape_configs` | sequence of scrape-job mappings |
| `scrape_config_files` | sequence of included scrape-configuration file patterns |
| `rule_files` | sequence of rule-file patterns |
| `alerting` | alert-delivery mapping |
| `storage` | storage settings mapping |
| `remote_write` | sequence of remote-destination mappings |
| `remote_read` | sequence of remote-source mappings |
| `otlp` | OTLP settings mapping |

The `global` mapping exposes `scrape_interval`, `scrape_timeout`, and `evaluation_interval` as durations; `external_labels` as a string label mapping; `sample_limit`, `label_limit`, `label_name_length_limit`, `label_value_length_limit`, and `target_limit` as integers; `body_size_limit` as a byte size; `scrape_native_histograms` as a boolean; `metric_name_validation_scheme` as a name-validation selection; `query_max_series` and `query_max_samples_read` as integers; `query_max_duration` as a duration; and `query_log_file` and `scrape_failure_log_file` as output file paths.

Included files named by `scrape_config_files` are YAML mappings with a `scrape_configs` sequence.

The `storage` mapping contains `tsdb` and `exemplars` mappings. `tsdb.out_of_order_time_window` is a duration. `tsdb.retention` contains `time` (duration), `size` (byte size), and `percentage` (number). `exemplars.max_exemplars` is an integer.

The `otlp` mapping exposes `translation_strategy` as a strategy name, `convert_histograms_to_nhcb`, `promote_all_resource_attributes`, and `promote_scope_metadata` as booleans, and `promote_resource_attributes` and `ignore_resource_attributes` as string sequences. Strategy spellings are `UnderscoreEscapingWithSuffixes`, `NoUTF8EscapingWithSuffixes`, `UnderscoreEscapingWithoutSuffixes`, and `NoTranslation`.

External-label values are strings that can contain environment-reference syntax `$<identifier>` and `${<identifier>}`, with `$$` spelling a literal dollar sign; environment variable identifiers come from the caller's process environment.

## `scrape_configs`

A `scrape_configs` entry is a YAML mapping with `job_name` (string). Its timing fields are `scrape_interval` and `scrape_timeout` (durations); transport fields are `scheme` (scheme string), `metrics_path` (HTTP path), and `params` (mapping from query argument names to string sequences).

Discovery fields `static_configs`, `file_sd_configs`, `http_sd_configs`, and `dns_sd_configs` are sequences of discovery mappings. `relabel_configs` and `metric_relabel_configs` are sequences of label-rule mappings.

Integer collection controls are `sample_limit`, `label_limit`, `label_name_length_limit`, `label_value_length_limit`, `target_limit`, and `native_histogram_bucket_limit`; `body_size_limit` is a byte-size value. Boolean controls are `honor_labels`, `honor_timestamps`, `track_timestamps_staleness`, `scrape_native_histograms`, `always_scrape_classic_histograms`, `convert_classic_histograms_to_nhcb`, and `enable_compression`.

`scrape_protocols` is a sequence of protocol names. `fallback_scrape_protocol` is one protocol name. Their spellings are `PrometheusText0.0.4`, `PrometheusText1.0.0`, `OpenMetricsText0.0.1`, `OpenMetricsText1.0.0`, and `PrometheusProto`. `metric_name_validation_scheme` is a name-validation selection, including `legacy`. Connection settings use the HTTP configuration fields. The default metrics resource path is `/metrics`.

Discovery and relabel label maps expose `job`, `instance`, `__address__`, `__scheme__`, `__metrics_path__`, `__param_` followed by a request argument name, `__scrape_interval__`, `__scrape_timeout__`, `__unix_socket__`, `__scrape_native_histograms__`, `__always_scrape_classic_histograms__`, and `__convert_classic_histograms_to_nhcb__`. Discovery metadata includes `__meta_filepath`, `__meta_dns_name`, `__meta_dns_mx_record_target`, `__meta_dns_ns_record_target`, `__meta_dns_srv_record_target`, and `__meta_dns_srv_record_port`. Temporary label names have the `__tmp_` prefix. Displaced exposed-label names use the `exported_` prefix.

## `relabel_configs`

A label-rule mapping in `relabel_configs`, `metric_relabel_configs`, `write_relabel_configs`, or `alert_relabel_configs` has the fields `source_labels` (ordered string sequence), `separator` (string), `regex` (regular-expression string), `target_label` (string), `replacement` (string with capture-reference syntax `$1` or `${1}`), `modulus` (integer), and `action` (action name). Action spellings are `replace`, `lowercase`, `uppercase`, `keep`, `drop`, `keepequal`, `dropequal`, `labelmap`, `labelkeep`, `labeldrop`, and `hashmod`.

## `static_configs`

`static_configs` is a YAML sequence of target groups. Each group has `targets` (sequence of address strings) and `labels` (string label mapping).

## `http_config`

HTTP connection mappings used by scrape jobs, HTTP discovery, Alertmanager destinations, and `--http.config.file` expose:

| Key | Fields and types |
| --- | --- |
| `basic_auth` | `username`, `password`: strings |
| `authorization` | `type`, `credentials`, `credentials_file`: strings |
| `oauth2` | `client_id`, `client_secret`, `token_url`: strings; `scopes`: string sequence |
| `tls_config` | `ca_file`, `cert_file`, `key_file`, `server_name`: strings; `insecure_skip_verify`: boolean |
| `proxy_url` | proxy URL string |
| `http_headers` | mapping from header name to a mapping whose `values` is a string sequence |

File arguments identify credential or PEM certificate/key inputs.

The outward HTTP authentication header is `Authorization`. Basic credentials use `Basic <base64-credentials>`; authorization credentials use `<type> <credential>`, including `Bearer`, the default authorization type. OAuth token requests carry form fields `grant_type=client_credentials` and `scope`; client credentials use either HTTP Basic authentication or form fields `client_id` and `client_secret`. The token response is JSON with `access_token`, `token_type`, and `expires_in`. Proxy HTTP requests use an absolute URL as their request target. Configured custom header names and values appear as HTTP headers.

## `--web.config.file`

The file selected by `--web.config.file` is a YAML mapping. `basic_auth_users` maps usernames to bcrypt password-hash strings. `tls_server_config` contains `cert_file`, `key_file`, `client_ca_file`, `client_auth_type`, and `client_allowed_sans`; file fields are PEM paths, the auth type is a string including `RequireAndVerifyClientCert`, and the SAN field is a string sequence. `http_server_config.http2` is boolean.

An unauthenticated HTTP request receives 401 and a `WWW-Authenticate` header. HTTPS exposes the configured server certificate; a TLS authentication failure is a failed TLS connection.

## `rule_files`

Paths selected by `rule_files` contain a YAML mapping with a `groups` sequence. Each group has `name` (string), `interval` and `query_offset` (durations), `labels` (string map), `limit` (integer), and `rules` (sequence).

A rule has `record` or `alert` (identity string), `expr` (PromQL string), and `labels` (string map). Alert rules also have `for` and `keep_firing_for` (durations) and `annotations` (string map). Template text can occur in alert label and annotation values.

Alert templates expose `$value`, `$labels`, `$externalLabels`, and `$externalURL`. They denote the numeric alert value, source label map, external label map, and public URL respectively. A failed field expansion is a string beginning `<error expanding template: ` with diagnostic text and a closing `>`.

Alert series use metric names `ALERTS` and `ALERTS_FOR_STATE`. Their identity fields include `alertname`; `ALERTS` also has `alertstate`, carrying `pending` or `firing`. `ALERTS_FOR_STATE` sample values are Unix seconds identifying the stored start of the pending period.

## `/api/v1/query`

### Request

GET or POST `/api/v1/query`. Arguments: `query` (PromQL string), `time` (evaluation timestamp), `lookback_delta` and `timeout` (duration strings or seconds), `limit` (integer), `max_series` and `max_samples_read` (integers), `max_query_duration` (duration), and `cost` (boolean string).

### Response data

`data` has `resultType` and `result`:

| `resultType` | `result` |
| --- | --- |
| `scalar` | `[<timestamp>, "<number>"]` |
| `string` | `[<timestamp>, "<text>"]` |
| `vector` | array of `{"metric": <labels>, "value": [<timestamp>, "<number>"]}` or `{"metric": <labels>, "histogram": [<timestamp>, <histogram>]}` |
| `matrix` | array of `{"metric": <labels>, "values": [[<timestamp>, "<number>"]], "histograms": [[<timestamp>, <histogram>]]}`; the sample-type fields present carry that series' corresponding points |

A histogram object has `count` and `sum` as numeric strings and `buckets` as arrays `[<boundary-code>, "<lower>", "<upper>", "<population>"]`. Boundary codes are 0 for exclusive lower/inclusive upper, 1 for inclusive lower/exclusive upper, 2 for both exclusive, and 3 for both inclusive. The bucket array lists nonzero populations in ascending interval order.

Cost reporting uses `data.cost.estimated` and `data.cost.actual` objects, with numeric `seriesTouched` and `samplesRead` fields; `actual.peakSamples` is the reported peak sample quantity. `seriesTouched` identifies series consumption, and `samplesRead` identifies sample consumption. Query annotations use the shared `warnings` and `infos` fields.

A duration-expiry failure uses either HTTP 503 with `errorType: "timeout"` or HTTP 422 with `errorType: "execution"`; both carry the error envelope and a diagnostic.

## `/api/v1/query_range`

GET or POST `/api/v1/query_range` accepts `query` (PromQL), `start` and `end` (timestamps), `step` (seconds or duration), `timeout` (duration), `limit` (integer), and query-cost arguments `max_series`, `max_samples_read`, `max_query_duration`, and `cost`.

The JSON `data` has `resultType: "matrix"` and `result` as a series array. Each series has `metric` (string label map) and its `values` float-point array and/or `histograms` histogram-point array. Points use the query timestamp, numeric-string and histogram-object forms of the instant query API. Cost reporting is carried by `data.cost`, with `estimated` and `actual`, numeric `seriesTouched` and `samplesRead`, and numeric `actual.peakSamples`.

## `/api/v1/query_cost`

GET `/api/v1/query_cost` accepts `query`, `time`, and `timeout`, with the corresponding query argument types. The request can also contain `max_series` and `max_samples_read`.

Successful JSON `data` is `{"estimate": {"seriesTouched": <number>, "samplesRead": <number>}}`. These fields carry the reported series and sample quantities.

Endpoint absence returns HTTP 404. Agent-mode refusal uses HTTP 422 with `errorType: "execution"`.

## `/api/v1/query_range_cost`

GET `/api/v1/query_range_cost` accepts `query`, `start`, `end`, and `step`, and `timeout`, with the corresponding query argument types. The request can also contain `max_series` and `max_samples_read`.

Successful JSON `data` is `{"estimate": {"seriesTouched": <number>, "samplesRead": <number>}}`. These fields carry the reported series and sample quantities.

## `/api/v1/series`

GET or POST `/api/v1/series` accepts repeated `match[]` selector strings and `start` and `end` timestamps. Successful JSON `data` is an array of series label maps.

## `/api/v1/labels`

GET `/api/v1/labels` accepts repeated `match[]` selector strings, `start` and `end` timestamps, and `limit` (integer). Successful JSON `data` is an array of label-name strings.

## `/api/v1/label/:name/values`

GET or POST `/api/v1/label/<name>/values` accepts a label name as a path component, repeated `match[]` selector strings, `start` and `end` timestamps, and `limit` (integer). Successful JSON `data` is an array of label-value strings.

## `/api/v1/search/metric_names`

GET `/api/v1/search/metric_names` accepts repeated `match[]` selector strings and `search[]` search strings; `sort_by`, `sort_dir`, and `fuzz_alg` (selection strings); `fuzz_threshold` (number); `case_sensitive` (boolean string); `start` and `end` (timestamps); and `limit` (integer). Lexicographic ordering is selected by `sort_by=alpha`; descending direction is `sort_dir=dsc`. The substring-only matching selection is `fuzz_alg=jarowinkler` at `fuzz_threshold=0`.

HTTP 200 carries newline-delimited JSON. Batch records contain `results`, an array of objects with `name` (the matching name string). The final record contains `status: "success"` and `has_more` (boolean indicating truncation). Batch or final records can contain `warnings`, an array of nonempty diagnostic strings. Validation and availability failures use the JSON API error envelope.

## `/api/v1/search/label_names`

GET `/api/v1/search/label_names` accepts repeated `match[]` selector strings and `search[]` search strings; `sort_by`, `sort_dir`, and `fuzz_alg` (selection strings); `fuzz_threshold` (number); `case_sensitive` (boolean string); `start` and `end` (timestamps); and `limit` (integer). Lexicographic ordering is selected by `sort_by=alpha`; descending direction is `sort_dir=dsc`. The substring-only matching selection is `fuzz_alg=jarowinkler` at `fuzz_threshold=0`.

HTTP 200 carries newline-delimited JSON. Batch records contain `results`, an array of objects with `name` (the matching name string). The final record contains `status: "success"` and `has_more` (boolean indicating truncation). Batch or final records can contain `warnings`, an array of nonempty diagnostic strings. Validation and availability failures use the JSON API error envelope.

## `/api/v1/search/label_values`

GET `/api/v1/search/label_values` accepts repeated `match[]` selector strings and `search[]` search strings; `sort_by`, `sort_dir`, and `fuzz_alg` (selection strings); `fuzz_threshold` (number); `case_sensitive` (boolean string); `start` and `end` (timestamps); and `limit` (integer). `label` is the requested label-name string. Lexicographic ordering is selected by `sort_by=alpha`; descending direction is `sort_dir=dsc`. The substring-only matching selection is `fuzz_alg=jarowinkler` at `fuzz_threshold=0`.

HTTP 200 carries newline-delimited JSON. Batch records contain `results`, an array of objects with `value` (the matching label value string). The final record contains `status: "success"` and `has_more` (boolean indicating truncation). Batch or final records can contain `warnings`, an array of nonempty diagnostic strings. Validation and availability failures use the JSON API error envelope.

## `/api/v1/query_exemplars`

GET `/api/v1/query_exemplars` accepts `query` (selector expression), `start`, and `end` (timestamps). Successful JSON `data` is an array of objects with `seriesLabels` (series label map) and `exemplars` (array). An exemplar has `labels` (string map), `value` (numeric string), and `timestamp` (Unix-seconds number). An empty result can be represented by an empty array or null.

## `/api/v1/targets`

GET `/api/v1/targets` accepts `state` (selection string including `active`, `dropped`, or `any`) and `scrapePool` (job-name string).

Successful JSON `data` has `activeTargets` and `droppedTargets` arrays. An active-target object exposes `discoveredLabels` (discovery label map), `labels` (final target label map), `scrapePool` (configured job identity), `scrapeUrl` (target URL), `lastScrape` (RFC3339 timestamp), `lastScrapeDuration` (number of seconds), `health` (state string, including `up` and `down`), `lastError` (diagnostic string, empty for a successful scrape), `scrapeInterval`, and `scrapeTimeout` (duration strings). A dropped-target object exposes `discoveredLabels`.

## `/api/v1/scrape_pools`

GET `/api/v1/scrape_pools` returns JSON `data` with `scrapePools`, an array of scrape-job names.

## `/api/v1/targets/relabel_steps`

GET `/api/v1/targets/relabel_steps` accepts `scrapePool` (job name) and `labels` (a JSON-encoded string label map). Successful JSON `data.steps` is an array of objects with `output` (label map), `keep` (boolean retention decision), and `rule` (label-rule mapping). The `rule` fields read are `target_label` and `action`. Each entry associates a rule with its output labels and retention decision.

## `/api/v1/rules`

GET `/api/v1/rules` returns JSON `data.groups`, a group array. Group objects expose `name` (identity), `file` (source path), `interval` (number of seconds), `lastEvaluation` (RFC3339 timestamp), and `rules` (rule array).

A rule object exposes `name` (rule identity), `type` (rule kind, including `recording`), `query` (PromQL string), `labels` (string map), `health` (`ok` or `err`), `lastError` (diagnostic text), and `lastEvaluation` (RFC3339 timestamp). An alerting rule also exposes `state` (`inactive`, `pending`, or `firing`) and `alerts` (array).

An alert instance exposes `labels` and `annotations` as string maps, `value` as a numeric string, `state` as a state string, and `activeAt` as an RFC3339 timestamp identifying its activation time.

## `/api/v1/alerts`

GET `/api/v1/alerts` returns JSON `data.alerts`, an array of alert-instance objects whose `labels` field is a string map.

## `/api/v1/metadata`

GET `/api/v1/metadata` accepts `metric` (metric-family name). JSON `data` maps metric-family names to arrays of metadata objects with string fields `type`, `help`, and `unit`, denoting the declared metric type, help description, and unit.

## `/api/v1/targets/metadata`

GET `/api/v1/targets/metadata` accepts `metric` (metric-family name) and `match_target` (target selector). JSON `data` is an array of objects with `target` (target label map), `type`, `help`, and `unit` (strings describing the declaration).

## `/api/v1/alertmanagers`

GET `/api/v1/alertmanagers` returns JSON `data` with `activeAlertmanagers` and `droppedAlertmanagers` arrays. Each entry has `url`, the destination URL string.

## `/api/v1/status/config`

GET `/api/v1/status/config` returns JSON `data.yaml`, a string containing the accepted configuration as YAML. The parsed mapping exposes the configuration field shapes. Global scrape and evaluation timings and each scrape job's inherited timing and input and target limits are represented by their effective values. Each file-discovery entry exposes its effective `refresh_interval` as duration text. Credential fields remain string-valued fields in this representation.

## `/api/v1/status/flags`

GET `/api/v1/status/flags` returns JSON `data` as a mapping from flag names without the leading `--` to string representations of effective settings. The keys read are `config.auto-reload`, `config.auto-reload-interval`, `query.timeout`, `query.max-samples`, `web.enable-admin-api`, and `storage.remote.read-sample-limit`. Booleans are `true` or `false`; counts use decimal text and durations use duration text.

## `/api/v1/status/runtimeinfo`

GET `/api/v1/status/runtimeinfo` returns JSON `data` with `startTime` (RFC3339 process-start timestamp), `reloadConfigSuccess` (boolean configuration reload outcome), and `lastConfigTime` (RFC3339 configuration reload timestamp).

## `/api/v1/status/buildinfo`

GET `/api/v1/status/buildinfo` returns JSON `data.version`, the build-version string.

The build environment provides `/opt/offline/build-fixture.json`, a JSON object with `release_version` set to a release token string or null. A supplied token is the build-version string; null leaves the build version unspecified.

## `/api/v1/features`

GET `/api/v1/features` returns JSON `data` containing nested objects: `api` has boolean `admin`; `velmora` has booleans `agent_mode` and `server_mode`; `promql_functions` has boolean `sort_by_label`. They identify administration availability, operating mode, and the named query-function availability.

## `/api/v1/status/tsdb`

GET `/api/v1/status/tsdb` returns JSON `data` with `headStats.numSeries` (integer series count), `seriesCountByMetricName`, `labelValueCountByLabelName`, and `seriesCountByLabelValuePair`. Each of the latter fields is an array of `{"name": "<identity>", "value": <count>}` objects. The identities are respectively metric names, label names, and `<label>=<value>` strings; quantities are series counts or distinct label-value counts.

## `/api/v1/status/tsdb/blocks`

GET `/api/v1/status/tsdb/blocks` returns JSON `data.blocks`, an array of persisted-range objects, or null for an empty inventory. Each object has `ulid` (identifier string), `minTime` and `maxTime` (Unix-millisecond range endpoints), and `stats` with integer `numSamples` and `numSeries` counts. The range has an inclusive lower endpoint and an exclusive upper endpoint.

## `/api/v1/status/walreplay`

GET `/api/v1/status/walreplay` returns JSON `data` with integer fields `min`, `max`, and `current`, identifying the first, final, and current recovery segment positions.

## `/-/healthy`

GET `/-/healthy` exposes health through its HTTP status. HTTP 200 denotes successful health.

## `/-/ready`

GET `/-/ready` exposes readiness through its HTTP status. HTTP 200 denotes successful readiness; HTTP 503 denotes unavailable readiness.

## `/-/reload`

POST `/-/reload` accepts an empty body. HTTP 200 denotes an accepted reload; HTTP 500 denotes a failed reload. HTTP 403 denotes lifecycle access disabled.

## `/-/quit`

POST `/-/quit` accepts an empty body. HTTP 200 acknowledges graceful shutdown; HTTP 403 denotes lifecycle access disabled.

## `/api/v1/admin/tsdb/snapshot`

POST `/api/v1/admin/tsdb/snapshot` accepts form/query arguments and an empty body. The request accepts `skip_head` (boolean string). Success is HTTP 200 with JSON `data.name`, a nonempty single path component naming the snapshot under `<database>/snapshots/<name>`. Disabled administration returns HTTP 500 with `status: "error"`, `errorType: "unavailable"`. Agent-mode refusal uses HTTP 422 and `errorType: "execution"`.

## `/api/v1/admin/tsdb/delete_series`

POST `/api/v1/admin/tsdb/delete_series` accepts form/query arguments and an empty body. The request accepts repeated `match[]` selector strings and `start` and `end` timestamps. Success is HTTP 204. Malformed requests return HTTP 400 and `errorType: "bad_data"`. Disabled administration returns HTTP 500 with `status: "error"`, `errorType: "unavailable"`. Agent-mode refusal uses HTTP 422 and `errorType: "execution"`.

## `/api/v1/admin/tsdb/clean_tombstones`

POST `/api/v1/admin/tsdb/clean_tombstones` accepts form/query arguments and an empty body. Success is HTTP 204. Disabled administration returns HTTP 500 with `status: "error"`, `errorType: "unavailable"`. Agent-mode refusal uses HTTP 422 and `errorType: "execution"`.

## `/api/v1/notifications`

GET `/api/v1/notifications` returns JSON `data` as an array of notification objects. Each has `text` (nonempty notification identity text), `date` (RFC3339 timestamp with timezone), and `active` (boolean activation state).

## `/api/v1/notifications/live`

GET `/api/v1/notifications/live` returns HTTP 200 with `Content-Type: text/event-stream`. Complete Server-Sent Events frames have a `data` payload containing a JSON notification object with `text`, `date`, and `active`, with the notification-list field types. Blank lines terminate frames. HTTP 204 denotes subscriber-capacity refusal.

## `velmoratool`

`./velmoratool <command> [<arguments>]` is the operator executable. Successful operations exit 0. Command failures exit 1 with a nonempty stderr diagnostic. Lint findings selected as fatal exit 3. Subcommand result documents, tables, and transformed expression text are written to stdout.

## `velmoratool check config`

`velmoratool check [--query.lookback-delta=<duration>] config [--syntax-only] [--lint=<policy>] [--lint-fatal] <file>...`

Inputs are server-configuration file paths. Lint policy arguments include `none` and `too-long-scrape-interval`. A definition or required-input failure exits 1 with a stderr diagnostic containing the offending path. Advisory rule-identity lint diagnostics on stderr identify the rule. Fatal lint exits 3. Missing discovery-file warnings are stdout lines labeled `WARNING:` with a diagnostic containing the discovery path.

## `velmoratool check rules`

`velmoratool check rules [--lint=<policy>] [--lint-fatal] <file>...`

Inputs are rule-file paths. `--lint=none` is the lint-disable spelling. Invalid definitions or unreadable required inputs exit 1 with stderr diagnostics identifying the path and the marker `FAILED:`. Advisory identity-lint diagnostics identify the rule on stderr; fatal lint exits 3.

## `velmoratool check web-config`

`velmoratool check web-config <file>` reads a web configuration file. A failed check exits 1 and identifies the input path on stderr.

## `velmoratool check metrics`

`velmoratool check metrics [--extended] [--lint=none]` reads metric text from stdin.

Parse or inactive-check failures exit 1 with a nonempty stderr diagnostic. Parse diagnostics use the label `error while linting:`. Metric lint findings exit 3 and are stderr lines of the form `<metric-name> <diagnostic>`; diagnostics are explanatory text, and a unit finding includes the required base unit.

`--extended` writes a whitespace-separated stdout table headed `Metric Cardinality Percentage`. Family rows have `<metric-family> <integer-count> <percentage>%`. A final `Total <integer-count> 100%` row reports the overall count. Family percentages use two decimal places.

## `velmoratool check service-discovery`

`velmoratool check service-discovery --timeout=<duration> <config-file> <job>`

Stdout is a JSON array of target objects. Each exposes `discoveredLabels` and `labels`, both string maps; an empty final label map is the discarded-target representation. A failed job selection exits 1 with a nonempty stderr diagnostic identifying the job name.

## `velmoratool check healthy`

`velmoratool check healthy --url=<server-URL>` exposes the health check as a command exit status.

## `velmoratool check ready`

`velmoratool check ready --url=<server-URL>` exposes the readiness check as a command exit status.

## `velmoratool query instant`

`velmoratool query --format=json [--http.config.file=<path>] instant [--time=<timestamp>] <server-URL> <expression>`

Stdout is a JSON array of vector samples with `metric` and `value` fields. It contains the result itself, without the server's JSON envelope. Query sample timestamps and values use the API point formats.

## `velmoratool query range`

`velmoratool query --format=json [--http.config.file=<path>] range --start=<timestamp> --end=<timestamp> --step=<duration> <server-URL> <expression>`

Stdout is a JSON array of matrix series with `metric` and `values` fields. It contains the result itself, without the server's JSON envelope. Query sample timestamps and values use the API point formats.

## `velmoratool query series`

`velmoratool query --format=json [--http.config.file=<path>] series --start=<timestamp> --end=<timestamp> --match=<selector> <server-URL>`

Stdout is a JSON array of series label maps. It contains the result itself, without the server's JSON envelope. `--match` can be repeated.

## `velmoratool query labels`

`velmoratool query --format=json [--http.config.file=<path>] labels --start=<timestamp> --end=<timestamp> --match=<selector> <server-URL> <label-name>`

Stdout is a JSON array of label-value strings. It contains the result itself, without the server's JSON envelope. `--match` can be repeated.

## `velmoratool query analyze`

`velmoratool query analyze --server=<URL> --type=histogram --time=<timestamp> --match=<selector> [--duration=<duration>]`

The source request uses `/api/v1/query` with `query` containing a range-selector expression and `time` containing the evaluation timestamp.

Stdout includes per-series lines `- <series> (classic): <min>/<mean>/<max>/<total>` or `- <series> (native): <min>/<mean>/<max>/<total>`. The total field may be absent, in which case the maximum is also the reported total. A series is formatted as `<metric>{<label>="<value>",...}`. Min and max are integer populated-bucket counts; mean has exactly three decimal places; total is the distinct-bucket count.

Cross-series sections start with `Classic histogram series (<count> in total):` or `Native histogram series (<count> in total):`. Rows labeled `- min populated:`, `- max populated:`, and `- total:` contain `<min>/<mean>/<max>` for the respective per-series quantity, with three decimal places for the mean.

## `velmoratool debug all`

`velmoratool debug all <server-URL>` writes `debug.tar.gz` in the working directory.

## `velmoratool debug metrics`

`velmoratool debug metrics <server-URL>` retrieves monitoring metrics. Retrieval failure exits 1 with a nonempty stderr diagnostic.

## `velmoratool test rules`

`velmoratool test rules [--run=<regular-expression>] [--junit=<output-path>] <file>`

The file is a YAML mapping with `rule_files` (path sequence), `evaluation_interval` (duration), `group_eval_order` (group-name sequence), `fuzzy_compare` (boolean), and `tests` (case sequence). A case has `name` (string), `interval` (duration), `start_timestamp` (Unix timestamp or RFC3339 string), `input_series`, `promql_expr_test`, and `alert_rule_test` sequences.

An input series has `series` (metric/label-set string) and `values` (space-separated sample notation). Float tokens are numeric text; `_` denotes a missing sample; `stale` denotes a stale sample. Repetition uses `<sample>x<count>`. Native histogram tokens use `{{count:<number> sum:<number> buckets:[<populations>]}}`, with `count`, `sum`, and `buckets` fields.

An expression expectation has `expr` (PromQL), `eval_time` (duration), and `exp_samples` (array). Each sample has `labels` (metric/label-set string), and either `value` (number) or `histogram` (histogram-notation string). An alert expectation has `eval_time`, `alertname`, and `exp_alerts`; expected alert entries have `exp_labels` and `exp_annotations` string maps.

Failure exits 1 and writes stderr diagnostics identifying the affected case. Expression diagnostics have an `expr: "<expression>"` field with quoted expression text.

`--junit` writes XML containing `testcase` elements with a `name` attribute identifying the case and a `failure` child for a failed case.

## `velmoratool promql format`

`velmoratool --experimental promql format <expression>`

Stdout contains the resulting PromQL expression as text. A failed edit or parse exits 1 with a nonempty stderr diagnostic.

## `velmoratool promql label-matchers set`

`velmoratool --experimental promql label-matchers set --type=<relation> <expression> <label-name> <label-value>`

Stdout contains the resulting PromQL expression as text. Relation spellings are `=`, `!=`, `=~`, and `!~`. A failed edit or parse exits 1 with a nonempty stderr diagnostic.

## `velmoratool promql label-matchers delete`

`velmoratool --experimental promql label-matchers delete <expression> <label-name>`

Stdout contains the resulting PromQL expression as text. A failed edit or parse exits 1 with a nonempty stderr diagnostic.

## `velmoratool tsdb list`

`velmoratool tsdb list <database-directory>`

Stdout is a whitespace-separated table whose header is `BLOCK ULID MIN TIME MAX TIME DURATION NUM SAMPLES NUM CHUNKS NUM SERIES SIZE`. Each data row has eight fields: `<block-id> <minimum-ms> <maximum-ms> <duration> <sample-count> <chunk-count> <series-count> <byte-size>`. The timestamps are decimal Unix milliseconds, counts and byte size are integers, and duration is one duration token.

## `velmoratool tsdb analyze`

`velmoratool tsdb analyze [--limit=<integer>] <database-directory> <block-id>`

Stdout scalar lines `Total Series: <integer>` and `Label names: <integer>` report series and distinct label-name counts. Sections titled `Highest cardinality labels:`, `Highest cardinality metric names:`, `Most common label pairs:`, and `Label pairs most involved in churning:` contain rows `<integer-quantity> <key>`. The keys are label names, metric names, or `<label>=<value>` pairs, respectively. Quantities denote distinct label-value counts, series counts by metric, series counts by pair, or pair churn quantities.

## `velmoratool tsdb dump`

`velmoratool tsdb dump [--min-time=<milliseconds>] [--max-time=<milliseconds>] [--match=<selector>] <database-directory>`

Stdout has one record per line: `{<label>="<value>",...} <sample> <timestamp-ms>`. Label values are quoted strings with backslash escapes. A float sample is numeric text. A native histogram is `{count:<number>, sum:<number>, <interval>:<population>,...}`. Each interval is `<left><lower>,<upper><right>`, where `[` or `(` indicates inclusion or exclusion of the lower bound and `]` or `)` indicates inclusion or exclusion of the upper bound. Timestamp is a signed decimal integer.

## `velmoratool tsdb dump-openmetrics`

`velmoratool tsdb dump-openmetrics [--min-time=<milliseconds>] [--max-time=<milliseconds>] [--match=<selector>] <database-directory>`

Stdout is OpenMetrics text. Float measurement lines use `<metric>{<label>="<value>",...} <number> <timestamp-seconds>`, with quoted label strings and fractional Unix seconds. The stream ends with `# EOF`.

## `velmoratool tsdb create-blocks-from openmetrics`

`velmoratool tsdb create-blocks-from openmetrics [--label=<name>=<value> ...] <input-file> <database-directory>`

The input is timestamped OpenMetrics text ending in `# EOF`; sample timestamps are Unix seconds with fractional seconds. The output is a server-readable database at the supplied directory. Its persisted range directories are `<database>/<block-id>`, using identifiers exposed by `velmoratool tsdb list`. A range directory is a transferable persisted range when placed under another database directory.

## `velmoratool tsdb create-blocks-from rules`

`velmoratool tsdb create-blocks-from rules --url=<server-URL> --start=<timestamp> --end=<timestamp> --eval-interval=<duration> --output-dir=<database-directory> <rule-file>`

The input rule file uses the rule-file YAML form. The output directory is a server-readable database. Query-source requests address `/api/v1/query_range` and carry `query`, `start`, `end`, and `step` as query-string or POST form fields. Bounds and step use seconds; responses use the query API matrix form.

## `alerting`

`alerting` is a YAML mapping with `alertmanagers` (destination sequence) and `alert_relabel_configs` (label-rule sequence). Each destination exposes `scheme`, `path_prefix` (strings), `timeout` (duration), `static_configs`, `file_sd_configs`, `http_sd_configs`, `dns_sd_configs` (discovery sequences), `relabel_configs` (label-rule sequence), and HTTP connection settings.

Notification delivery uses POST `<path_prefix>/api/v2/alerts` at the configured destination, with the empty prefix spelling `/api/v2/alerts`. The body is a JSON array of objects with `labels` and `annotations` (string maps), `startsAt` and `endsAt` (RFC3339 timestamps denoting the alert's start and end), and `generatorURL` (absolute URL string). The generator URL carries the expression in query argument `g0.expr`.

## `/api/v1/otlp/v1/metrics`

POST `/api/v1/otlp/v1/metrics` accepts `Content-Type: application/json` and the OTLP Metrics JSON protobuf mapping.

The document has `resourceMetrics` (array). A resource entry has `resource.attributes` and `scopeMetrics`. Attributes are arrays of `{"key": "<name>", "value": {"stringValue": "<value>"}}`. A scope entry has `scope` (`name`, `version`, and `attributes`), `schemaUrl` (string), and `metrics` (array). A metric has `name`, optional `unit`, and its data object named `gauge`, `sum`, `histogram`, `exponentialHistogram`, or `summary`.

A data object has `dataPoints`. Sum and histogram objects carry numeric `aggregationTemporality`; sum carries boolean `isMonotonic`. A point has decimal-string `timeUnixNano` and `startTimeUnixNano` (Unix nanoseconds) and `attributes`. Gauge and sum points use `asDouble` (number) or `asInt` (decimal string). Histogram points have `count` (decimal string), `sum` (number), `explicitBounds` (number array), and `bucketCounts` (decimal-string array). Exponential histogram points have `count`, `sum`, `scale` (integer), `zeroCount` (decimal string), and `positive` and `negative` mappings with integer `offset` and `bucketCounts`. Summary points have `count`, `sum`, and `quantileValues`, an array of objects with numeric `quantile` and `value`.

Accepted ingestion returns HTTP 200. Invalid payloads return HTTP 400 with a diagnostic body. Unsupported ingestion returns HTTP 500 with a diagnostic body. An unavailable receiver returns HTTP 404 with a diagnostic body.

Resource attribute names exchanged include `service.name`, `service.namespace`, and `service.instance.id`. Scope label names exposed in series are `otel_scope_name`, `otel_scope_version`, `otel_scope_schema_url`, and the prefix `otel_scope_` for scope attributes.

`aggregationTemporality` uses `1` for delta and `2` for cumulative. Under suffix addition, the second unit is supplied as `s` and rendered as `_seconds`; the dimensionless unit is `1` and its gauge suffix is `_ratio`. The counter suffix is `_total`. Classic histogram component suffixes are `_bucket`, `_count`, and `_sum`, with `le` as the bucket-boundary label and `+Inf` as the unbounded boundary. Summary count and sum use `_count` and `_sum`; quantile observations use the unsuffixed metric name and a `quantile` label. Suffixes follow the translated metric name.

Exponential histogram `scale` describes bucket boundaries `2^(i * 2^(-scale))` and `2^((i+1) * 2^(-scale))` at index `i`; `offset` identifies the first index. Positive intervals have exclusive lower and inclusive upper bounds; negative intervals are reflected.

## `/federate`

GET `/federate` accepts repeated `match[]` selector arguments and an `Accept` media-type header. HTTP 200 carries metric exposition, either text or length-delimited MetricFamily protobuf according to the negotiated format. Protobuf responses use `application/vnd.google.protobuf` with `encoding=delimited` and `proto` equal to the fully qualified `MetricFamily` message name declared in the pinned upstream `client_model` package's `metrics.proto` schema. Invalid requests return HTTP 400 with a nonempty diagnostic body.

## `/metrics`

GET `/metrics` returns HTTP 200 with metric text exposition. A measurement line is `<metric>{<label>="<value>",...} <numeric-value> [<timestamp>]`; the brace-delimited labels can be absent. Label strings use quoted backslash-escaped values. Lines beginning `#` carry declarations.

The named observations read are:

| Name | Meaning |
| --- | --- |
| `velmora_agent_samples_appended_total` | counter of samples appended to storage in Agent mode; `type` is `float` or `histogram`, identifying the sample kind |
| `velmora_ready` | readiness state, encoded as 1 for ready |
| `velmora_target_sync_failed_total` | target synchronization failures; `scrape_job` identifies the job |
| `velmora_sd_http_failures_total` | HTTP discovery failures |
| `velmora_rule_group_iterations_missed_total` | missed group evaluation slots |
| `velmora_rule_evaluations_total` | rule evaluations |
| `velmora_rule_evaluation_failures_total` | failed rule evaluations |
| `velmora_notifications_errors_total` | delivery errors; `alertmanager` identifies the destination URL |

The scrape observations queried as stored series are `up` (1 for scrape success, 0 for failure), `scrape_duration_seconds` (elapsed seconds), `scrape_samples_scraped` (exposed sample count), `scrape_samples_post_metric_relabeling` (post-relabel sample count), and `scrape_series_added` (newly added series count). Their series label maps include the target identity.

The Agent appended-sample counter is read directly from this endpoint without a local data query. It aggregates appends across the Agent, including generated scrape-monitoring samples; it has no per-target labels. It counts append operations, not committed or delivered samples.

Remote storage observations are `velmora_remote_storage_samples_retried_total` (outgoing float samples whose send failed recoverably, with `remote_name` identifying the configured destination), `velmora_api_remote_write_invalid_labels_samples_total` (version-1 samples discarded for invalid labels) and `velmora_remote_storage_samples_failed_total` (permanently failed outgoing float samples, with `remote_name` identifying the configured destination).

## `scrape_protocols`

An exporter is reached with HTTP GET at the configured resource path, with configured URL-encoded repeated arguments. `Accept` contains comma-separated media ranges, `version` parameters, and optional `q` quality parameters. Exposition media types are `text/plain; version=0.0.4`, `text/plain; version=1.0.0`, `application/openmetrics-text; version=0.0.1`, `application/openmetrics-text; version=1.0.0`, and `application/vnd.google.protobuf` with `encoding=delimited` and `proto` equal to the fully qualified `MetricFamily` message name declared in the pinned upstream `client_model` package's `metrics.proto` schema. `Accept-Encoding` contains coding tokens `gzip`, `zstd`, or `identity`. Response `Content-Encoding` identifies compressed payloads.

Text exposition uses measurement lines `<metric>{<label>="<value>",...} <number> [<timestamp>]`. Velmora text timestamps are decimal Unix milliseconds. OpenMetrics timestamps are decimal Unix seconds. Text declarations use `# HELP <metric> <description>`, `# TYPE <metric> <type>`, and `# UNIT <metric> <unit>`. OpenMetrics ends with `# EOF` and attaches exemplars using `# {<label>="<value>",...} <value> <timestamp-seconds>`.

Protobuf exposition is a sequence of MetricFamily messages, each preceded by its protobuf unsigned-varint byte length. MetricFamily exposes `name` = 1 (string), `type` = 3 (enum; gauge 1, histogram 4), and `metric` = 4 (repeated Metric). Metric exposes `label` = 1 (repeated LabelPair), `gauge` = 2, and `histogram` = 7. LabelPair has `name` = 1 and `value` = 2 (strings). Gauge has `value` = 1 (double).

Metric additionally exposes `timestamp_ms` = 6 (int64 Unix milliseconds), the timestamp of that Metric sample. MetricFamily `type` also accepts gauge-histogram = 5, using the Metric `histogram` field with the Histogram shape below.

The exposition Histogram fields are `sample_count` = 1 (uint64), `sample_sum` = 2 (double), `bucket` = 3 (repeated Bucket), `schema` = 5 (sint32), `zero_threshold` = 6 (double), `zero_count` = 7 (uint64), `negative_span` = 9 (repeated BucketSpan), `negative_delta` = 10 (repeated sint64), `positive_span` = 12 (repeated BucketSpan), and `positive_delta` = 13 (repeated sint64). Bucket has `cumulative_count` = 1 (uint64) and `upper_bound` = 2 (double). BucketSpan has `offset` = 1 (sint32) and `length` = 2 (uint32). A span offset is relative to the end of the preceding span; the first offset identifies the starting bucket index. Delta populations are relative to the preceding bucket population, starting from zero.

## `/consoles/`

GET `/consoles/<path>` returns HTTP 200 and the rendered console text. Console source files are under the directory selected by `--web.console.templates`, with the URL suffix as their relative path. Library files use `*.lib` under `--web.console.libraries`. Source text uses Go template syntax, including `{{...}}`, variables, pipelines, `if`, `range`, `define`, and `template`.

The console context exposes `.Path` (relative console path string), `.Params` (map from query argument names to strings), `.RawParams` (map from query argument names to string lists), and `.ExternalLabels` (external label map). `$externalLabels` exposes the external label map. Template built-ins used include `eq`, `gt`, and `printf`.

A render failure returns HTTP 500 with a nonempty diagnostic body. A missing console returns HTTP 404 with a nonempty diagnostic body.

For template function invocations, a pipeline supplies its preceding value as the last argument. Template query samples expose label maps and measurement values.

## `query`

Template invocation: `{{query <expression-string>}}`. The result is a list of samples.

## `first`

Template invocation: `{{first <sample-list>}}`. The result is a sample.

## `label`

Template invocation: `{{label <label-name> <sample>}}`. The result is a string label value.

## `value`

Template invocation: `{{value <sample>}}`. The result is the sample value.

## `sortByLabel`

Template invocation: `{{sortByLabel <label-name> <sample-list>}}`. The result is a sample list.

## `humanize`

Template invocation: `{{humanize <number-or-numeric-string>}}`. The result is text in the form `<number><SI-prefix>`; optional whitespace separates the number and prefix.

## `humanize1024`

Template invocation: `{{humanize1024 <number-or-numeric-string>}}`. The result is text in the form `<number><binary-prefix>`; optional whitespace separates the number and prefix.

## `humanizeDuration`

Template invocation: `{{humanizeDuration <number-or-numeric-string>}}`. The result is elapsed-duration text with number/unit components; the day/hour/minute/second form is `<days>d <hours>h <minutes>m <seconds>s`.

## `humanizePercentage`

Template invocation: `{{humanizePercentage <number-or-numeric-string>}}`. The result is text `<number>%`.

## `humanizeTimestamp`

Template invocation: `{{humanizeTimestamp <number-or-numeric-string>}}`. The result is UTC timestamp text `YYYY-MM-DD HH:MM:SS +0000 UTC`.

## `parseDuration`

Template invocation: `{{parseDuration <duration-string>}}`. The result is a number of seconds.

## `toDuration`

Template invocation: `{{toDuration <number-or-numeric-string>}}`. The result is a duration rendered with contiguous number/unit components such as `<minutes>m<seconds>s`.

## `toTime`

Template invocation: `{{toTime <number-or-numeric-string>}}`. The result is a time value with a `.Unix` member exposing Unix seconds.

## `toUpper`

Template invocation: `{{toUpper <string>}}`. The result is string text.

## `toLower`

Template invocation: `{{toLower <string>}}`. The result is string text.

## `title`

Template invocation: `{{title <string>}}`. The result is string text.

## `stripPort`

Template invocation: `{{stripPort <string>}}`. The result is host text.

## `stripDomain`

Template invocation: `{{stripDomain <string>}}`. The result is host/port text.

## `match`

Template invocation: `{{match <pattern-string> <text-string>}}`. The result is boolean text `true` or `false`.

## `reReplaceAll`

Template invocation: `{{reReplaceAll <pattern-string> <replacement-string> <text-string>}}`. The result is string text; replacement accepts capture references `${1}`.

## `urlQueryEscape`

Template invocation: `{{urlQueryEscape <string>}}`. The result is a URL-encoded query component.

## `safeHtml`

Template invocation: `{{safeHtml <string>}}`. The result is HTML-valued text inserted as markup in the console.

## `externalURL`

Template invocation: `{{externalURL}}`. The result is the public URL string.

## `pathPrefix`

Template invocation: `{{pathPrefix}}`. The result is the public URL path string.

## `graphLink`

Template invocation: `{{graphLink <expression-string>}}`. The result is a URL string with path `/graph` and query fields `g0.expr=<expression>` and `g0.tab=0`.

## `tableLink`

Template invocation: `{{tableLink <expression-string>}}`. The result is a URL string with path `/graph` and query fields `g0.expr=<expression>` and `g0.tab=1`.

## `/query`

GET `/query` serves the expression browser. Its expression editor has `role=textbox` and `contenteditable=true`; the `Execute` button submits the expression. `Table` and `Graph` are tab controls. The selected Graph tab has `role=tab`, `aria-selected=true`, and `aria-controls` identifying its plot panel. Plot hover values are exposed as accessible text.

Table output uses `td` cells for float values and displays series label names and values. Native histogram results display `Count:` and `Sum:` followed by numeric values. Query failures appear under `Error executing query`; nonfatal query diagnostics appear under `Query warning`.

URL state fields are `g0.expr` (expression), `g0.tab` (view selection, including `graph`), `g0.range_input` (duration), `g0.end_input` (UTC date/time string `YYYY-MM-DD HH:MM:SS`), `g0.res_type` (resolution selection, including `custom`), and `g0.res_step` (step in seconds). Graph requests use `/api/v1/query_range` with `query`, `start`, `end`, and `step` query fields.

`Show query options` is the query-options control's accessible label. `Explore metrics` opens metric exploration. Metric names appear in `tr` rows with a control titled `Explore metric`; selecting it opens a `role=dialog` view containing label names and values.

## `/targets`

GET `/targets` serves the target view, displaying target endpoints and job names. The `health` query argument accepts `up` or `down` as filter selections.

## `/service-discovery`

GET `/service-discovery` serves discovery information including job names.

## `/rules`

GET `/rules` serves rule information. Each named rule has an expandable `button[aria-expanded]` whose text includes its name and `ok` or `err` health marker.

## `/alerts`

GET `/alerts` serves alert information with `Firing` and `Pending` state labels. A named alert has an expandable `button[aria-expanded]`. Expanded instances occupy `tbody tr` rows; the first direct `td` contains the instance labels, including alert identity, and the second contains its state text.

## `/alertmanager-discovery`

GET `/alertmanager-discovery` serves Alertmanager discovery information including destination addresses.

## `/config`

GET `/config` serves the loaded YAML configuration, including `scrape_configs` and job names.

## `/flags`

GET `/flags` serves effective startup settings by flag name, including `query.timeout`.

Each settings table row has two `td` cells containing `--<name>` and the effective setting value respectively.

## `/status`

GET `/status` serves runtime information labeled `Runtime`.

## `/agent`

GET `/agent` serves the Agent presentation labeled `Agent`. Navigation links are ordinary `a` elements with their route in `href`; the query route is `/query`.

## `query_log_file`

The file named by `global.query_log_file` is newline-delimited JSON. Each query record exposes `params.query`, the evaluated expression string.

## `scrape_failure_log_file`

The file named by `global.scrape_failure_log_file` is newline-delimited JSON. Failure records expose `level: "ERROR"`, `job_name` (job identity string), and `target` (scrape URL string).

## `file_sd_configs`

`file_sd_configs` is a sequence of mappings containing `files` (sequence of file patterns) and `refresh_interval` (duration). A matched discovery file is a JSON or YAML sequence of target groups with the same `targets` and `labels` form.

## `http_sd_configs`

`http_sd_configs` is a sequence of mappings containing `url` (HTTP URL), `refresh_interval` (duration), and HTTP connection settings. The service is requested with GET and returns a JSON array of target-group objects, using `targets` as an array of address strings and `labels` as a string map.

## `dns_sd_configs`

`dns_sd_configs` is a sequence of mappings with `names` (DNS name sequence), `type` (record-type name), `port` (integer), and `refresh_interval` (duration). Record-type spellings are `A`, `AAAA`, `MX`, `NS`, and `SRV`. The process contacts the system DNS resolver using DNS questions and answers with these record types. DNS questions use the standard DNS wire format: a header followed by a label-length-prefixed query name and big-endian uint16 question fields. Record-type codes are A = 1, AAAA = 28, MX = 15, NS = 2, and SRV = 33. Queries reach the configured resolver over UDP on port 53.

## `abs`

PromQL invocation: `abs(<instant-vector>)`. The result type is instant vector.

## `sgn`

PromQL invocation: `sgn(<instant-vector>)`. The result type is instant vector.

## `sqrt`

PromQL invocation: `sqrt(<instant-vector>)`. The result type is instant vector.

## `exp`

PromQL invocation: `exp(<instant-vector>)`. The result type is instant vector.

## `ln`

PromQL invocation: `ln(<instant-vector>)`. The result type is instant vector.

## `log2`

PromQL invocation: `log2(<instant-vector>)`. The result type is instant vector.

## `log10`

PromQL invocation: `log10(<instant-vector>)`. The result type is instant vector.

## `floor`

PromQL invocation: `floor(<instant-vector>)`. The result type is instant vector.

## `ceil`

PromQL invocation: `ceil(<instant-vector>)`. The result type is instant vector.

## `sin`

PromQL invocation: `sin(<instant-vector>)`. The result type is instant vector.

## `cos`

PromQL invocation: `cos(<instant-vector>)`. The result type is instant vector.

## `tan`

PromQL invocation: `tan(<instant-vector>)`. The result type is instant vector.

## `asin`

PromQL invocation: `asin(<instant-vector>)`. The result type is instant vector.

## `acos`

PromQL invocation: `acos(<instant-vector>)`. The result type is instant vector.

## `atan`

PromQL invocation: `atan(<instant-vector>)`. The result type is instant vector.

## `sinh`

PromQL invocation: `sinh(<instant-vector>)`. The result type is instant vector.

## `cosh`

PromQL invocation: `cosh(<instant-vector>)`. The result type is instant vector.

## `tanh`

PromQL invocation: `tanh(<instant-vector>)`. The result type is instant vector.

## `asinh`

PromQL invocation: `asinh(<instant-vector>)`. The result type is instant vector.

## `acosh`

PromQL invocation: `acosh(<instant-vector>)`. The result type is instant vector.

## `atanh`

PromQL invocation: `atanh(<instant-vector>)`. The result type is instant vector.

## `deg`

PromQL invocation: `deg(<instant-vector>)`. The result type is instant vector.

## `rad`

PromQL invocation: `rad(<instant-vector>)`. The result type is instant vector.

## `round`

PromQL invocation: `round(<instant-vector> [, <scalar>])`. The result type is instant vector.

## `clamp`

PromQL invocation: `clamp(<instant-vector>, <scalar>, <scalar>)`. The result type is instant vector.

## `clamp_min`

PromQL invocation: `clamp_min(<instant-vector>, <scalar>)`. The result type is instant vector.

## `clamp_max`

PromQL invocation: `clamp_max(<instant-vector>, <scalar>)`. The result type is instant vector.

## `rate`

PromQL invocation: `rate(<range-vector>)`. The result type is instant vector.

## `increase`

PromQL invocation: `increase(<range-vector>)`. The result type is instant vector.

## `irate`

PromQL invocation: `irate(<range-vector>)`. The result type is instant vector.

## `delta`

PromQL invocation: `delta(<range-vector>)`. The result type is instant vector.

## `idelta`

PromQL invocation: `idelta(<range-vector>)`. The result type is instant vector.

## `deriv`

PromQL invocation: `deriv(<range-vector>)`. The result type is instant vector.

## `predict_linear`

PromQL invocation: `predict_linear(<range-vector>, <scalar>)`. The result type is instant vector.

## `changes`

PromQL invocation: `changes(<range-vector>)`. The result type is instant vector.

## `resets`

PromQL invocation: `resets(<range-vector>)`. The result type is instant vector.

## `sum_over_time`

PromQL invocation: `sum_over_time(<range-vector>)`. The result type is instant vector.

## `avg_over_time`

PromQL invocation: `avg_over_time(<range-vector>)`. The result type is instant vector.

## `min_over_time`

PromQL invocation: `min_over_time(<range-vector>)`. The result type is instant vector.

## `max_over_time`

PromQL invocation: `max_over_time(<range-vector>)`. The result type is instant vector.

## `count_over_time`

PromQL invocation: `count_over_time(<range-vector>)`. The result type is instant vector.

## `stddev_over_time`

PromQL invocation: `stddev_over_time(<range-vector>)`. The result type is instant vector.

## `stdvar_over_time`

PromQL invocation: `stdvar_over_time(<range-vector>)`. The result type is instant vector.

## `first_over_time`

PromQL invocation: `first_over_time(<range-vector>)`. The result type is instant vector.

## `last_over_time`

PromQL invocation: `last_over_time(<range-vector>)`. The result type is instant vector.

## `present_over_time`

PromQL invocation: `present_over_time(<range-vector>)`. The result type is instant vector.

## `quantile_over_time`

PromQL invocation: `quantile_over_time(<scalar>, <range-vector>)`. The result type is instant vector.

## `absent`

PromQL invocation: `absent(<instant-vector>)`. The result type is instant vector.

## `absent_over_time`

PromQL invocation: `absent_over_time(<range-vector>)`. The result type is instant vector.

## `histogram_count`

PromQL invocation: `histogram_count(<instant-vector>)`. The result type is instant vector.

## `histogram_sum`

PromQL invocation: `histogram_sum(<instant-vector>)`. The result type is instant vector.

## `histogram_avg`

PromQL invocation: `histogram_avg(<instant-vector>)`. The result type is instant vector.

## `histogram_fraction`

PromQL invocation: `histogram_fraction(<scalar>, <scalar>, <instant-vector>)`. The result type is instant vector.

## `histogram_quantile`

PromQL invocation: `histogram_quantile(<scalar>, <instant-vector>)`. The result type is instant vector.

## `histogram_stddev`

PromQL invocation: `histogram_stddev(<instant-vector>)`. The result type is instant vector.

## `histogram_stdvar`

PromQL invocation: `histogram_stdvar(<instant-vector>)`. The result type is instant vector.

## `label_join`

PromQL invocation: `label_join(<instant-vector>, <destination-string>, <separator-string>, <source-string>...)`. The result type is instant vector.

## `label_replace`

PromQL invocation: `label_replace(<instant-vector>, <destination-string>, <replacement-string>, <source-string>, <regex-string>)`. The result type is instant vector. Replacement strings use capture-reference syntax `$1` and `${1}`.

## `sort`

PromQL invocation: `sort(<instant-vector>)`. The result type is instant vector.

## `sort_desc`

PromQL invocation: `sort_desc(<instant-vector>)`. The result type is instant vector.

## `scalar`

PromQL invocation: `scalar(<instant-vector>)`. The result type is scalar.

## `vector`

PromQL invocation: `vector(<scalar>)`. The result type is instant vector.

## `timestamp`

PromQL invocation: `timestamp(<instant-vector>)`. The result type is instant vector.

## `time`

PromQL invocation: `time()`. The result type is scalar.

## `pi`

PromQL invocation: `pi()`. The result type is scalar.

## `year`

PromQL invocation: `year([<instant-vector>])`. The result type is instant vector.

## `month`

PromQL invocation: `month([<instant-vector>])`. The result type is instant vector.

## `day_of_month`

PromQL invocation: `day_of_month([<instant-vector>])`. The result type is instant vector.

## `day_of_year`

PromQL invocation: `day_of_year([<instant-vector>])`. The result type is instant vector.

## `day_of_week`

PromQL invocation: `day_of_week([<instant-vector>])`. The result type is instant vector.

## `days_in_month`

PromQL invocation: `days_in_month([<instant-vector>])`. The result type is instant vector.

## `hour`

PromQL invocation: `hour([<instant-vector>])`. The result type is instant vector.

## `minute`

PromQL invocation: `minute([<instant-vector>])`. The result type is instant vector.

## `min_of`

PromQL invocation: `min_of(<duration>, <duration>)`. The result type is scalar.

## `max_of`

PromQL invocation: `max_of(<duration>, <duration>)`. The result type is scalar.

## `step`

PromQL invocation: `step()`. The result type is scalar.

## `range`

PromQL invocation: `range()`. The result type is scalar.

## `start`

PromQL invocation: `start()`. The result type is scalar.

## `end`

PromQL invocation: `end()`. The result type is scalar.

## `sum`

PromQL aggregation syntax: `sum(<instant-vector>)`. The result type is an instant vector. Grouping syntax uses `sum by(<label-list>)(<instant-vector>)` or `sum without(<label-list>)(<instant-vector>)`.

## `avg`

PromQL aggregation syntax: `avg(<instant-vector>)`. The result type is an instant vector. Grouping syntax uses `avg by(<label-list>)(<instant-vector>)` or `avg without(<label-list>)(<instant-vector>)`.

## `min`

PromQL aggregation syntax: `min(<instant-vector>)`. The result type is an instant vector.

## `max`

PromQL aggregation syntax: `max(<instant-vector>)`. The result type is an instant vector.

## `stddev`

PromQL aggregation syntax: `stddev(<instant-vector>)`. The result type is an instant vector.

## `stdvar`

PromQL aggregation syntax: `stdvar(<instant-vector>)`. The result type is an instant vector.

## `count`

PromQL aggregation syntax: `count(<instant-vector>)`. The result type is an instant vector.

## `group`

PromQL aggregation syntax: `group(<instant-vector>)`. The result type is an instant vector.

## `quantile`

PromQL aggregation syntax: `quantile(<scalar>, <instant-vector>)`. The result type is an instant vector.

## `topk`

PromQL aggregation syntax: `topk(<scalar>, <instant-vector>)`. The result type is an instant vector. Grouping syntax uses `topk by(<label-list>)(<scalar>, <instant-vector>)` or `topk without(<label-list>)(<scalar>, <instant-vector>)`.

## `bottomk`

PromQL aggregation syntax: `bottomk(<scalar>, <instant-vector>)`. The result type is an instant vector. Grouping syntax uses `bottomk by(<label-list>)(<scalar>, <instant-vector>)` or `bottomk without(<label-list>)(<scalar>, <instant-vector>)`.

## `count_values`

PromQL aggregation syntax: `count_values(<label-name-string>, <instant-vector>)`. The result type is an instant vector.

## `PromQL`

PromQL is the expression text supplied through query arguments, rule `expr` fields, template queries, and operator query/edit arguments.

Literal forms include decimal numbers with optional exponent and unary sign, `Inf`, `NaN`, and quoted strings with backslash escapes. Parentheses delimit nested expressions. Selectors have the form `<metric>{<matchers>}` or `{<matchers>}`. A matcher is `<label><relation>"<value>"`, with relations `=`, `!=`, `=~`, and `!~`; commas separate matchers.

A range selector appends `[<duration>]`; a subquery appends `[<duration>:<resolution>]`, with an omitted resolution written `[<duration>:]`. Selector modifiers use `offset <signed-duration>` and `@ <timestamp-seconds>`, `@ start()`, or `@ end()`. Duration components use `ms`, `s`, `m`, `h`, `d`, `w`, and `y`. Duration expressions use parentheses, `+`, `-`, `*`, `/`, `%`, `^`, and function invocations.

Unary syntax uses `+<expression>` or `-<expression>`. Infix operators are `+`, `-`, `*`, `/`, `%`, `^`, `atan2`, `==`, `!=`, `<`, `>`, `<=`, `>=`, `and`, `or`, `unless`, `</`, and `>/`. Comparison syntax can include `bool` after the operator. Vector-matching syntax places `on(<label-list>)` or `ignoring(<label-list>)` after the operator, followed by `group_left`, `group_right`, `group_left(<label-list>)`, or `group_right(<label-list>)` where supplied. Aggregation calls accept `by(<label-list>)` and `without(<label-list>)` grouping clauses. Bounded-subset aggregation uses `limitk(<count>, <vector-expression>)`; its enablement switch is `--enable-feature=promql-experimental-functions`.

Function calls use `<name>(<arguments>)`, with comma-separated arguments. Their values are represented by the scalar, string, vector, and matrix query result forms.

## `/etc/resolv.conf`

DNS discovery reads resolver addresses from `/etc/resolv.conf`. Resolver entries use the line form `nameserver <IP-address>`.

## `debug.tar.gz`

`debug.tar.gz` is written in the command's working directory. It is a gzip-compressed tar archive containing entries with basenames `metrics.txt`, `cpu.pb`, `block.pb`, `goroutine.pb`, `heap.pb`, `mutex.pb`, `threadcreate.pb`, and `trace.pb`.

`metrics.txt` contains metric exposition from `/metrics`. Profile entries contain uncompressed pprof Profile protobuf messages retrieved from `/debug/pprof/` endpoints. The source paths for `cpu.pb`, `block.pb`, `goroutine.pb`, `heap.pb`, `mutex.pb`, and `threadcreate.pb` are `/debug/pprof/profile`, `/debug/pprof/block`, `/debug/pprof/goroutine`, `/debug/pprof/heap`, `/debug/pprof/mutex`, and `/debug/pprof/threadcreate` respectively. Trace requests use the `/debug/pprof/trace` path. `trace.pb` contains the retrieved trace bytes. Profile fields read are `sample_type` (field 1, repeated ValueType), `sample` (field 2, repeated Sample), and `string_table` (field 6, repeated string). ValueType has integer string-table references `type` (1) and `unit` (2). Sample has repeated integer `value` (2), accepting protobuf packed and unpacked forms.

## `remote_read`

Each `remote_read` entry accepts `url` (URL string), `remote_timeout` (duration), `required_matchers` (string label mapping), `filter_external_labels` and `read_recent` (booleans), and the HTTP connection fields. Requests and responses use the Remote Read wire interface.

## `/api/v1/write`

POST `/api/v1/write` takes a raw Snappy block containing a protobuf request. `Content-Encoding` is `snappy`; `Content-Type` is `application/x-protobuf`, optionally with `proto=prometheus.WriteRequest` for version 1 or `proto=io.prometheus.write.v2.Request` for version 2. An absent `proto` selects the version-1 message. The version header is `X-Prometheus-Remote-Write-Version`, with `0.1.0` or `2.0.0` respectively. Successful ingestion returns HTTP 204. Invalid ingestion returns HTTP 400 with a nonempty diagnostic body; a disabled receiver returns HTTP 404. An unsupported protocol message returns HTTP 415 with a nonempty diagnostic body.

Version-2 responses expose integer counts through `X-Prometheus-Remote-Write-Samples-Written`, `X-Prometheus-Remote-Write-Histograms-Written`, and `X-Prometheus-Remote-Write-Exemplars-Written`.

The protobuf wire shapes are listed below as `field-number: name (type)`; sequences use protobuf repeated fields, whose numeric elements admit packed or unpacked encoding. Timestamps are signed Unix milliseconds. Names denote wire messages rather than implementation classes.

| Message | Fields |
| --- | --- |
| `prometheus.WriteRequest` | 1: timeseries (TimeSeries sequence); 3: metadata (MetricMetadata sequence) |
| `TimeSeries` | 1: labels (Label sequence); 2: samples (Sample sequence); 3: exemplars (Exemplar sequence); 4: histograms (Histogram sequence) |
| `Label` | 1: name (string); 2: value (string) |
| `Sample` | 1: value (double); 2: timestamp (int64) |
| `Exemplar` | 1: labels (Label sequence); 2: value (double); 3: timestamp (int64) |
| `MetricMetadata` | 1: type (enum); 2: metric_family_name (string); 4: help (string); 5: unit (string) |
| `io.prometheus.write.v2.Request` | 4: symbols (string sequence, initial element empty); 5: timeseries (v2 TimeSeries sequence) |
| v2 `TimeSeries` | 1: labels_refs (uint32 sequence of alternating name/value symbol indices); 2: samples (Sample sequence); 3: histograms (Histogram sequence); 4: exemplars (v2 Exemplar sequence); 5: metadata (v2 Metadata) |
| v2 `Exemplar` | 1: labels_refs (uint32 sequence of alternating name/value symbol indices); 2: value (double); 3: timestamp (int64) |
| v2 `Metadata` | 1: type (enum); 3: help_ref (uint32 symbol index); 4: unit_ref (uint32 symbol index) |
| `Histogram` (both versions) | 1: count_int (uint64) or 2: count_float (double); 3: sum (double); 4: schema (sint32); 5: zero_threshold (double); 6: zero_count_int (uint64) or 7: zero_count_float (double); 8: negative_spans (BucketSpan sequence); 9: negative_deltas (sint64 sequence); 10: negative_counts (double sequence); 11: positive_spans (BucketSpan sequence); 12: positive_deltas (sint64 sequence); 13: positive_counts (double sequence); 14: reset_hint (enum); 15: timestamp (int64); 16: custom_values (double sequence) |
| `BucketSpan` | 1: offset (sint32); 2: length (uint32) |

Histogram spans identify consecutive bucket indices: the first offset is relative to index zero, and later offsets are relative to the end of the preceding span. Integer bucket populations use deltas from the previous population, initially zero; floating populations use absolute counts. Reset hints are 0 unknown, 1 reset, 2 no reset, and 3 gauge. Metadata types are 0 unknown, 1 counter, 2 gauge, 3 histogram, 4 gauge histogram, 5 summary, 6 info, and 7 state set. Custom boundary arrays use schema -53. Labels are name-sorted pairs, and series sample sequences are timestamp-sorted.

## `/api/v1/read`

POST `/api/v1/read` exchanges protobuf messages compressed as raw Snappy blocks, with `Content-Type: application/x-protobuf`, `Content-Encoding: snappy`, and request header `X-Prometheus-Remote-Read-Version: 0.1.0`. HTTP 200 carries the response; an invalid request returns HTTP 400 with a nonempty diagnostic body. Exceeding the ordinary-response sample limit returns HTTP 400 with a nonempty diagnostic body.

The `ReadRequest` fields are 1: `queries` (repeated Query), and 2: `accepted_response_types` (repeated enum, 0 ordinary samples, 1 streamed chunks). With no response selection the response is ordinary. Each Query has 1: `start_timestamp_ms` (int64), 2: `end_timestamp_ms` (int64), and 3: `matchers` (repeated LabelMatcher). A LabelMatcher has 1: `type` (enum: 0 equality, 1 inequality, 2 regex, 3 negative regex), 2: `name` (string), and 3: `value` (string). Optional Query field 4 is ReadHints: 1: `step_ms` (int64), 2: `func` (string), 3: `start_ms` (int64), 4: `end_ms` (int64), 5: `grouping` (repeated string), 6: `by` (bool), 7: `range_ms` (int64).

An ordinary `ReadResponse` has field 1: `results` (repeated QueryResult in request order). Each QueryResult has field 1: `timeseries` (repeated TimeSeries), with the same labels, samples and histogram wire shapes as Remote Write version 1. Outgoing remote-source requests use this request shape and consume this response shape.

A streamed response has media type `application/x-streamed-protobuf` with `proto=prometheus.ChunkedReadResponse`; it is not Snappy compressed. Each frame is an unsigned varint payload length, four big-endian CRC32C bytes covering the payload, and the protobuf payload. A `ChunkedReadResponse` has 1: `chunked_series` (repeated ChunkedSeries), 2: `query_index` (int64, zero-based). `ChunkedSeries` has 1: `labels` (repeated Label), 2: `chunks` (repeated Chunk). `Chunk` has 1: `min_time_ms` (int64), 2: `max_time_ms` (int64), 3: `type` (enum: 1 XOR floats, 2 integer histograms, 3 float histograms), 4: `data` (bytes). Chunk data uses the published TSDB chunk encoding described in the storage format; the first two bytes give the big-endian sample count.

## `remote_write`

Each `remote_write` entry accepts `url` (URL string), `name` (string), `remote_timeout` (duration), `protobuf_message` (`prometheus.WriteRequest` or `io.prometheus.write.v2.Request`), `send_exemplars` and `send_native_histograms` (booleans), `write_relabel_configs` (relabeling sequence), and the HTTP connection fields. `metadata_config` contains `send` (boolean) and `send_interval` (duration). `queue_config` contains `sample_age_limit`, `batch_send_deadline`, `min_backoff`, and `max_backoff` (durations), `retry_on_http_429` (boolean), and `min_shards` and `max_shards` (integers). Outgoing requests use the Remote Write wire shapes, HTTP POST, and the configured URL path.

## `remote_chunk_encoding`

Chunk bits are read most-significant first. Unsigned varints use seven low-order bits per byte and a high continuation bit; signed varints use zigzag mapping. XOR data follows the two-byte sample count: first signed-varint timestamp and 64 value bits; second timestamp delta as unsigned varint; subsequent deltas-of-deltas have prefixes 0, 10, 110, 1110, 1111 with payload widths 0, 14, 17, 20, 64. For widths below 64, values greater than the midpoint represent negative numbers after subtracting the full width range; width 64 uses two's complement. Subsequent values have prefix 0 for unchanged, 10 for an XOR payload using the preceding leading/trailing zero window, or 11 followed by five leading-zero bits, six significant-width bits (zero means 64), and that many XOR bits.

Histogram data has an additional header byte before its bit fields. A variable-width integer has a unary prefix of zero through eight one bits, terminated by zero unless eight, selecting payload widths 0, 3, 6, 9, 12, 18, 25, 56, 64. Signed payloads use the same midpoint convention as XOR deltas. The histogram layout is zero-threshold byte (0 means zero, 255 means a following IEEE double, otherwise 2 to the power byte minus 244), signed schema, positive spans then negative spans (each an unsigned span count followed by unsigned length and signed offset), first signed timestamp, observation count, zero count, sum, positive populations, negative populations. Integer counts use variable-width integers and signed population deltas; floating counts and sums use IEEE doubles.

## `velmoratool push metrics`

`velmoratool push metrics <server-URL> [<metric-file> ...]` reads text metric exposition from the supplied files, or standard input when files are omitted. Exposition timestamps are Unix milliseconds. Requests use the Remote Write wire shapes with destination path `/api/v1/write` relative to the supplied server URL. Output series use `job` for the command identity and `exported_job` for an input job label. Successful delivery exits 0; parse or delivery failure exits 1 with a nonempty stderr diagnostic.
