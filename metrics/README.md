# Benchmark metrics

Use the same repository checkout and [collector Compose file](collectors/compose.yml) on both Ubuntu hosts. Install Docker Engine and the Compose plugin on both hosts. [Docker on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)

| Collector | Port | Data |
| --- | --- | --- |
| CPU | 9101 | Aggregate CPU time by mode from Linux procfs |
| DRAM | 9102 | Host memory total and available from Linux procfs |
| Network | 9103 | RX and TX bytes on the configured direct-link interface |
| Disk | 9104 | Filesystem capacity from `statvfs()` and read/write bytes from `/sys/dev/block/<major>:<minor>/stat` for the configured benchmark mount |
| GPU | 9105 | NVIDIA utilization, VRAM, temperature, and power from NVML via `nvidia-ml-py`, labeled by device index (`GPU-0` through `GPU-3` in this lab) |

Prometheus scrapes the switched LAN addresses every second. The network collector reads host sysfs counters for the selected interface and counts all traffic on it. Linux DRAM metrics report capacity and availability.

## Collectors

### NVIDIA prerequisites on the GPU node

Before starting Compose with `--profile gpu`, run `nvidia-smi` on the host and confirm it lists the GPU. Install the `nvidia-container-toolkit` package using NVIDIA's Ubuntu instructions, then verify the installation with `nvidia-ctk --version`. [NVIDIA Container Toolkit installation](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)

Configure the toolkit for Docker, restart Docker, and confirm the test container lists the GPU. Restarting Docker can interrupt running containers on the GPU node. The `ubuntu22.04` suffix specifies the container image's Ubuntu release and works on an Ubuntu 26.04 host. [NVIDIA Docker setup and verification](https://docs.nvidia.com/cosmos/cds/latest/docker-compose-prerequisites.html)

```bash
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
sudo docker run --rm --gpus all nvidia/cuda:11.8.0-base-ubuntu22.04 nvidia-smi
```

If Docker reports `could not select device driver "nvidia" with capabilities: [[gpu]]`, verify that `nvidia-ctk --version` succeeds and that you configured and restarted the Docker daemon used by Compose.

### Configure each collector host

From the repository root, copy the template for each host and set `NETWORK_INTERFACE` to its direct 10 Gb interface and `BENCHMARK_DISK_MOUNT` to its mounted benchmark filesystem.

**Mooncake node (`store-node`)**

```bash
cp --update=none config/mooncake.env.example config/mooncake.local.env
```

**GPU node (`gpu-node`)**

```bash
cp --update=none config/gpunode.env.example config/gpunode.local.env
```

### Start and stop collectors around a benchmark

Start Docker with `sudo systemctl start docker` on each host and confirm that the benchmark filesystem is mounted. Run the corresponding collector commands from the repository root.

After changing collector code or dependencies, add `--build` to `up -d` on both hosts to rebuild the shared collector image.

| Host | Start | Stop |
| --- | --- | --- |
| Mooncake node (`store-node`) | `docker compose --env-file config/mooncake.local.env -f metrics/collectors/compose.yml up -d` | `docker compose --env-file config/mooncake.local.env -f metrics/collectors/compose.yml down` |
| GPU node | `docker compose --env-file config/gpunode.local.env -f metrics/collectors/compose.yml --profile gpu up -d` | `docker compose --env-file config/gpunode.local.env -f metrics/collectors/compose.yml --profile gpu down` |

The Compose mappings publish TCP 9101–9104 on both hosts and 9105 on the GPU node. Permit the Mooncake node (`store-node`) to reach those ports on the switched LAN. Start the monitoring stack on that node using the instructions below. Confirm that all nine endpoints are **Up** in the Grafana **Collector scrape status** panel or in Prometheus at `/targets` before starting the benchmark. For a failing endpoint, use the collector Compose command with `logs <service>` in place of `up -d`. Leave Prometheus and the collectors up through the final scrape, then stop the collectors. Stop the monitoring stack when you are done collecting and viewing data.

For one-second network rates, query `irate(benchmark_network_receive_bytes_total[3s])` and `irate(benchmark_network_transmit_bytes_total[3s])` at `/query` on the configured Prometheus web address. Each series is in bytes per second. To see traffic per endpoint, keep the `node` label. Both ends observe the same link, so adding across nodes counts the same traffic twice.

### Run the Gauge template

After building with Compose, run the shared image in simulation mode. Choose any free port and use the same value for the mapping and the Python argument.

```bash
docker run --rm -p 9199:9199 mooncake-benchmark-collector:1 simulate --port 9199
# In another terminal
curl -fsS http://localhost:9199/metrics
```

## Monitoring

### Set up Prometheus and Grafana on the Mooncake node (based for monitoring)

The [monitoring Compose file](monitoring/compose.yml) runs both services on `store-node`. Grafana connects to `http://prometheus:9090` over the Compose network. Prometheus retains 30 days of samples. Grafana creates its own SQLite database at startup for users, preferences, and dashboard state. The [benchmark dashboard JSON](../config/grafana/dashboards/mooncake-benchmark.json) lives in Git and is loaded automatically.

Copy the [monitoring env template](../config/monitoring.env.example) and the [Prometheus scrape template](../config/prometheus.yml.example) on `store-node`. In `config/prometheus.local.yml`, replace every `192.0.2.21` with the GPU node’s switched-LAN address, including the SGLang target on port 30000. Replace every `192.0.2.23` with the store node’s switched-LAN address, including the Prometheus bind address in `config/monitoring.local.env`. Keep the `mooncake` and `gpunode` node labels used by the dashboard. After startup, open Prometheus at `/targets` and verify that all nine collectors and the SGLang endpoint show **UP** at the expected LAN addresses. [Address and route checks](../docs/hardware-setup.md)

```bash
cp --update=none config/monitoring.env.example config/monitoring.local.env
cp --update=none config/prometheus.yml.example config/prometheus.local.yml
```

Set these values in `config/monitoring.local.env`.

| Setting | Value |
| --- | --- |
| `PROMETHEUS_DATA_DIR` | `/mnt/nvme2/prometheus`, the Prometheus database directory on the monitoring SSD. |
| `PROMETHEUS_WEB_ADDRESS` | The Mooncake node's bind address and port for the Prometheus UI, such as `192.0.2.23:9090` with your actual LAN IP. |
| `GRAFANA_DATA_DIR` | `/mnt/nvme2/grafana`, a separate directory on the mounted monitoring SSD. |
| `GRAFANA_WEB_ADDRESS` | `127.0.0.1:3000` for local or SSH-tunneled access. Set the Mooncake node's LAN IP and port here for direct access on your trusted LAN. |
| `GRAFANA_ADMIN_PASSWORD` | A strong initial password for the `admin` account. Set it as a single-quoted value in the local env file to keep characters such as `$` literal. Once Grafana has initialized its database, manage the password in Grafana. |

Use absolute data paths with the monitoring SSD mount point as their parent. From the repository root, prepare both directories and pull the images. The mount checks prevent this step from creating the directories on the root filesystem if the SSD is missing.

```bash
sudo systemctl start docker &&
. ./config/monitoring.local.env &&
test -n "${PROMETHEUS_DATA_DIR:-}" &&
test -n "${GRAFANA_DATA_DIR:-}" &&
test -f config/prometheus.local.yml &&
mountpoint -q "$(dirname "$PROMETHEUS_DATA_DIR")" &&
mountpoint -q "$(dirname "$GRAFANA_DATA_DIR")" &&
  sudo install -d -o 65534 -g 65534 -m 0750 "$PROMETHEUS_DATA_DIR" &&
  sudo install -d -o 472 -g 472 -m 0750 "$GRAFANA_DATA_DIR" &&
  sudo docker compose --env-file config/monitoring.local.env -f metrics/monitoring/compose.yml pull
```

### Start and stop monitoring on demand

**Start Docker on the Mooncake node (based for monitoring) first. Prometheus must be running for every query, including historical queries, and Grafana must be running to display the dashboard.** Run this from the repository root before a benchmark or when you want to view saved data.

```bash
sudo systemctl start docker &&
. ./config/monitoring.local.env &&
test -n "${PROMETHEUS_DATA_DIR:-}" &&
test -n "${GRAFANA_DATA_DIR:-}" &&
mountpoint -q "$(dirname "$PROMETHEUS_DATA_DIR")" &&
mountpoint -q "$(dirname "$GRAFANA_DATA_DIR")" &&
  sudo docker compose --env-file config/monitoring.local.env -f metrics/monitoring/compose.yml up -d
```

After the final scrape and when you are done viewing the dashboard, stop both services.

```bash
sudo docker compose --env-file config/monitoring.local.env -f metrics/monitoring/compose.yml stop
```

Both databases stay on the mounted SSD. Prometheus collects no samples while stopped, so dashboard time ranges spanning that period can show gaps. The collectors can stay stopped while you view saved data.

### View a benchmark in Grafana

1. Open Grafana at the configured `GRAFANA_WEB_ADDRESS`. With the default loopback bind, run `ssh -L 3000:127.0.0.1:3000 <user>@store-node` on your workstation, substituting your SSH username and the store node’s reachable hostname or LAN address. Open `http://localhost:3000` in your browser.
2. Sign in as `admin` with the initial password you set. In **Dashboards**, open **Mooncake → Mooncake Benchmark**. The Prometheus data source and all queries are preconfigured.
3. Set **Node** to **All**, **Mooncake**, or **GPU node**. The dashboard shows collector status, CPU, DRAM, network, disk, GPU, and SGLang readback analysis. GPU and SGLang panels use metrics from the GPU node.
4. For a live run, select **Last 15 minutes** and enable **5s** refresh. For a finished run, enter its exact start and end in the time picker and turn off refresh. Use **Share** to copy a link with the selected time range.

To change the shared benchmark dashboard, update its JSON in Git. To make a personal variant in Grafana, use **Save as copy**. UI-created dashboards persist in the Grafana data directory.

If the dashboard loads but the panels show a data source error, check both services with the monitoring Compose command and `ps` or `logs prometheus grafana` in place of `up -d`. If the panels are empty during a live run, check the node filter, time range, and Prometheus `/targets`. [Grafana dashboard controls](https://grafana.com/docs/grafana/latest/dashboards/use-dashboards/)

### Scrape SGLang and verify Mooncake readbacks

The [L3.5 launcher](../scripts/start_sglang_gpt-oss-20b-L1L2L3.5-Mooncake.sh) already enables SGLang metrics on `gpu-node:30000`. Permit the monitoring node to reach TCP port `30000` on the GPU node's switched LAN address. Keep the benchmark client on `gpu-node` using loopback so its HTTP traffic stays off the direct link.

The scrape template includes the `sglang` job. If you already have `config/prometheus.local.yml`, add this job once under its existing `scrape_configs:` list. Replace the example IP with the GPU node's switched LAN IP.

```yaml
  - job_name: sglang
    metrics_path: /metrics
    static_configs:
      - targets:
          - "192.0.2.21:30000"
        labels:
          node: gpunode
```

From the repo root on the monitoring node, validate the config and recreate Prometheus to load it. This briefly interrupts scrapes and keeps the existing database on the SSD. Run while the monitoring SSD is mounted.

```bash
sudo docker compose --env-file config/monitoring.local.env -f metrics/monitoring/compose.yml \
  run --rm --no-deps --entrypoint /bin/promtool prometheus check config /etc/prometheus/prometheus.yml &&
sudo docker compose --env-file config/monitoring.local.env -f metrics/monitoring/compose.yml \
  up -d --no-deps --force-recreate prometheus
```

With SGLang running, check that `sglang` is **UP** in Prometheus `/targets`. Then open **Mooncake Benchmark → SGLang / Mooncake readback**, set **Node** to **All**, and select the replay window.

| Panel | What to look for |
| --- | --- |
| **Prefill tokens by cache tier** | `storage_hit` activity on TP0 shows tokens served from Mooncake with the L3.5 launcher. `device_hit` and `host_hit` show local reuse and `input` shows newly computed prefill. |
| **Storage-hit share of prefill (1m)** | The fraction of effective prefill tokens served from storage over the preceding minute. |
| **Mooncake readback direction** | Look for coincident **Mooncake TX** and **GPU node RX** bursts during `storage_hit` activity. Each interface counter includes all traffic on that link. |
| **Time to first token (1m)** | Compare server-side p50 and p95 TTFT across prime and replay windows. Sparse runs can give noisy percentiles. |

Keep the [before/after counter snapshots in the LooGLE procedure](../benchmarks/mlperf_endpoints.md#7-run-a-loogle-mooncake-readback-test) for the run total. If the target is up and the tier panel is empty, generate a request and check that the installed SGLang exposes `sglang:prefill_effective_tokens_total` with a `tp_rank="0"` series. [SGLang production metrics](https://github.com/sgl-project/sglang/blob/main/docs/docs/references/production_metrics.mdx)
