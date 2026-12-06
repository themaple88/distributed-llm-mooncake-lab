#!/bin/bash
source "$HOME/venv-mooncake/bin/activate"
export MC_TCP_BIND_ADDRESS=10.0.2.12
MC_USE_TENT=0 MC_MIN_RPC_PORT=16000 MC_MAX_RPC_PORT=16031 exec python -u - <<'PY'
import signal
from threading import Event
from mooncake.store import MooncakeDistributedStore

stop = Event()

def request_stop(signum, frame):
    stop.set()

signal.signal(signal.SIGTERM, request_stop)
signal.signal(signal.SIGINT, request_stop)

store = MooncakeDistributedStore()
status = store.setup(
    "10.0.2.12",
    "http://10.0.2.12:8080/metadata",
    32 * 1024**3,
    0,
    "tcp",
    "",
    "10.0.2.12:50051",
)
if status != 0:
    raise SystemExit(f"Mooncake setup failed with status {status}")
try:
    print("Mooncake Store registered 32 GiB")
    stop.wait()
finally:
    status = store.close()
    if status:
        raise SystemExit(f"Mooncake Store cleanup failed with status {status}")
    print("Mooncake Store closed")
PY
