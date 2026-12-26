# Native test isolation

Use a Linux CPU worker with fork support and space for the test binaries
and per-test temporary directories. The reference completed all 144 tests
with four logical CPUs and a 16 GiB memory limit.

The tests load native libraries. In a shared interpreter, a later test can
crash even when the same test completes in isolation. The coordinator
collects once and runs each complete setup, call and teardown in a fresh
child. Only serialized pytest reports return to the coordinator. The
container deadline and memory limit cover the entire suite. A crashed child
invalidates the run. Require the collection audit and all 144 outcomes.
