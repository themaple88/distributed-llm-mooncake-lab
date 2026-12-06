#!/usr/bin/env python3
"""Stop the lab SGLang server on gpu-node."""

import os
import select
import signal
from pathlib import Path


RUNTIME_DIR = (Path(__file__).resolve().parents[1] / ".run" / "sglang").resolve()
SGLANG = os.fsencode(Path.home() / "venv-sglang/bin/sglang")


def server_log(pid):
    proc = Path("/proc") / str(pid)
    try:
        args = (proc / "cmdline").read_bytes().split(b"\0")
        if not any(args[i:i + 2] == [SGLANG, b"serve"] for i in (0, 1)):
            return None
        log = (proc / "fd/1").readlink()
    except (FileNotFoundError, PermissionError, ProcessLookupError):
        return None
    # Recognize servers started before the launch logs were renamed.
    if log.parent == RUNTIME_DIR and (
        log.match("start_sglang_gpt-oss-20b*.log") or log.match("gpt-oss-20b*.log")
    ):
        return log
    return None


def find_server():
    try:
        pid = int((RUNTIME_DIR / "sglang.pid").read_text().strip())
        if pid > 1 and server_log(pid):
            return pid
    except (FileNotFoundError, ValueError):
        pass

    matches = [
        int(proc.name)
        for proc in Path("/proc").iterdir()
        if proc.name.isdecimal() and int(proc.name) > 1 and server_log(proc.name)
    ]
    if len(matches) != 1:
        raise SystemExit(
            f"Expected one SGLang server logging to {RUNTIME_DIR}; found {len(matches)}."
        )
    return matches[0]


def main():
    try:
        pid = find_server()
        process = os.pidfd_open(pid)
        try:
            log = server_log(pid)
            if log is None:
                raise SystemExit(f"PID {pid} no longer matches the SGLang server.")
            signal.pidfd_send_signal(process, signal.SIGTERM)
            if not select.select([process], [], [], 60)[0]:
                raise SystemExit(f"SGLang PID {pid} is still running after 60 seconds. See {log}.")
        finally:
            os.close(process)
    except OSError as error:
        raise SystemExit(f"Could not stop SGLang: {error}") from None

    print(f"SGLang server PID {pid} exited. See {log}.")


if __name__ == "__main__":
    main()
