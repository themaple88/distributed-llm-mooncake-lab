# HiCache warmup, flush, and replay comparison

On December 6, 2026, the lab ran one warmup and one post-flush replay per configuration. SGLang served `gpt-oss-20b` on `gpu-node` with GPU VRAM (L1) and host DRAM (L2). The two extensions were a file backend on local NVMe (L3) and Mooncake Store DRAM on `store-node` over direct 10 Gb Ethernet (L3.5). Each warmup ran before the local cache flush, leaving the configured backing tier available to replay.

The repository's [LooGLE workload configuration](../benchmarks/loogle-workload.conf) specifies 50 requests at concurrency 1 with a 128-token output cap. The supplied artifacts contain monitoring windows and Grafana captures. They show roughly 608,000–612,000 effective prefill tokens per phase, but carry no matching client completion, output-token, or end-to-end latency reports.

## All six phases

The published summaries use example LAN addresses. The same four GPU aliases (`GPU-0` through `GPU-3`) identify the same four cards across all six phases. They follow the order in the recorded GPU utilization table.

Prefill counts are rounded TP0 Prometheus counter increases. TP0 avoids counting the same work across tensor-parallel ranks. The `input` mode measures newly computed prefill. GPU utilization and power are arithmetic means across four GPUs. All reported scrape targets showed 100% success in all six windows.

| Configuration | Phase | Window (s) | Newly computed | L1 hits | L2 hits | Backend hits | Backend share | GPU util. | GPU W/card |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| L1/L2 | Warmup | 120 | 605,034 | 3,086 | 0 | 0 | 0% | 91.9% | 69.4 |
| L1/L2 | Replay | 118 | 607,478 | 3,098 | 0 | 0 | 0% | 93.8% | 71.2 |
| Local SSD | Warmup | 120 | 605,034 | 3,086 | 0 | 0 | 0% | 91.9% | 69.9 |
| Local SSD | Replay | 49 | 2,052 | 0 | 3,171 | 606,921 | 99.147% | 80.7% | 66.9 |
| Mooncake | Warmup | 119 | 605,057 | 3,086 | 0 | 0 | 0% | 92.7% | 70.4 |
| Mooncake | Replay | 60 | 2,044 | 0 | 3,164 | 605,679 | 99.147% | 65.2% | 58.0 |

| Configuration | Warmup summary | Replay summary | Grafana |
| --- | --- | --- | --- |
| L1/L2 | [Metrics](lab-benchmark-results/results-L1L2Only-warmup.md) | [Metrics](lab-benchmark-results/results-L1L2Only-replay.md) | [Capture](lab-benchmark-results/L1L2Only.png) |
| Local SSD | [Metrics](lab-benchmark-results/results-L1L2withL3LocalSSD-warmup.md) | [Metrics](lab-benchmark-results/results-L1L2withL3LocalSSD-replay.md) | [Capture](lab-benchmark-results/L1L2L3LocalSSD.png) |
| Mooncake | [Metrics](lab-benchmark-results/results-L1L2withL3.5Mooncake-warmup.md) | [Metrics](lab-benchmark-results/results-L1L2withL3.5Mooncake-replay.md) | [Capture](lab-benchmark-results/L1L2L3.5Mooncake.png) |

## Cache and resource behavior

- **L1/L2** recomputed about 99.5% of effective prefill in both phases. The small L1 hit count occurred within each phase, and L2 contributed no measured hits. The replay window was essentially the same length as warmup. Both dedicated cache-link interfaces recorded zero traffic.
- **Local SSD** recomputed prompts during warmup while the monitored NVMe averaged 89.15 MiB/s of writes. On replay, SGLang attributed about 607,000 tokens to the file backend, with zero recorded NVMe reads and 1.47 MiB/s of writes. A still-warm Linux page cache could explain the combination of file-backend hits and zero device reads. These measurements leave physical SSD read performance undetermined. The dedicated cache link stayed idle.
- **Mooncake** received 15.14 GiB from the GPU node during warmup at about 1.09 Gb/s. On replay the direction reversed. Mooncake transmitted 14.85 GiB at 2.13 Gb/s mean, and the GPU node received 14.57 GiB at 2.09 Gb/s mean. The reversal coincided with about 606,000 storage-hit tokens and zero reads on the monitored disks. The Grafana replay tooltip shows 3.15 Gb/s from Mooncake and 2.51 Gb/s into the GPU node at the selected point. These link measurements establish remote readback. Window averages alone leave short bursts and the critical-path bottleneck unresolved.
- **Resource footprint** remained near 14.09 GiB of VRAM per GPU and 92–93 GiB of inference-node DRAM across both phases. Mooncake-node mean DRAM was 7.3–7.4 GiB for the local configurations, 14.45 GiB during Mooncake warmup, and 22.22 GiB during Mooncake replay. These are whole-host measurements. Inference-node CPU during replay averaged 16.95% for L1/L2, 17.04% for SSD, and 20.39% for Mooncake. Mooncake-node replay CPU averaged 0.57%. Mooncake replay had the lowest mean GPU utilization and power, consistent with reduced prefill computation. These measurements leave time spent waiting on remote reads unquantified.

## Replay time and first-token latency

| Configuration | Replay window | Shorter than L1/L2 replay | Grafana TTFT p50 | Grafana TTFT p95 |
| --- | ---: | ---: | ---: | ---: |
| L1/L2 | 118 s | Reference | 1.50 s | 1.95 s |
| Local SSD | 49 s | 58.5% | 94.7 ms | 191 ms |
| Mooncake | 60 s | 49.2% | 301 ms | 391 ms |

The TTFT values are one-minute Grafana histogram estimates at the selected replay points. Full-run latency percentiles, repeatability, client throughput, and decode speed remain unmeasured in these artifacts. Each configuration has one recorded pair.

Mooncake preserved almost the same prefill reuse as the local file backend across the flush and roughly halved the replay window versus recomputing with L1/L2. Local SSD had an 11-second shorter replay window and lower sampled TTFT in this experiment, with possible help from warm filesystem pages. The demonstrated benefit of adding the Mooncake node is reusable KV capacity in remote DRAM with near-unchanged inference-node memory use. The workload represents repeated long prompts on a single inference server. Cross-server sharing and behavior under concurrent load remain open.

# Local SSD and Mooncake benchmark comparison

SGLang served `gpt-oss-20b` at concurrency 8. Local SSD storage uses the file backend on `gpu-node`. Mooncake uses a 32 GiB DRAM pool on `store-node` over the direct 10 Gb Ethernet link.

| Metric | Local SSD recorded run | Mooncake initial run | Mooncake warm replay |
| --- | ---: | ---: | ---: |
| Successful requests | 34 | 34 | 43 |
| Failed or dropped requests | 0 | 0 | 0 |
| Duration (s) | 72.28 | 71.14 | 71.85 |
| Requests/s (reported QPS) | 0.47 | 0.48 | 0.60 |
| Reported TPS (server) | 520.01 | 533.73 | 663.96 |

The initial Mooncake run populated the store. Its master reported 4.88 GB used across 26,676 keys after the run. The warm replay completed nine more requests in a similar duration and delivered about 25% higher request throughput than the initial Mooncake run. The local SSD result comes from the [MLPerf benchmark notes](../benchmarks/mlperf_endpoints.md#5-run-the-performance-benchmark). The Mooncake results come from the December 3, 2026 benchmark logs.

## Cache reuse on the warm replay

The before-and-after SGLang snapshots report the following effective prefill token deltas on TP0. The input delta subtracts the six startup tokens in the baseline. Using TP0 alone avoids counting the same tokens across tensor-parallel ranks.

| Prefill source | Tokens |
| --- | ---: |
| Newly computed | 49,542 |
| L1 GPU cache | 512 |
| L2 host DRAM | 2,112 |
| Mooncake remote DRAM | 160,000 |
| Total | 212,166 |

Mooncake supplied 75.4% of effective prefill tokens during the warm replay. The remote hits avoided prefill recomputation for those tokens, which likely contributed to the throughput gain. The run did not measure prefill latency separately.

The local SSD run has no recorded cache-tier breakdown or matching warm replay. The three runs establish a baseline and verify remote reuse. The December 6 comparison above records the later paired warmup and replay exercises.
