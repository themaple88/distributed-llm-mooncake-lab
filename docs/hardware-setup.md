# Hardware setup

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
| Direct 10 Gb Ethernet | `enp130s0` (`10.0.2.11`) | `eno2np1` (`10.0.2.12`) |
| Switched 1 Gb LAN | `192.0.2.21` | `192.0.2.23` |

Use the direct-link pair in the Mooncake launchers and peer firewall rules. On each host, run `ip route get <peer-direct-IP>` with the other host’s direct-link address. Check that `dev` names the 10 Gb interface and `src` matches the local direct-link address. [Mooncake setup guide](mooncake-setup.md#2-check-routing-and-open-mooncake-ports)

Use the switched-LAN pair in the local monitoring configuration. On `store-node`, run `ip route get <gpu-LAN-IP>` with the GPU node’s LAN address and check that `dev` and `src` identify the local switched-LAN interface. [Monitoring setup](../metrics/README.md)
