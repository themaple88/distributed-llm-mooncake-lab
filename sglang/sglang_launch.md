# SGLang Launch Commands

These commands start `gpt-oss-20b` with GPU-only KV caching (L1), GPU and host-memory HiCache (L1/L2), local SSD storage (L1/L2/L3), or remote Mooncake DRAM storage (L3.5). Run the launcher for your configuration from the repo root on `gpu-node`. Stop any existing SGLang instance on port `30000` before switching configurations.

```bash
mkdir -p .run/sglang
```

## L1 only

### Launch script

[View launcher](../scripts/start_sglang_gpt-oss-20b.sh)

```bash
nohup bash scripts/start_sglang_gpt-oss-20b.sh \
  > .run/sglang/start_sglang_gpt-oss-20b.log 2>&1 &
echo "$!" > .run/sglang/sglang.pid
```

## L1/L2 with HiCache

### Launch script

[View launcher](../scripts/start_sglang_gpt-oss-20b-L1L2.sh)

```bash
nohup bash scripts/start_sglang_gpt-oss-20b-L1L2.sh \
  > .run/sglang/start_sglang_gpt-oss-20b-L1L2.log 2>&1 &
echo "$!" > .run/sglang/sglang.pid
```

## L1/L2/L3 with HiCache

Create the directory for the local file-backed L3 cache on the mounted NVMe before starting SGLang. The example uses the default directory. For a cold warmup with an existing cache, export `SGLANG_HICACHE_FILE_BACKEND_STORAGE_DIR` pointing to a fresh, empty directory on the same mount and use that directory for the verification below.

```bash
mkdir -p /mnt/nvme1/sglangL3
```

### Launch script

[View launcher](../scripts/start_sglang_gpt-oss-20b-L1L2L3.sh)

```bash
nohup bash scripts/start_sglang_gpt-oss-20b-L1L2L3.sh \
  > .run/sglang/start_sglang_gpt-oss-20b-L1L2L3.log 2>&1 &
echo "$!" > .run/sglang/sglang.pid
```

### Verify L3 writes

Run this in a second terminal while sending requests or running the benchmark. The NVMe directory should grow as SGLang writes KV pages.

```bash
watch -n 2 du -sh -- "${SGLANG_HICACHE_FILE_BACKEND_STORAGE_DIR:-/mnt/nvme1/sglangL3}"
```

If the startup log shows that SGLang created its cache directory at `/tmp/hicache`, check that the updated launch script exports the NVMe path and restart SGLang. Existing files in `/tmp/hicache` can stay in place when switching to the NVMe directory.

## L1/L2 with remote Mooncake storage (L3.5)

On `gpu-node`, use this launch after the master and DRAM provider are running on `store-node`. Follow the [Mooncake setup guide](../docs/mooncake-setup.md) to install the packages, configure the firewall and check connectivity. Stop any existing SGLang instance on port `30000` before launching.

### Launch script

[View launcher](../scripts/start_sglang_gpt-oss-20b-L1L2L3.5-Mooncake.sh)

```bash
nohup bash scripts/start_sglang_gpt-oss-20b-L1L2L3.5-Mooncake.sh \
  > .run/sglang/start_sglang_gpt-oss-20b-L1L2L3.5-Mooncake.log 2>&1 &
echo "$!" > .run/sglang/sglang.pid
```

### Verify Mooncake access

Replace `10.0.2.11` below with the GPU node’s direct-link address. Verify the address and peer route on both hosts before launching. [Address and route checks](../docs/hardware-setup.md)

```bash
curl -fsS http://10.0.2.11:30000/health
```

Check the startup log for Mooncake initialization on all four TP ranks, then [verify a remote cache hit](../docs/mooncake-setup.md#5-verify-a-remote-hit).

## Stop SGLang

After the benchmark finishes, run the [shutdown helper](../scripts/shutdown-sglang.py) from the repo root on `gpu-node`:

```bash
python3 scripts/shutdown-sglang.py
ss -lntp 'sport = :30000'
```

The helper verifies the server command and log path under `.run/sglang`, sends `SIGTERM`, and waits up to 60 seconds for the server process to exit. If the PID file is missing or stale, it looks for a single matching server. Check that port `30000` has no listener before restarting SGLang or shutting down Mooncake.
