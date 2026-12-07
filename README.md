# Distributed LLM KV-Cache Lab

Before a language model can answer a question about a long document, it processes the tokens in the prompt. During this *prefill* step, it saves each token’s attention keys and values in a key-value (KV) cache. When a follow-up question involves the same document, the model can reuse cached entries for the prefix the two prompts share and return the first token of the new answer sooner.

On a busy inference server, new requests can push an earlier document’s KV cache out of GPU and host memory before a user asks a follow-up question. This two-node lab tests whether retrieving that cache from Mooncake Store on a second machine is faster than processing the shared prompt again.

In the recorded benchmark, SGLang recovered about 606,000 prompt tokens’ worth of KV cache from Mooncake Store over Ethernet. The replay window was 60 seconds, compared with 118 seconds using GPU and host memory alone.

## Experiment scope

SGLang serves `gpt-oss-20b` on one four-GPU host. The benchmark runs the same LooGLE prompts under three cache configurations. The baseline uses GPU memory and host DRAM. The second adds a file cache on the inference host’s NVMe SSD. The third uses Mooncake Store on the other host, reached over a direct 10 Gb/s Ethernet link.

For each configuration, the benchmark warms the cache, flushes SGLang’s GPU and host-memory caches, then replays the prompts with the backing tier still available when configured. SGLang’s counters show how many prompt tokens each tier served and how many needed fresh prefill. The comparison also tracks time to first token (TTFT), replay duration, and resource use on both hosts. During Mooncake replay, traffic from the store node back to the GPU node provides a separate check on remote reads.

## Lab topology

| Cache tier | Location | Role |
| --- | --- | --- |
| L1 | GPU VRAM on `gpu-node` | Device KV cache |
| L2 | Host DRAM on `gpu-node` | HiCache host tier |
| L3 | Local NVMe on `gpu-node` | File-backed HiCache extension |
| L3.5 | Mooncake Store DRAM on `store-node` | Remote HiCache extension over direct 10 Gb Ethernet |

SGLang runs on `gpu-node` across four NVIDIA GPUs. In this lab, the remote backend is defined as L3.5. It is configured as an alternative to local L3, so the comparison has three configurations. [Lab hardware, software versions, and network details](docs/hardware-setup.md)

<a href="docs/lab-architecture.svg"><img src="docs/lab-architecture.svg" width="100%" alt="SGLang writes KV pages to Mooncake over the direct 10 Gb/s link and reads them back during replay. Prometheus scrapes metrics over the switched 1 Gb/s LAN, and Grafana queries Prometheus."></a>

<p align="center">
  <a href="lab-pictures/both-nodes.jpg"><img src="lab-pictures/both-nodes-readme.jpg" width="480" alt="Two cyan-lit lab machines: a white tower on the lower shelf of a cart at left and a black tower on a table at right."></a>
</p>

*The photo shows the nodes in reverse order from the diagram. The white `store-node` on the left has 512 GB of installed RAM. This benchmark allocated 32 GiB to Mooncake Store, leaving room for a larger KV-cache pool as workloads grow. The black `gpu-node` on the right runs SGLang across four RTX 5060 Ti 16 GB GPUs.*

## Setting up the lab

1. Clone this repository on both Ubuntu hosts. On each host, run `chmod +x scripts/*.sh scripts/*.py` from the repository root. Identify your direct-link and switched-LAN addresses before using the example IPs in the launchers and monitoring configuration. [Address and route checks](docs/hardware-setup.md#address-and-route-checks)
2. Install SGLang and verify CUDA on `gpu-node`. [Installation guide](docs/installation.md)
3. Configure the direct link and start the Mooncake master and DRAM provider on `store-node`. Configure SGLang on `gpu-node` to use Mooncake and verify a remote hit. [Mooncake setup](docs/mooncake-setup.md)
4. Deploy the collectors on both hosts and run Prometheus and Grafana on `store-node`. [Monitoring setup](metrics/README.md)

## Running the Benchmark and performing comparison

1. Launch SGLang with L1/L2 only, L1/L2 plus local SSD, or L1/L2 plus remote Mooncake. Run one configuration at a time. [SGLang launch guide](sglang/sglang_launch.md)
2. Run the same MLPerf Endpoints LooGLE workload in each phase. The shared configuration uses 50 requests at concurrency 1 with a 128-token output cap. [Benchmark workflow](benchmarks/mlperf_endpoints.md#7-run-a-loogle-mooncake-readback-test) · [Workload configuration](benchmarks/loogle-workload.conf)
3. For each configuration, warm up, allow any backing-tier writes to finish, flush SGLang's local cache, and replay the same prompts. Preserve the configured backing tier between phases. Confirm the request results and keep the flush outside the measurement windows. [Phase reporting](benchmarks/mlperf_endpoints.md#8-summarize-each-benchmark-phase)
4. Check TP0 prefill tokens by tier and the Grafana TTFT panel. For Mooncake, confirm that traffic reverses from GPU-node transmit during warmup to Mooncake transmit during replay.

## Results - December 6, 2026

| Configuration | Warmup → replay window | Replay backend-hit share | Replay TTFT p50 / p95 |
| --- | ---: | ---: | ---: |
| L1/L2 only | 120 → 118 s | 0% | 1.50 / 1.95 s |
| L1/L2 + local SSD | 120 → 49 s | 99.15% | 94.7 / 191 ms |
| L1/L2 + Mooncake | 119 → 60 s | 99.15% | 301 / 391 ms |

Mooncake served about 606,000 prefill tokens after the local flush and sent 14.85 GiB toward the inference node during replay. The replay window was 49% shorter than L1/L2 alone, while inference-node DRAM and VRAM stayed near their baseline levels. The local file backend had the shortest replay and lowest sampled TTFT. It registered zero physical reads on the monitored NVMe during replay, so filesystem page-cache reuse may have contributed.

TTFT values are one-minute Grafana estimates at the selected replay points. Each configuration has one recorded warmup and replay. The artifacts establish cache reuse and observed timing for this workload. Client throughput and full-run latency percentiles are unavailable for these runs. [Detailed comparison, six phase summaries, and Grafana captures](results-analysis/cache-backend-comparison.md)

## Development timeline

The private lab history through the December 6 benchmark write-up records 23 commits, including two merges, across five calendar days in 2026.

| Date | Dec 2 | Dec 3 | Dec 4 | Dec 5 | Dec 6 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Commits | 5 | 2 | 5 | 5 | 6 |

## License

[Repository license](LICENSE)
