#!/bin/bash
source "$HOME/venv-sglang/bin/activate" || exit 1

sglang version

export SGLANG_HICACHE_FILE_BACKEND_STORAGE_DIR="${SGLANG_HICACHE_FILE_BACKEND_STORAGE_DIR:-/mnt/nvme1/sglangL3}"

CUDA_HOME=/usr/local/cuda-13.3 \
PATH="/usr/local/cuda-13.3/bin:$PATH" \
CUDA_VISIBLE_DEVICES=0,1,2,3 \
exec sglang serve "${SGLANG_MODEL_DIR:-/mnt/nvme1/models/hf-models/openai/gpt-oss-20b}" \
  --served-model-name gpt-oss-20b \
  --host 0.0.0.0 \
  --port 30000 \
  --tp 4 \
  --context-length 128000 \
  --max-running-requests 8 \
  --mem-fraction-static 0.80 \
  --chunked-prefill-size 4096 \
  --kv-cache-dtype auto \
  --attention-backend triton \
  --disable-custom-all-reduce \
  --reasoning-parser gpt-oss \
  --tool-call-parser gpt-oss \
  --enable-hierarchical-cache \
  --hicache-ratio 2 \
  --hicache-write-policy write_through \
  --hicache-io-backend kernel \
  --hicache-storage-backend file \
  --page-size 64 \
  --enable-metrics \
  --enable-cache-report
