# Judge resources

Use a native CPU worker. Start with one trial and measure CPU throttling.
For reproducible parallel replays, assign four non-overlapping logical CPUs
per worker and set OMP_NUM_THREADS, MKL_NUM_THREADS and OPENBLAS_NUM_THREADS
to 1 before Python starts. This is a tested configuration, not a minimum.

Small tensor operations can slow down substantially when each operation
uses all visible host cores. The isolated test context saves and restores
Torch's thread count and uses one intra-op thread. The forecasting suite
retains all 16,000 draws for its conditional moment check. Run all 175 tests
and record the thread settings, CPU affinity and elapsed time.
