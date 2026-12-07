# Lab hardware and software

## Hardware and network

| `gpu-node` · SGLang inference | `store-node` · Mooncake Store |
| --- | --- |
| [![Angled view through the black GPU tower’s side panel, showing the GeForce cards and liquid cooler.](../lab-pictures/gpu-node-preview.jpg)](../lab-pictures/gpu-node-pic2.jpg) | [![Side view of the white store tower, showing the air cooler and Intel Arc cards.](../lab-pictures/store-node-preview.jpg)](../lab-pictures/mooncake-node-pic1.jpg) |

The hostnames and IPv4 addresses below are examples. On each Ubuntu host, run `ip -br -4 addr show` and record the interface and IPv4 address for each link. Use the address without its CIDR suffix (such as `/24`) in the launchers and URLs.

| Component | Setup 1 — `gpu-node` | Setup 2 — `store-node` |
| --- | --- | --- |
| Role | SGLang inference and local HiCache benchmarks | Mooncake Store DRAM provider |
| Operating system | Ubuntu 26.04.1 LTS (Resolute Raccoon) | Ubuntu 26.04.1 LTS (Resolute Raccoon) |
| CPU | Intel Core Ultra 7 270K Plus | AMD EPYC 7402P |
| CPU cores | 24 (8 performance, 16 efficiency) | 24 |
| Motherboard | MSI MEG Z890 ACE | ASRock Rack ROME8D-2T |
| DRAM | 192 GB DDR5 (4 × 48 GB, 5200 MT/s) | 512 GB ECC DDR4 (8 × 64 GB, 3200 MT/s) |
| GPUs | 4 × NVIDIA RTX 5060 Ti 16 GB, PCIe 5.0 ×4 each | 4 × Intel Arc Pro B70 32 GB, PCIe 4.0 ×16 each, unused for this project |
| NVMe SSD | Intel P4610 | Intel P4610 |
| NVMe mount point | `/mnt/nvme1` | `/mnt/nvme1` |

### Network topology

| Link | GPU node example IP | Store node example IP | Traffic |
| --- | --- | --- | --- |
| 10 Gb/s Ethernet, direct node-to-node cable | `10.0.2.11` | `10.0.2.12` | Mooncake KV-cache writes from the GPU node to the store node during warmup, and reads back to the GPU node during replay. |
| 1 Gb/s Ethernet, switched LAN | `192.0.2.21` | `192.0.2.23` | Prometheus on the store node scrapes the collectors on both nodes and the SGLang metrics endpoint on the GPU node using their LAN addresses. |

Set `NETWORK_INTERFACE` in each node’s local collector configuration to the interface on the **10 Gb/s direct link**. The collector measures traffic on that link, while Prometheus fetches those measurements using the **1 Gb/s LAN** addresses.

## Software versions

| Component | `gpu-node` | `store-node` |
| --- | --- | --- |
| Python | `3.12.16` (SGLang environment) | `3.12.14` (Mooncake environment) |
| SGLang | `1.0.1.dev20261202+gd41c86fbca` | — |
| Mooncake Transfer Engine | `mooncake-transfer-engine-cuda13==0.3.14` | `mooncake-transfer-engine-non-cuda==0.3.14` |
| PyTorch | `2.14.1+cu130` (CUDA build `13.0`) | — |
| NVIDIA driver | `595.112.07` | — |
| CUDA compiler (`nvcc`) | CUDA Toolkit release `13.3`, compiler `V13.3.73`, build `cuda_13.3.r13.3/compiler.38244171_0` | — |
| NVIDIA Container Toolkit CLI (`nvidia-ctk`) | `1.20.2`, commit `adbd28c39b60f8eb7e03115b5ac61e58703f0ce7` | — |

The benchmark client ran MLCommons Endpoints on `gpu-node` at commit [`fcb4c51d40959ac118e77dfc2bf03699c5e9eaea`](https://github.com/mlcommons/endpoints/commit/fcb4c51d40959ac118e77dfc2bf03699c5e9eaea). Use that revision to reproduce the client side of the [benchmark workflow](../benchmarks/mlperf_endpoints.md).

## Address and route checks

Use the direct-link pair in the Mooncake launchers and peer firewall rules. On each host, run `ip route get <peer-direct-IP>` with the other host’s direct-link address. Check that `dev` names the 10 Gb interface and `src` matches the local direct-link address. [Mooncake setup guide](mooncake-setup.md#2-check-routing-and-open-mooncake-ports)

Use the switched-LAN pair in the local monitoring configuration. On `store-node`, run `ip route get <gpu-LAN-IP>` with the GPU node’s LAN address and check that `dev` and `src` identify the local switched-LAN interface. [Monitoring setup](../metrics/README.md)
