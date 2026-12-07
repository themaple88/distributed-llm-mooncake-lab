# Distributed LLM KV-Cache Lab

## Experiment scope

Mooncake Store is running as a remote KV-cache extension for SGLang in this two-node lab. The lab serves `gpt-oss-20b` and has completed a warmup, local cache flush, and replay for each configuration: L1/L2 only, L1/L2 with local SSD, and L1/L2 with remote Mooncake.

The core experiment asks whether SGLang can fetch a returning workload’s prompt-prefix KV cache from Mooncake on a separate host once those prefixes are gone from GPU memory and unavailable in local host DRAM. Reusing that KV cache avoids recomputing prefill for the recovered tokens. The benchmark flushes SGLang’s local cache before replay to create that condition and compares prefill reuse, time to first token (TTFT), and resource use across the three configurations.

## Lab topology

| Cache tier | Location | Role |
| --- | --- | --- |
| L1 | GPU VRAM on `gpu-node` | Device KV cache |
| L2 | Host DRAM on `gpu-node` | HiCache host tier |
| L3 | Local NVMe on `gpu-node` | File-backed HiCache extension |
| L3.5 | Mooncake Store DRAM on `store-node` | Remote HiCache extension over direct 10 Gb Ethernet |

SGLang runs on `gpu-node` across four NVIDIA GPUs. In this lab, the remote backend is defined as L3.5. It is configured as an alternative to local L3, so the comparison has three configurations. [Lab hardware, software versions, and network details](docs/hardware-setup.md)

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
