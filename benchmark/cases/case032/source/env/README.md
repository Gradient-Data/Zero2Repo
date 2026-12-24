# Judge resources

Run the CPU reference with the standard 16 GiB container limit before
scheduling concurrent trials. Monitor cgroup peak memory and OOM events.
The nested sampling checks request 16,000 resampled draws. Materializing a
draw-by-category array can require hundreds of millions of entries.

The reference passed all 161 tests at 16 GiB using cumulative weights and
binary search. Two submissions completed at 32 GiB with observed peaks of
19.39 and 19.56 GiB. These diagnostic results are excluded from scoring.
Retain all draws, priors, seeds and tolerances.

Two archived implementations exhausted 16 GiB even when only the nested
sampling group ran. Both use categorical sampling over tens of thousands
of weights in a single call. Changing allocator arena and trimming settings
alone did not resolve the full-suite failures. For a higher-memory comparison,
allocate 32 GiB per judge, including the memory-plus-swap limit, and run
the reference and all submissions under the same cap. Preserve the CPU
allocation, deadline, image and random seed. Report the cap with the cohort.
