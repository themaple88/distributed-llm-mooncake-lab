#!/bin/bash
source "$HOME/venv-mooncake/bin/activate"
exec mooncake_master \
  --rpc_address=10.0.2.12 \
  --rpc_port=50051 \
  --enable_http_metadata_server=true \
  --http_metadata_server_host=10.0.2.12 \
  --http_metadata_server_port=8080
