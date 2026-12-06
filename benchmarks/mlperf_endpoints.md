# MLPerf Endpoints Setup and Benchmark

This guide records the MLCommons Endpoints workflow used to benchmark the locally served `gpt-oss-20b` model on `gpu-node`. Start from the `mooncake-test` repo root and keep the same shell for the steps below. The commands assume `uv`, `curl`, `git`, and `wget` are available on the host.

## 1. Start SGLang and check the endpoint

Start one SGLang configuration from the repo root on `gpu-node`. Choose GPU-only cache (L1), GPU and host-memory HiCache (L1/L2), or HiCache with an additional local file-backed tier (L1/L2/L3).

```bash
mkdir -p .run/sglang
```

### L1 only

```bash
nohup bash scripts/start_sglang_gpt-oss-20b.sh \
  > .run/sglang/start_sglang_gpt-oss-20b.log 2>&1 &
echo "$!" > .run/sglang/sglang.pid
```

### L1/L2 with HiCache

```bash
nohup bash scripts/start_sglang_gpt-oss-20b-L1L2.sh \
  > .run/sglang/start_sglang_gpt-oss-20b-L1L2.log 2>&1 &
echo "$!" > .run/sglang/sglang.pid
```

### L1/L2/L3 with HiCache

Create the cache directory and start SGLang. See the [L1/L2/L3 launch instructions](../sglang/sglang_launch.md#l1l2l3-with-hicache) for verifying local cache writes.

```bash
mkdir -p /mnt/nvme1/sglangL3
nohup bash scripts/start_sglang_gpt-oss-20b-L1L2L3.sh \
  > .run/sglang/start_sglang_gpt-oss-20b-L1L2L3.log 2>&1 &
echo "$!" > .run/sglang/sglang.pid
```

### Check the endpoint

Check that the OpenAI-compatible model endpoint responds:

```bash
curl -fsS http://127.0.0.1:30000/v1/models
```

## 2. Install and validate MLCommons Endpoints

From the `mooncake-test` repo root, create the Git-ignored workspace at `benchmarks/mlperfep/`. Check free space on the filesystem that holds this checkout before downloading the dataset.

```bash
MLPERF_DIR="$(pwd -P)/benchmarks/mlperfep"
mkdir -p "$MLPERF_DIR"
df -h "$MLPERF_DIR"
```

Clone Endpoints once, then install the package and its pinned dependencies. Keep the `uv` cache and any Python version downloaded by `uv` under the same workspace. [MLCommons Endpoints installation](https://github.com/mlcommons/endpoints#quick-start) · [uv storage paths](https://docs.astral.sh/uv/reference/storage/)

```bash
git clone https://github.com/mlcommons/endpoints.git "$MLPERF_DIR/endpoints"
cd "$MLPERF_DIR/endpoints"
export UV_CACHE_DIR="$MLPERF_DIR/uv-cache"
export UV_PYTHON_INSTALL_DIR="$MLPERF_DIR/python"
export UV_PROJECT_ENVIRONMENT="$MLPERF_DIR/endpoints/.venv"
uv sync --locked
uv run --locked inference-endpoint --help
```

## 3. Download and validate the dataset

Download the GPT-OSS dataset into the Endpoints checkout:

```bash
cd "$MLPERF_DIR/endpoints"
EXAMPLE=examples/04_GPTOSS120B_Example
mkdir -p "$EXAMPLE/data"

(
  cd "$EXAMPLE/data"
  bash <(curl -fsSL https://raw.githubusercontent.com/mlcommons/r2-downloader/refs/heads/main/mlc-r2-downloader.sh) \
    https://inference.mlcommons-storage.org/metadata/gpt-oss-data.uri
)
```

Find and validate the expected parquet file:

```bash
find examples/04_GPTOSS120B_Example/data -type f \
  -name perf_eval_ref.parquet -exec realpath {} \;
```

Expected path from the recorded run:

```text
examples/04_GPTOSS120B_Example/data/gpt-oss_data/perf/perf_eval_ref.parquet
```

The download source and example directory are named for the GPT-OSS 120B example. The benchmark config below is copied and adapted for the 20B server. Confirm that the dataset schema and config are compatible with the installed Endpoints version before relying on a result.

## 4. Create and edit the 20B benchmark config

Copy the example config so the original remains unchanged:

```bash
cd "$MLPERF_DIR/endpoints"
EXAMPLE=examples/04_GPTOSS120B_Example
cp "$EXAMPLE/gptoss_120b_example.yaml" "$EXAMPLE/gptoss_20b_local.yaml"
vi "$EXAMPLE/gptoss_20b_local.yaml"
```

Review the edited file:

```bash
cat examples/04_GPTOSS120B_Example/gptoss_20b_local.yaml
```

Update the copied example's model and endpoint settings for `gpt-oss-20b` served at `http://127.0.0.1:30000`. Point the dataset path at the downloaded `perf_eval_ref.parquet` file and set the result directory to `results/gptoss_20b_benchmark_mlperf/` relative to the Endpoints checkout. Update any paths carried over from an older configuration. Use the copied YAML and CLI help to check the field names for your Endpoints version.

## 5. Run the performance benchmark

```bash
cd "$MLPERF_DIR/endpoints"

uv run --locked inference-endpoint benchmark from-config \
  --config examples/04_GPTOSS120B_Example/gptoss_20b_local.yaml \
  --mode perf
```

The recorded run used concurrency 8 and completed 34 requests with no failures or drops. Its output included:

```text
Total samples issued: 34
Total samples succeeded: 34
Total samples failed: 0
Total samples dropped: 0
Duration: 72.28 seconds
QPS: 0.47
TPS: N/A
E2E average interactivity: N/A
TPS (server): 520.01
Results: 34/34 successful
```

With the result directory set as above, the report goes here relative to the `mooncake-test` repo root:

```text
benchmarks/mlperfep/endpoints/results/gptoss_20b_benchmark_mlperf/
```

Keep generated reports and large downloaded datasets out of Git unless a small sanitized sample is needed. For a local-versus-remote cache comparison, keep the model, dataset, config workload, concurrency, and benchmark procedure the same, and change only the cache backend being evaluated.

## 6. Verify Mooncake cache hits

Use the [SGLang Mooncake launch](../sglang/sglang_launch.md#l1l2-with-remote-mooncake-storage-l35) with metrics enabled. To test with a populated Mooncake pool and cold local caches, run the benchmark once to prime the pool, then restart only SGLang and wait for it to become ready. Keep the Mooncake master and Store client running, and use the same benchmark config for the replay.

On `gpu-node`, substitute its direct-link address for `10.0.2.11` in both snapshot commands below. Verify the address with `ip -br -4 addr show` and check that `curl -fsS http://10.0.2.11:30000/health` succeeds with your substitution before capturing metrics.

```bash
curl -fsS http://10.0.2.11:30000/metrics > "$MLPERF_DIR/sglang-before.prom"
```

Rerun the benchmark from step 5. Keep SGLang running between the two snapshots. After the benchmark completes, capture the metrics again and compare the TP0 counters.

```bash
curl -fsS http://10.0.2.11:30000/metrics > "$MLPERF_DIR/sglang-after.prom"

grep -H '^sglang:prefill_effective_tokens_total{' \
  "$MLPERF_DIR/sglang-before.prom" "$MLPERF_DIR/sglang-after.prom" |
  grep 'tp_rank="0"'
```

An increase in `mode="storage_hit"` confirms that the replay reused KV tokens from Mooncake. `device_hit` counts L1 reuse, `host_hit` counts L2 reuse, and `input` counts newly computed prefill tokens. If `input` increased while `storage_hit` stayed at zero, the replay recorded no Mooncake hits as of that scrape.

## 7. Run a LooGLE Mooncake readback test

Use the MLCommons Endpoints harness with a custom workload from LooGLE's `longdep_qa` split. This is a cache experiment. Use the same JSONL for priming and replay so SGLang sees the same token prefixes. Complete [the Endpoints install](#2-install-and-validate-mlcommons-endpoints), [start the Mooncake services and L3.5 SGLang](../docs/mooncake-setup.md), and bring up [both collectors and monitoring](../metrics/README.md). Check that the network collectors select the direct-link interfaces and that all targets are up in Grafana.

### Prepare the workload on gpu-node

From the Endpoints checkout, download the dataset and write one prompt per document. The example uses 50 different documents and caps each context at 12,000 GPT-OSS tokens. These excerpts are for load testing and may omit evidence needed to answer the questions. Regenerate any earlier 15-row JSONL before starting the comparison and confirm that `wc -l` reports 50. Keep the regenerated JSONL unchanged across all warmup and replay phases. [LooGLE dataset card](https://huggingface.co/datasets/bigai-nlco/LooGLE)

```bash
cd "$MLPERF_DIR/endpoints"
export HF_HOME="$MLPERF_DIR/huggingface"
LOOGLE_JSONL="${LOOGLE_JSONL:-$MLPERF_DIR/loogle-longdep-qa.jsonl}"
uv run --locked python - "$LOOGLE_JSONL" <<'PY'
import json
import sys
from pathlib import Path

from datasets import load_dataset
from transformers import AutoTokenizer

count = 50
tokenizer = AutoTokenizer.from_pretrained(
    "/mnt/nvme1/models/hf-models/openai/gpt-oss-20b"
)
dataset = load_dataset("bigai-nlco/LooGLE", "longdep_qa", split="test")
prompts = []
seen = set()
for row in dataset:
    if row["doc_id"] in seen:
        continue
    seen.add(row["doc_id"])
    tokens = tokenizer.encode(row["context"], add_special_tokens=False)
    context = tokenizer.decode(tokens[:12000])
    prompt = f"Document:\n{context}\n\nQuestion: {row['question']}\nAnswer briefly."
    prompts.append(json.dumps({"prompt": prompt, "doc_id": row["doc_id"]}))
    if len(prompts) == count:
        break

if len(prompts) != count:
    raise SystemExit(f"Expected {count} distinct documents, got {len(prompts)}")
Path(sys.argv[1]).write_text("\n".join(prompts) + "\n", encoding="utf-8")
PY
wc -l "$LOOGLE_JSONL"
```

### Prime Mooncake, then replay from cold local caches

Keep the benchmark client on `gpu-node` and point it at loopback. This keeps the benchmark's HTTP requests and responses off the direct link. Use a fresh Mooncake pool for a cold-write baseline. Record the UTC timestamps printed around each phase for the Grafana time picker.

The [shared workload config](loogle-workload.conf) uses 50 requests at concurrency 1 for every phase. This keeps request count and concurrency fixed while duration can vary. For a roughly five-minute issuing window instead, select the commented Poisson settings before the first run and use them for every phase. Poisson arrivals vary, the issuing cap can leave some prompts unissued, and in-flight requests can finish after the cap. Confirm the prime report shows that all intended prompts succeeded before using it as the replay baseline. [Endpoints CLI reference](https://github.com/mlcommons/endpoints/blob/main/docs/CLI_QUICK_REFERENCE.md)

From the repository root on `gpu-node`, prime the pool. `MLPERF_DIR` is the parent of the `endpoints` checkout and the directory where the runner saves reports. It defaults to `benchmarks/mlperfep` under this repo. `LOOGLE_JSONL` defaults to `loogle-longdep-qa.jsonl` in that workspace and can point to a separate dataset location.

```bash
# Optional overrides if the Endpoints checkout or dataset is on a separate mount
# export MLPERF_DIR=/mnt/nvme1/benchmarks/mlperfep
# export LOOGLE_JSONL=/mnt/nvme1/benchmarks/mlperfep/loogle-longdep-qa.jsonl
bash benchmarks/run-loogle-benchmark.sh l1l2l35-warmup
```

Confirm that the prime requests succeeded and the Mooncake master's log shows stored keys or increased memory use. Then [restart only SGLang with the same L3.5 launcher](../sglang/sglang_launch.md#l1l2-with-remote-mooncake-storage-l35) or wait for outstanding writes and flush the local cache on `gpu-node`:

```bash
curl -fsS -X POST http://127.0.0.1:30000/flush_cache
```

Keep the Mooncake master and Store client running so they retain the primed KV data. Once SGLang is ready, run the same benchmark command with a replay label.

```bash
bash benchmarks/run-loogle-benchmark.sh l1l2l35-replay
```

Repeat the same command for L1 and L1/L2 with distinct labels. The label only affects the output directory. Each run prints its directory and saves the Endpoints report, UTC start and end timestamps, and SGLang counter snapshots. To check TP0 storage hits, set `LOOGLE_RUN` to the replay directory printed by the script:

```bash
grep -H '^sglang:prefill_effective_tokens_total{' "$LOOGLE_RUN/"*.prom |
  grep 'tp_rank="0"' | grep 'mode="storage_hit"'
```

Use one SGLang process for both snapshots. If there is no storage-hit series before replay, the first positive value afterward is the baseline-to-replay increase. If your Endpoints checkout uses different CLI flags, compare `uv run --locked inference-endpoint benchmark online --help` with the linked CLI reference before starting the experiment.

### Capture the readback in Grafana

If you enabled [SGLang scraping](../metrics/README.md#scrape-sglang-and-verify-mooncake-readbacks), use the **SGLang / Mooncake readback** row to align TP0 `storage_hit` activity with **Mooncake TX** and **GPU node RX**. Keep the **Network** row for comparing the prime direction.

In **Mooncake Benchmark**, set **Node** to **All**, open the **Network** row, and select the absolute prime and replay time ranges in turn.

| Phase | Direction to compare |
| --- | --- |
| Prime into an empty pool | `gpunode` **Transmit throughput** lines up with `mooncake` **Receive throughput**. |
| Replay after restarting SGLang | `mooncake` **Transmit throughput** lines up with `gpunode` **Receive throughput**. |

Save a screenshot or share link for each window, along with the TP0 `storage_hit` delta. The increase in storage-hit tokens identifies KV reuse. The paired TX/RX series show the direction of traffic on the link. The interface counters include all traffic, so use the two signals together. Replay can show bursts around individual requests because arrivals are spaced out and a prefix may be served by L1 or L2 again once loaded. If there is traffic but no storage-hit increase, check whether the prime committed data, the pool retained it, and SGLang replayed the same prompts after the restart.

## 8. Summarize each benchmark phase

Run the [Prometheus summary script](summarize-benchmark.py) once per warmup or replay window. Use the actual start and end timestamps, keeping the cache flush outside both windows. Run from the repository root on a machine that can reach Prometheus. The script uses Python's standard library and prints a Markdown table.

```bash
python3 benchmarks/summarize-benchmark.py \
  --prometheus "http://$PROMETHEUS_ADDRESS" \
  --start "2026-12-06T19:11:00Z" \
  --end "2026-12-06T19:16:00Z" \
  --label "L1/L2/L3.5 replay"
```

Set `PROMETHEUS_ADDRESS` to the `host:port` from `config/monitoring.local.env` and replace both example timestamps. Save the printed table with the Endpoints report for each phase. Use the Endpoints report for full-phase TTFT and successful/issued request counts.

Before sharing a phase table, replace the host in each `instance` label with the corresponding example LAN address (`192.0.2.21` for `gpunode`, `192.0.2.23` for `mooncake`), keeping the port. Older Prometheus samples may still contain GPU UUIDs. Assign each card a single alias (`GPU-0` through `GPU-3` in this lab) and reuse that mapping across all phases.

Check scrape success and attempt counts before comparing phases. With one-second scraping, expect roughly one attempt per second per target while Prometheus is running. A success rate of 100% covers the recorded attempts. A low attempt count can indicate a gap. `N/A` indicates no usable query result. Counter totals and rates are Prometheus estimates at the window boundaries, so keep the raw TP0 snapshots for the exact storage-hit delta.
