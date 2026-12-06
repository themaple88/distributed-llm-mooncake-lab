# Remote HiCache with Mooncake Store

`gpu-node` serves `gpt-oss-20b` with GPU KV cache (L1) and host DRAM HiCache (L2). SGLang's `mooncake` backend replaces the local SSD-backed L3 with remote DRAM on `store-node`. This is the lab's L3.5 configuration. The Mooncake pool starts empty and its contents are volatile. The Intel GPUs on `store-node` are idle for this setup.

## 1. Install on both Linux hosts

On `gpu-node`, check for an existing Mooncake package in the verified SGLang environment. If no variant is installed, use the CUDA 13 wheel for the current GPU setup. Keep one Mooncake wheel variant per environment. For the initial test, use release `0.3.14` on both hosts. If `gpu-node` already uses another release successfully, match that release when installing the non-CUDA variant on `store-node`.

```bash
source /root/venv-sglang/bin/activate
uv pip list | grep '^mooncake-transfer-engine'
# If no Mooncake variant is installed:
uv pip install 'mooncake-transfer-engine-cuda13==0.3.14'
python -c 'from mooncake.store import MooncakeDistributedStore; print("Mooncake Store import OK")'
```

On `store-node`, use the non-CUDA wheel for the DRAM provider. The default CUDA wheel can install successfully and then fail when importing `mooncake.store` because the host lacks `libcuda.so.1`. If that wheel is already installed, remove it before installing the non-CUDA wheel because both provide the `mooncake` Python module. On Ubuntu, Mooncake lists `libcurl4`, `libibverbs1`, `rdma-core`, `librdmacm1`, `libnuma1`, and `liburing2` as runtime dependencies. [Mooncake installation guide](https://github.com/kvcache-ai/Mooncake/blob/main/docs/source/getting_started/quick-start.md#other-platforms)

```bash
# For a fresh setup only:
uv venv --python 3.12 "$HOME/venv-mooncake"
source "$HOME/venv-mooncake/bin/activate"
# If the default CUDA wheel was installed here:
uv pip uninstall mooncake-transfer-engine
uv pip install 'mooncake-transfer-engine-non-cuda==0.3.14'
command -v mooncake_master
python -c 'from mooncake.store import MooncakeDistributedStore; print("Mooncake Store import OK")'
```

## 2. Check routing and open Mooncake ports

Use `ip -br -4 addr show` on both hosts to identify their direct-link IPs. In your local copies of the [master launcher](../scripts/start-mooncake-master.sh), [Store client launcher](../scripts/start-mooncake-store-client.sh), and [SGLang Mooncake launcher](../scripts/start_sglang_gpt-oss-20b-L1L2L3.5-Mooncake.sh), replace every `10.0.2.11` with the direct-link IP of `gpu-node` and every `10.0.2.12` with that of `store-node`. Use the same substitutions in the routing, firewall, and connectivity commands below. Keep machine-specific edits local.

On `store-node`, run `ip route get 10.0.2.11` and check that the route shows `src 10.0.2.12`. On `gpu-node`, run `ip route get 10.0.2.12` and check for `src 10.0.2.11`. Use the interface after `dev` in each output.

On `store-node`, allow TCP `50051` (master RPC), `8080` (HTTP metadata), and `16000–16031` (Transfer Engine) from `gpu-node` on the direct interface. For UFW, set `iface` to the actual interface name before running these commands. With another firewall, apply equivalent rules.

```bash
iface=REPLACE_WITH_10G_INTERFACE
for port in 50051 8080 16000:16031; do
  sudo ufw allow in on "$iface" from 10.0.2.11 to 10.0.2.12 port "$port" proto tcp
done
```

If `gpu-node` blocks incoming peer connections, allow its Transfer Engine range on the direct interface as well. Apply this on `gpu-node` using its own interface name. The existing SGLang API rule for TCP `30000` is separate.

```bash
iface=REPLACE_WITH_10G_INTERFACE
sudo ufw allow in on "$iface" from 10.0.2.12 to 10.0.2.11 port 16000:16031 proto tcp
```

The launches below select this range for the classic Transfer Engine. Check actual listen ports with `sudo ss -ltnp` after launch. If the installed wheel uses a different range, check its logs and supported settings before adjusting the peer-scoped rules.

## 3. Start the master and DRAM provider on store-node

On `store-node`, run the [master launcher](../scripts/start-mooncake-master.sh) and [Store client launcher](../scripts/start-mooncake-store-client.sh) from the repo root. Logs and PID files go in `.run/mooncake`.

```bash
cd ~/git/mooncake-test
mkdir -p .run/mooncake
nohup bash scripts/start-mooncake-master.sh > .run/mooncake/start-mooncake-master.log 2>&1 &
echo "$!" > .run/mooncake/mooncake-master.pid
```

Once the master log reports `service_ready=true`, start the Store client in the background.

```bash
nohup bash scripts/start-mooncake-store-client.sh > .run/mooncake/start-mooncake-store-client.log 2>&1 &
echo "$!" > .run/mooncake/mooncake-store-client.pid
```

Check for `Mooncake Store registered 32 GiB` in the Store client log. On the next master report, expect `Clients: 1` and `Mem Storage: 0 B / 32.00 GB` for the empty pool.

To shut down Mooncake, [stop SGLang](../sglang/sglang_launch.md#stop-sglang) first if it is using the pool. Run the [shutdown helper](../scripts/shutdown-mooncake.py) as the same user who started Mooncake:

```bash
python3 scripts/shutdown-mooncake.py
```

If a PID file is missing or stale, the helper looks for processes that match the launcher command and log path. It sends `SIGTERM` to the Store client and waits for it to exit before signaling the master. The provider launcher calls `store.close()` and logs `Mooncake Store closed`. For a deregistration test with the master still running, pass `--provider-only` and verify the released capacity in the master's next report. To stop an instance started with the previous log location, pass `--runtime-dir /root/mooncake`.

`MC_TCP_BIND_ADDRESS` selects the direct-link address for the Transfer Engine. Keep it alongside the `local_hostname` argument in `store.setup(...)`. If SGLang reports a TCP lane timeout to `192.0.2.23`, check the export in the Store client script, restart the Store client, and wait for its 32 GiB segment to register before relaunching SGLang.

From `gpu-node`, run `nc -vz 10.0.2.12 50051` and `nc -vz 10.0.2.12 8080`. Check the provider log or `ss` on `store-node` for its TCP data port and test that port with `nc -vz` as well.

## 4. Switch SGLang to Mooncake on gpu-node

Drain traffic and stop the instance serving on port `30000`, then run the Mooncake-backed launcher from the repo root on `gpu-node`. See the [SGLang launch guide](../sglang/sglang_launch.md) for the other configurations.

```bash
mkdir -p .run/sglang
nohup bash scripts/start_sglang_gpt-oss-20b-L1L2L3.5-Mooncake.sh \
  > .run/sglang/start_sglang_gpt-oss-20b-L1L2L3.5-Mooncake.log 2>&1 &
echo "$!" > .run/sglang/sglang.pid
```

The script sets `global_segment_size` to zero so `gpu-node` uses the remote pool without contributing memory. Check the startup log for successful Mooncake initialization on all TP ranks and verify `curl -fsS http://10.0.2.11:30000/health`. If startup fails, restore service with the verified local L3 launch.

## 5. Verify a remote hit

Follow [Verify Mooncake cache hits](../benchmarks/mlperf_endpoints.md#6-verify-mooncake-cache-hits) to measure remote KV reuse during an MLPerf Endpoints replay. Record the SGLang prefetch policy with comparative benchmark results.

[Mooncake Store deployment guide](https://github.com/kvcache-ai/Mooncake/blob/main/docs/source/deployment/mooncake-store-deployment-guide.md) · [SGLang Mooncake backend guide](https://github.com/sgl-project/sglang/blob/main/python/sglang/srt/mem_cache/storage/mooncake_store/README.md) · [Transfer Engine port allocation](https://github.com/kvcache-ai/Mooncake/blob/main/mooncake-transfer-engine/src/transfer_metadata_plugin.cpp)
