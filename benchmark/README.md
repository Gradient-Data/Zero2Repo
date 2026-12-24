# zero2repo — Benchmark Harness

Check the [reference base images and package versions](cbrun/base_image/README.md) before building case environments.


Standalone evaluation layer for [zero2repo](https://zero2repo.ai/)
cases (formerly CodingBench).

- **Input:** public PRD + Interface Contract (+ optional Hardware Requirements)
- **Workspace:** empty `/app` for the agent to implement from scratch
- **Judge:** hidden acceptance suite; binary reward `1.0` / `0.0`

## Runners

| Runner | When to use |
|--------|-------------|
| **`cbrun`** | Recommended standalone runner. See [`cbrun/README.md`](cbrun/README.md). |
| **Harbor adapter** | Optional path on [Harbor](https://github.com/laude-institute/harbor). |

Cases are discovered from `cases/<case_id>/source/manifest.json`.
`zero2repo-harbor --all` builds every case under the cases root that has a
manifest. `coding-bench-harbor` is an alias.

## Install

```bash
cd benchmark
pip install -e .
# Optional:
pip install -e ".[harbor]"
```

Cost reporting uses the vendored CalLLMCost source. To check the installation
and build one case without calling a model, run these commands from this directory.
The first build needs Docker and network access.

```bash
cbrun --help
cbrun --case case001 --build-images
```

For a full run with `cbrun --all` or a run with `--supply`, first
[record the local dependency locks](cbrun/README.md#full-suite-supply-local-store-and-proxy).

## Hardware and scheduling

These settings apply to **cbrun**. Use native Linux x86-64 with Docker for comparable
measurements. The 64 published cases have no mandatory GPU profile. For Harbor
or another scheduler, configure the worker limits and exclusive slots explicitly.

- **Memory** — [cbrun](cbrun/docker_env.py) sets both Docker memory and combined
  memory-plus-swap limits to **16 GiB per container**. Extra host RAM cannot
  raise this ceiling. Leave RAM for the OS, Docker, compilation and overlapping
  containers. The solver and judge may both occupy memory during handoff.
- **CPU** — cbrun does not reserve dedicated cores or set a fixed CPU quota.
  Check the Docker host, VM, parent cgroup and CPU affinity. A logical CPU count
  alone cannot establish the number of idle physical cores.
- **Time** — the default [limits](cbrun/limits.py) are **2 hours to solve** and
  **2 hours to judge**, with three longer judge budgets below. A solve timeout
  still sends the saved workspace to the judge. Without a valid submission at the
  deadline the trial earns zero. Retain the snapshot report for diagnosis only.
  Missing judge results do not imply zero hidden tests passed.
- **Concurrency** — start with one trial, measure peak RAM, CPU and disk pressure,
  then increase concurrency for shared cases. The estimates below are planning
  guidance. No universal safe job count has been established.

### Case requirements

Each case appears once. IDs use the numeric suffix of the directory under
[`cases/`](cases/). All rows inherit the limits above. A shared case can run
alongside others when the host has sufficient capacity.

| Case IDs | Scheduling | Requirements and planning guidance |
| --- | --- | --- |
| 001–008, 010–017, 019–020, 023–026, 028–031, 034–036, 038, 040–043, 045–046, 048–056, 058, 060–062, 064 | Shared | Standard CPU worker. No additional exclusive slot or special filesystem is declared. Allow disk space for images, build output, test assets and saved workspaces. |
| 009 | Shared with filesystem support | Supply writable Linux scratch space supporting `FICLONE`, such as reflink-enabled XFS or Btrfs. Set `CBRUN_COW_SCRATCH` to that directory. The [provider](cbrun/substrates.py) can also create a 384 MiB XFS image with `xfsprogs` and loop-mount support. A missing substrate is an environment issue. |
| [018](cases/case018/source/env/README.md) | Shared | Use a Linux worker with process creation enabled. Each complete test runs in its own child process. |
| 021 | Exclusive | Reserve **four otherwise idle physical cores** on Linux, a CPU quota allowing four cores, and native parallel compilation. The [public specification](cases/case021/public/Full_PRD.md) compares four-worker and one-core median times. |
| 022 | Exclusive | Allow **at least four idle cores** and a quota of at least four CPUs. Use separate physical cores for the [scaling comparison](cases/case022/public/Full_PRD.md). |
| 027 | Shared | The [product profile](cases/case027/public/Hardware_Requirements.md) estimates about 4 GB RAM and a few GB of build space. Provide writable temporary storage, loopback TCP and filesystem notifications. Budget separately for Docker. |
| [032](cases/case032/source/env/README.md) | Shared, start with one | Monitor peak memory during nested sampling. The reference fits the 16 GiB cap. Some implementations need over 19 GiB. Use 32 GiB for a separately reported comparison across all models. |
| [033](cases/case033/source/env/README.md) | Shared, start with one | Avoid CPU oversubscription. The numerical tests limit Torch intra-op parallelism within isolated state. |
| [039](cases/case039/source/env/README.md) | Shared, start with one | Budget for the full 60,000-vector index and 10,000 queries. Check CPU use and query progress before attributing a timeout. |
| 037, 057, 059 | Shared, long judge | Allow **4 hours for judging** at the default multiplier, in addition to the solve budget. |
| [044](cases/case044/source/env/README.md) | Shared, start with one | Provide disk-backed workspaces and at least 64 MiB of writable /dev/shm for independent statistical populations. Monitor write volume and space. |
| [047](cases/case047/source/env/README.md) | One per storage volume to start | The [record-size contract](cases/case047/public/Full_PRD.md) allows up to 3 GiB per key or value and 3.75 GiB combined. Copies and temporary buffers count toward the same 16 GiB limit. Monitor memory events, free space and disk wait during concurrent writes. |
| [063](cases/case063/source/env/README.md) | Shared | Preserve the build outputs. Monitor memory during repeated incremental parsing of million-character inputs. |

### Checking a run

The [suite scheduler](cbrun/cli.py) runs cases marked `host_exclusive` one at a
time after its shared trials. Separate CLI invocations and standalone
`cbrun.rejudge` processes do not coordinate. Drain other jobs on the worker
before running 021 or 022, including during replay.

For a running container on Linux with cgroup v2, replace `CONTAINER` below with
its ID. Capture the output during the trial and before container removal.

```bash
docker inspect -f '{{.HostConfig.Memory}} {{.HostConfig.NanoCpus}} {{.HostConfig.CpusetCpus}} {{.HostConfig.ShmSize}}' CONTAINER
docker exec CONTAINER cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/cpu.stat /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory.peak /sys/fs/cgroup/memory.events
```

Also record host utilization, available RAM and disk pressure over the trial.
An increase in `oom_kill` shows a process was killed. Check the container limit,
host pressure and failing assertions before attributing the cause. A timeout
alone cannot distinguish a slow implementation from a saturated worker.
If capacity was inadequate, [replay the original workspace](cbrun/README.md#replaying-a-saved-submission)
on an idle worker with the same limits, tests and image. Keep both reports.
A reproducible functional error still counts as a failure. Flag incomplete
runs separately and avoid selecting the best score across retries.

## cbrun (recommended)

```bash
cd local_agents
cp codex.env.example codex.env   # fill API key + MODEL
cd ..
./local_agents/run_smoke.sh codex

set -a && source local_agents/codex.env && set +a
cbrun --case case001 --backend codex --model "$MODEL"
```

Supported backends: `codex`, `opencode`, `claude-code`, `cursor`.

## Harbor adapter

```bash
zero2repo-harbor --case-id case001 --force
# or
zero2repo-harbor --all --force
```

Tasks are written to `benchmark/output/<case_id>/`. Export requires Docker.
The adapter prepares the same recipe image as cbrun. Run Harbor on the same
Docker daemon or transfer the referenced environment image to the worker.
Only public documents enter the Docker build context. The verifier receives
the original test bundle separately.

Agent configs (edit model / env first):

```bash
export OPENAI_API_KEY=...
harbor run --config configs/agents/codex.yaml
# harbor run --config configs/agents/opencode.yaml
# harbor run --config configs/agents/claude-code.yaml
```

The adapter refuses to build if the public spec still contains blacklisted terms
from `source/manifest.json` (`sensitive_terms`). Pass `--allow-leakage` to
downgrade that to a warning.

## Case → Harbor task mapping

| Case asset | Harbor task path | Visible to agent? |
|------------|------------------|-------------------|
| `public/Full_PRD.md` | `instruction.md` + `environment/prd/Full_PRD.md` | yes |
| `public/Interface_Contract.md` | `instruction.md` + `environment/Interface_Contract.md` | yes |
| `public/Hardware_Requirements.md` | `environment/Hardware_Requirements.md` | yes |
| `source/manifest.json` `runner.build_command` | `instruction.md` (Build contract) | yes (when non-empty) |
| `milestones/final/` acceptance | `tests/final/` | no (judge only) |

After the agent exits, `final_judge.py` runs `run_acceptance.sh` when present,
otherwise the command from `test_manifest.json`, and writes
`reward.{txt,json}` + `final_report.json`.

## Offline judge (no Docker)

```bash
zero2repo-harbor --case-id case001 --force
# Point FINAL_WORKSPACE at a workspace mirroring /app, then invoke final_judge
# as documented in coding_bench_harbor/final_judge.py.
```

## More

- [`cbrun/README.md`](cbrun/README.md) — images, limits, artifacts
- [`local_agents/README.md`](local_agents/README.md) — env templates & smoke tests
- Root [`README.md`](../README.md) — product overview & quick start
