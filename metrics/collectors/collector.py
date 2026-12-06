import argparse
import os
import time
from contextlib import suppress
from itertools import count
from pathlib import Path

import pynvml
from prometheus_client import CollectorRegistry, Gauge, start_http_server
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily

HOST = Path("/host")
DISK = HOST / "nvme"
SYS_PATH = HOST / "sys"
NETWORK = SYS_PATH / "class/net"
CPU_MODES = ("user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal")


def cpu_metrics():
    with (HOST / "stat").open() as source:
        fields = source.readline().split()
    ticks_per_second = os.sysconf("SC_CLK_TCK")
    metric = CounterMetricFamily("benchmark_cpu_seconds", "Host CPU time by mode.", labels=["mode"])
    for mode, ticks in zip(CPU_MODES, fields[1:9], strict=True):
        metric.add_metric([mode], int(ticks) / ticks_per_second)
    yield metric


def dram_metrics():
    fields = dict(line.split(":", 1) for line in (HOST / "meminfo").read_text().splitlines())
    for name, field in (("total", "MemTotal"), ("available", "MemAvailable")):
        yield GaugeMetricFamily(
            f"benchmark_dram_{name}_bytes",
            f"Host DRAM {name} in bytes.",
            value=int(fields[field].split()[0]) * 1024,
        )


def network_metrics():
    interface = os.getenv("NETWORK_INTERFACE")
    if not interface:
        matches = [name for name in ("eno2np1", "enp130s0") if (NETWORK / name).exists()]
        if len(matches) > 1:
            raise RuntimeError("Set NETWORK_INTERFACE to select between the known interfaces")
        if matches:
            interface = matches[0]
        else:
            for name in sorted(os.listdir(NETWORK)):
                candidate = NETWORK / name
                if name != "lo" and (candidate / "device").exists():
                    if (candidate / "operstate").read_text().strip() == "up":
                        interface = name
                        break
            else:
                raise RuntimeError("No active physical interface found. Set NETWORK_INTERFACE.")

    stats = NETWORK / interface / "statistics"
    for direction, filename in (("receive", "rx_bytes"), ("transmit", "tx_bytes")):
        metric = CounterMetricFamily(
            f"benchmark_network_{direction}_bytes",
            f"Bytes counted on the selected host interface ({direction}).",
            labels=["interface"],
        )
        metric.add_metric([interface], int((stats / filename).read_text()))
        yield metric


def disk_metrics():
    device = DISK.stat().st_dev
    device_number = f"{os.major(device)}:{os.minor(device)}"
    try:
        device_path = (SYS_PATH / "dev/block" / device_number).resolve(strict=True)
        fields = (device_path / "stat").read_text().split()
    except FileNotFoundError as error:
        raise RuntimeError("The benchmark mount does not resolve to a host block device") from error

    filesystem = os.statvfs(DISK)
    device_label = [device_path.name]
    for name, blocks in (("size", filesystem.f_blocks), ("available", filesystem.f_bavail)):
        metric = GaugeMetricFamily(
            f"benchmark_disk_{name}_bytes", f"Benchmark filesystem {name} in bytes.", labels=["device"]
        )
        metric.add_metric(device_label, blocks * filesystem.f_frsize)
        yield metric

    for direction, column in (("read", 2), ("written", 6)):
        metric = CounterMetricFamily(
            f"benchmark_disk_{direction}_bytes",
            f"Bytes {direction} on the benchmark block device.",
            labels=["device"],
        )
        # Linux block statistics report sectors in 512-byte units.
        metric.add_metric(device_label, int(fields[column]) * 512)
        yield metric


def gpu_metrics():
    device_count = pynvml.nvmlDeviceGetCount()
    if not device_count:
        raise RuntimeError("NVML returned no GPU devices")

    utilization = GaugeMetricFamily(
        "benchmark_gpu_utilization_ratio", "GPU utilization as a fraction.", labels=["gpu"]
    )
    memory_used = GaugeMetricFamily(
        "benchmark_gpu_memory_used_bytes", "GPU memory used in bytes.", labels=["gpu"]
    )
    memory_total = GaugeMetricFamily(
        "benchmark_gpu_memory_total_bytes", "GPU memory capacity in bytes.", labels=["gpu"]
    )
    temperature = GaugeMetricFamily(
        "benchmark_gpu_temperature_celsius", "GPU temperature in degrees Celsius.", labels=["gpu"]
    )
    power = GaugeMetricFamily("benchmark_gpu_power_watts", "GPU power draw in watts.", labels=["gpu"])

    for index in range(device_count):
        handle = pynvml.nvmlDeviceGetHandleByIndex(index)
        label = [f"GPU-{index}"]
        with suppress(pynvml.NVMLError_NotSupported):
            utilization.add_metric(label, pynvml.nvmlDeviceGetUtilizationRates(handle).gpu / 100.0)
        with suppress(pynvml.NVMLError_NotSupported):
            memory = pynvml.nvmlDeviceGetMemoryInfo(handle)
            memory_used.add_metric(label, memory.used)
            memory_total.add_metric(label, memory.total)
        with suppress(pynvml.NVMLError_NotSupported):
            temperature.add_metric(label, pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU))
        with suppress(pynvml.NVMLError_NotSupported):
            power.add_metric(label, pynvml.nvmlDeviceGetPowerUsage(handle) / 1000.0)

    yield from (utilization, memory_used, memory_total, temperature, power)


class HostCollector:
    def __init__(self, collect_func):
        self.collect_func = collect_func

    def collect(self):
        yield from self.collect_func()


def main():
    collectors = {
        "cpu": cpu_metrics,
        "dram": dram_metrics,
        "network": network_metrics,
        "disk": disk_metrics,
        "gpu": gpu_metrics,
    }
    parser = argparse.ArgumentParser(description="Expose benchmark metrics over HTTP.")
    parser.add_argument("collector", choices=[*collectors, "simulate"])
    parser.add_argument("--port", type=int, default=9101)
    args = parser.parse_args()

    if args.collector == "gpu":
        pynvml.nvmlInit()

    registry = CollectorRegistry()
    if args.collector == "simulate":
        gauge = Gauge("benchmark_simulated_value", "Simulated benchmark value.", registry=registry)
    else:
        registry.register(HostCollector(collectors[args.collector]))

    _, server_thread = start_http_server(args.port, addr="0.0.0.0", registry=registry)
    if args.collector == "simulate":
        for value in count():
            gauge.set(value % 100)
            time.sleep(1)
    else:
        server_thread.join()


if __name__ == "__main__":
    main()
