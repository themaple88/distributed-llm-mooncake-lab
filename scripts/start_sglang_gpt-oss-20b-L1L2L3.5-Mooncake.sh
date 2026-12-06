#!/bin/bash
source "$HOME/venv-sglang/bin/activate" || exit 1

sglang version

export MC_USE_TENT=0 MC_MIN_RPC_PORT=16000 MC_MAX_RPC_PORT=16031
export MC_TCP_BIND_ADDRESS=10.0.2.11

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
  --hicache-mem-layout page_first \
  --hicache-storage-backend mooncake \
  --hicache-storage-prefetch-policy wait_complete \
  --hicache-storage-backend-extra-config '{"master_server_address":"10.0.2.12:50051","metadata_server":"http://10.0.2.12:8080/metadata","local_hostname":"10.0.2.11","protocol":"tcp","global_segment_size":0}' \
  --page-size 64 \
  --enable-metrics \
  --enable-cache-report
