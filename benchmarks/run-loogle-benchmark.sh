#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 || ! "${1:-}" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]]; then
  printf 'Usage: bash %s RUN_LABEL\n' "$0" >&2
  exit 2
fi

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
MLPERF_DIR="${MLPERF_DIR:-$repo_root/benchmarks/mlperfep}"
source "$repo_root/benchmarks/loogle-workload.conf"

if [[ ! -f "$MLPERF_DIR/endpoints/pyproject.toml" ]]; then
  printf 'Endpoints checkout not found at %s. Set MLPERF_DIR to the parent of your endpoints checkout.\n' \
    "$MLPERF_DIR/endpoints" >&2
  exit 1
fi
if [[ ! -f "$LOOGLE_JSONL" || ! -s "$LOOGLE_JSONL" || ! -r "$LOOGLE_JSONL" ]]; then
  printf 'Dataset is missing, empty, or unreadable at %s. Set LOOGLE_JSONL to the generated JSONL file.\n' \
    "$LOOGLE_JSONL" >&2
  exit 1
fi

cd "$MLPERF_DIR/endpoints"
run_dir="$(mktemp -d "$MLPERF_DIR/loogle-$1.XXXXXX")"
printf 'Run directory: %s\n' "$run_dir"
curl -fsS "$LOOGLE_ENDPOINT/metrics" > "$run_dir/before.prom"
date -u +%FT%TZ | tee "$run_dir/start.utc"

status=0
uv run --locked inference-endpoint benchmark online \
  "${LOOGLE_ARGS[@]}" "${LOOGLE_LOAD_ARGS[@]}" --report-dir "$run_dir/report" || status=$?

date -u +%FT%TZ | tee "$run_dir/end.utc"
if ! curl -fsS "$LOOGLE_ENDPOINT/metrics" -o "$run_dir/after.prom"; then
  printf 'Could not capture the final SGLang metrics snapshot.\n' >&2
  if (( status == 0 )); then
    status=1
  fi
fi
exit "$status"
