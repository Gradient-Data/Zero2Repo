<!-- feature: F18 -->
# P004 shared readiness repair coverage

This ledger covers the diagnosed shared F01/F04/F18 driver cause. The requested unified `(none)` ledger directory is outside the authorized write scope; this live-suite note is the writable equivalent. The capability inventory is in `milestones/v2/repair/hand_tests_P004/repair-plan.md`, with commands, raw-result references and limitations in `REPAIR_REPORT.md` there.

## Inventory checked against real references

| Capability | Existing acceptance references / controlled evidence |
| --- | --- |
| Server startup/readiness and all inherited launchers | Existing F01 configuration tests; direct ConfigServer users throughout F02–F20; StorageServer, AccessServer, QueryAgentServer, OTLPServer and AgentServer callers. Final whole suite: 161/161 pass. Controlled probes check raw TimeoutError/URLError before success, exhaustion, process exit, output, cleanup and remaining-time bounds. |
| Authentication/TLS/prefix readiness | F04_service.py::test_f04_t01, test_f04_t03, test_f04_t04, test_f04_t05; AccessServer now shares ConfigServer.__enter__. Controlled probes also verify unchanged TLS context, Authorization headers and route prefix on the actual AccessServer request dispatch. |
| Early readiness versus health and operational result | F04_service.py::test_f04_t02 retains early HTTP 200/503 readiness and HTTP 200 health, computed query value, graceful shutdown and unreachable endpoint observations. Only prerequisite transport exceptions retry. |
| Browser startup, response correlation, navigation destination/loader/context and bounded waits | F18_inspection.py browser tests below, plus uncollected driver_checks.py. Checks cover delayed responsiveness, stale loader, unavailable context, startup/navigation timeout and exit, a responsive command beyond the old individual budget, and several commands exhausting a single navigation budget. Deadline edge checks use controlled/accelerated clocks. |
| Browser partial startup, timeout, body exception, normal exit and descendant cleanup | driver_checks.py exercises actual subprocesses/pipes, failed spawn, surviving child, retained stderr/status/pending command, primary errors and cleanup errors. Real Chromium normal/body checks use a /proc observer with a live-browser positive control and verify no surviving children, open pipes/logs or profile directory. Final container checks pass as cbagent, offline, with read-only inputs. |
| Target health filtering, discovery/final labels and relabel retention decisions (FP-18.01) | F18_inspection.py::test_targets_and_relabel_inspection, unchanged. |
| Configuration, runtime, enabled functionality, storage/cardinality/time ranges/recovery (FP-18.02) | test_configuration_runtime_and_features and test_storage_statistics_inventory_and_recovery, unchanged. |
| Float and histogram table results, graph values, range/resolution, error versus warning, metric exploration (FP-18.03) | test_browser_queries_graphs_and_exploration, unchanged. Real reference passes; changing only rendered float cells to zero fails at the existing table numeric-value check after readiness and labels succeed. The remaining internal scenarios are unobserved after that intentional mutant failure. |
| Operator views and Agent query exclusion (FP-18.04) | test_browser_operator_views_and_agent, unchanged. |
| Real monitoring activity, query/scrape failure logs and rotation (FP-18.05) | test_telemetry_tracks_real_activity and test_query_and_scrape_failure_log_rotation, unchanged. |
| Notification activation/removal/date, live initial/update events and subscriber capacity (FP-18.06) | test_status_notifications_live_and_capacity, unchanged. |

## Collection and discrimination

All eight F18 functions and internal scenarios remain intact. Whole-case collection remains 161; no acceptance function, parameter case, skip or xfail was added. The only changed acceptance function is the existing F04 early-readiness observation, retaining its product assertions. No API-only substitute replaced a browser assertion. No semantic assertion is retried away, and no core timeout was enlarged. Polling waits use the remaining prerequisite budget rather than a fixed startup sleep.

Final reference measurements: isolated F18 **8 passed in 18.24s**, full suite **161 passed in 646.61s**. The wrong table-rendering product **fails 1/1 in 21.11s**, with real browser interaction completed and the numeric rendering assertion failing. This demonstrates that readiness repairs do not accept that hollow rendering behavior. It is not a claim that every possible counterfeit was mutation-tested in this repair. Existing label, graph, request-parameter, error/warning and Agent assertions were retained and exercised on the real reference.

## Deliberate limits / retained failures

- The original Chromium stall mechanism and any historical shared leak are not diagnosed: out of repair scope and unsupported by the recorded evidence. Real and controlled cleanup measurements do not prove why the historical browser stopped responding.
- Historical full results (**158 pass / 3 failures**) and isolated results (**8 pass**) remain separate. The intermediate whole-suite run also had **158 pass / 3 failures**, in other paths: readiness exhaustion, query transport timeout and peer broken pipe. Its deadline overshoot was consistent with a substantial scheduling stall, whose cause remains unverified. Raw results are retained; failed prerequisites leave dependent behavior unobserved and are not scored as independent product defects.
- The initial whole-suite reproduction staged the first server repair with the old browser driver; it is explicitly intermediate, not a pristine before-run. A controlled raw TimeoutError through the original ConfigServer.__enter__ separately reproduces the original immediate-escape defect.
- No additional product/API/CLI capabilities were inventoried or deliberately omitted by this narrowly scoped repair. A new feature-wide mutation campaign would duplicate unrelated test authorship; only the relevant table-rendering mutant and driver fault controls were added as uncollected repair evidence.
- No separate judge verdict is claimed: the observed acceptance results are casebox test runs under the supplied neutral build, judge user, offline network and read-only product/tests. Pipeline/harness integrity enforcement remains the harness's responsibility.
