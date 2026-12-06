#!/usr/bin/env python3
"""Print a Markdown summary of one benchmark phase from Prometheus."""

import argparse
from datetime import datetime, timezone
import json
import math
import sys
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen


GIB = 1024**3
MIB = 1024**2
JOBS = 'up{job=~"mooncake-metrics|gpunode-metrics|sglang"}'
PREFILL = 'sglang:prefill_effective_tokens_total{job="sglang",tp_rank="0"}'
STORAGE = 'sglang:prefill_effective_tokens_total{job="sglang",tp_rank="0",mode="storage_hit"}'


def timestamp(text):
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if value.utcoffset() is None:
            raise ValueError
        return value.astimezone(timezone.utc)
    except ValueError:
        raise argparse.ArgumentTypeError("use an ISO 8601 timestamp with a timezone") from None


def query(url, end, expression):
    params = urlencode({"query": expression, "time": end.isoformat()})
    with urlopen(f"{url.rstrip('/')}/api/v1/query?{params}", timeout=30) as response:
        payload = json.load(response)
    if payload.get("status") != "success" or payload["data"]["resultType"] != "vector":
        raise ValueError(payload.get("error", "Expected a Prometheus instant vector"))
    for warning in payload.get("warnings", []):
        print(f"Prometheus warning: {warning}", file=sys.stderr)
    return [(item["metric"], float(item["value"][1])) for item in payload["data"]["result"]]


def metrics(window, seconds):
    cpu = f"sum by (node, instance) (increase(benchmark_cpu_seconds_total[{window}]))"
    idle = (
        'sum by (node, instance) (increase(benchmark_cpu_seconds_total{mode="idle"}'
        f"[{window}]))"
    )
    prefill = f"sum by (mode) (increase({PREFILL}[{window}]))"
    storage = f"sum(increase({STORAGE}[{window}]))"
    return [
        ("CPU non-idle mean", "%", f"100 * (1 - {idle} / {cpu})"),
        ("DRAM used mean", "GiB", (
            f"(avg_over_time(benchmark_dram_total_bytes[{window}])"
            f" - avg_over_time(benchmark_dram_available_bytes[{window}])) / {GIB}"
        )),
        ("GPU utilization mean", "%", f"100 * avg_over_time(benchmark_gpu_utilization_ratio[{window}])"),
        ("VRAM used mean", "GiB", f"avg_over_time(benchmark_gpu_memory_used_bytes[{window}]) / {GIB}"),
        ("VRAM used peak", "GiB", f"max_over_time(benchmark_gpu_memory_used_bytes[{window}]) / {GIB}"),
        ("GPU temperature mean", "°C", f"avg_over_time(benchmark_gpu_temperature_celsius[{window}])"),
        ("GPU power mean", "W", f"avg_over_time(benchmark_gpu_power_watts[{window}])"),
        ("Network RX total", "GiB", f"increase(benchmark_network_receive_bytes_total[{window}]) / {GIB}"),
        ("Network TX total", "GiB", f"increase(benchmark_network_transmit_bytes_total[{window}]) / {GIB}"),
        ("Network RX mean", "Gb/s", f"increase(benchmark_network_receive_bytes_total[{window}]) * 8 / {seconds} / 1e9"),
        ("Network TX mean", "Gb/s", f"increase(benchmark_network_transmit_bytes_total[{window}]) * 8 / {seconds} / 1e9"),
        ("Disk read mean", "MiB/s", f"increase(benchmark_disk_read_bytes_total[{window}]) / {seconds} / {MIB}"),
        ("Disk write mean", "MiB/s", f"increase(benchmark_disk_written_bytes_total[{window}]) / {seconds} / {MIB}"),
        ("TP0 prefill by mode", "tokens", prefill),
        ("TP0 storage-hit share", "%", f"100 * ({storage} or vector(0)) / sum({prefill})"),
        ("Scrape success", "%", f"100 * avg_over_time({JOBS}[{window}])"),
        ("Scrape attempts", "samples", f"count_over_time({JOBS}[{window}])"),
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prometheus", required=True, help="Base URL of Prometheus")
    parser.add_argument("--start", required=True, type=timestamp)
    parser.add_argument("--end", required=True, type=timestamp)
    parser.add_argument("--label", default="Benchmark phase")
    args = parser.parse_args()

    milliseconds = round((args.end - args.start).total_seconds() * 1000)
    if milliseconds <= 0:
        parser.error("--end must be later than --start")
    window = f"{milliseconds}ms"
    seconds = milliseconds / 1000

    rows = []
    try:
        for name, unit, expression in metrics(window, seconds):
            samples = query(args.prometheus, args.end, expression)
            for labels, value in samples or [({}, math.nan)]:
                detail = " / ".join(
                    labels[key] for key in ("node", "instance", "interface", "device", "gpu", "mode") if key in labels
                ) or "—"
                formatted = format(value, ",.4f").rstrip("0").rstrip(".") if math.isfinite(value) else "N/A"
                rows.append((name, detail, formatted, unit))
    except (URLError, TimeoutError, ValueError, KeyError) as error:
        parser.exit(1, f"Prometheus query failed: {error}\n")

    print(f"### {args.label}\n")
    print(f"{args.start.isoformat()} to {args.end.isoformat()} ({seconds:g} s)\n")
    print("| Metric | Series | Value | Unit |")
    print("| --- | --- | ---: | --- |")
    for row in rows:
        print("| " + " | ".join(value.replace("|", r"\|") for value in row) + " |")


if __name__ == "__main__":
    main()
