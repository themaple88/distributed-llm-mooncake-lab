#!/usr/bin/env python3
"""Stop the Mooncake Store provider, then the master."""

import argparse
import os
import select
import signal
from pathlib import Path


def matches_process(pid, command, expected_log):
    proc = Path("/proc") / str(pid)
    args = (proc / "cmdline").read_bytes().rstrip(b"\0").split(b"\0")
    return command(args) and (proc / "fd/1").readlink() == expected_log


def find_processes(pid_file, command, expected_log):
    try:
        pid = int(pid_file.read_text().strip())
        if pid <= 1:
            raise ValueError("expected a process PID greater than 1")
        if matches_process(pid, command, expected_log):
            return [pid]
    except FileNotFoundError:
        pass

    matches = []
    for proc in Path("/proc").iterdir():
        if proc.name.isdecimal():
            pid = int(proc.name)
            try:
                if pid > 1 and matches_process(pid, command, expected_log):
                    matches.append(pid)
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue
    return sorted(matches)


def stop_process(pid, name, command, expected_log):
    try:
        process = os.pidfd_open(pid)
        try:
            if not matches_process(pid, command, expected_log):
                raise SystemExit(f"PID {pid} does not match the Mooncake {name}.")
            signal.pidfd_send_signal(process, signal.SIGTERM)
            if not select.select([process], [], [], 30)[0]:
                raise SystemExit(f"PID {pid} is still running after 30 seconds. Check {expected_log}.")
        finally:
            os.close(process)
    except (FileNotFoundError, ProcessLookupError):
        print(f"Mooncake {name} PID {pid} already exited.")
        return
    except OSError as error:
        raise SystemExit(f"Could not stop the Mooncake {name}: {error}") from None

    print(f"Mooncake {name} PID {pid} exited. See {expected_log}.")


def stop_service(directory, name, command):
    pid_file = directory / f"mooncake-{name}.pid"
    expected_log = directory / f"start-mooncake-{name}.log"
    try:
        pids = find_processes(pid_file, command, expected_log)
    except (OSError, ValueError) as error:
        raise SystemExit(f"Could not locate the Mooncake {name}: {error}") from None
    if not pids:
        print(f"No Mooncake {name} found for {expected_log}.")
    for pid in pids:
        stop_process(pid, name, command, expected_log)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-only", action="store_true")
    parser.add_argument(
        "--runtime-dir",
        type=Path,
        default=Path(__file__).resolve().parents[1] / ".run" / "mooncake",
        help="directory containing the Mooncake logs and PID files",
    )
    args = parser.parse_args()
    directory = args.runtime_dir.resolve()
    stop_service(directory, "store-client", lambda argv: argv == [b"python", b"-u", b"-"])
    if not args.provider_only:
        stop_service(
            directory, "master", lambda argv: os.path.basename(argv[0]) == b"mooncake_master"
        )


if __name__ == "__main__":
    main()
