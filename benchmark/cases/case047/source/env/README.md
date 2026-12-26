# Running the database acceptance suite

Use the same four CPUs and 16 GiB memory cap for the reference and submissions.
Start with one judge per storage volume. Check available space, write throughput,
I/O pressure and container memory events before increasing concurrency. CPU and
available RAM alone do not predict throughput on this task.

The public size limits are 3 GiB per key or value and 3.75 GiB per pair.
The boundary test runs nine real workloads across insertion, reservation and
multimap operations. One boundary pair alone contains 805,306,368 key bytes and
3,221,225,472 value bytes. Database pages, journals, snapshots and temporary
copies can require much more space than the input. Run on disk with sufficient
headroom. Do not substitute smaller buffers or skip the persistence checks.

If concurrent jobs saturate the volume, distinguish a delayed container start,
log copy or cleanup from a test timeout. Recheck interrupted jobs individually
on the same image with the same limits and verify both controls. Do not score
a missing report as zero tests passed.
