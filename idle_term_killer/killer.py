"""Core logic: find idle terminal shells and kill them."""

import os
import signal
import sys
import time

import psutil

from idle_term_killer.config import Config


def find_terminal_pids(terminal_emulators: set[str]) -> set[int]:
    pids: set[int] = set()
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            if proc.info["name"] in terminal_emulators:
                pids.add(proc.info["pid"])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return pids


def has_terminal_ancestor(proc: psutil.Process, terminal_pids: set[int]) -> bool:
    try:
        parent = proc.parent()
        while parent is not None:
            if parent.pid in terminal_pids:
                return True
            parent = parent.parent()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        pass
    return False


def find_terminal_shells(
    terminal_pids: set[int], shell_names: set[str]
) -> list[psutil.Process]:
    shells = []
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            if proc.info["name"] in shell_names:
                if has_terminal_ancestor(proc, terminal_pids):
                    shells.append(proc)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return shells


def get_pts_idle_seconds(pid: int) -> float | None:
    """Return seconds since the shell's PTY last had I/O, or None if unavailable."""
    try:
        pts_path = os.readlink(f"/proc/{pid}/fd/0")
        if not pts_path.startswith("/dev/pts/"):
            return None
        atime = os.stat(pts_path).st_atime
        return time.time() - atime
    except (OSError, PermissionError):
        return None


def has_active_children(proc: psutil.Process) -> bool:
    try:
        return len(proc.children(recursive=True)) > 0
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False


def kill_shell(pid: int, dry_run: bool, verbose: bool) -> None:
    if dry_run:
        print(f"  [dry-run] would send SIGHUP to PID {pid}")
        return
    try:
        os.kill(pid, signal.SIGHUP)
        if verbose:
            print(f"  sent SIGHUP to PID {pid}")
        time.sleep(2)
        if psutil.pid_exists(pid):
            os.kill(pid, signal.SIGKILL)
            if verbose:
                print(f"  sent SIGKILL to PID {pid} (still alive after SIGHUP)")
    except ProcessLookupError:
        pass


def run_check(config: Config, dry_run: bool, verbose: bool) -> int:
    """
    One pass: find idle terminal shells and kill them.
    Returns the number of shells killed (or targeted in dry-run).
    """
    terminal_pids = find_terminal_pids(config.terminal_emulators)
    if not terminal_pids:
        if verbose:
            print("No terminal emulator processes found.")
        return 0

    if verbose:
        print(f"Terminal emulator PIDs: {sorted(terminal_pids)}")

    shells = find_terminal_shells(terminal_pids, config.shells)
    if not shells:
        if verbose:
            print("No terminal shells found.")
        return 0

    killed = 0
    for proc in shells:
        try:
            pid = proc.pid
            name = proc.info["name"]
            idle_sec = get_pts_idle_seconds(pid)
            children = has_active_children(proc)

            if verbose:
                idle_str = f"{idle_sec / 60:.1f} min" if idle_sec is not None else "unknown"
                print(
                    f"  PID {pid:7d}  {name:<6}  idle={idle_str:<12}  children={children}"
                )

            if idle_sec is None:
                continue
            if children:
                continue
            if idle_sec < config.idle_time_seconds:
                continue

            print(
                f"Killing idle shell: PID {pid} ({name}), "
                f"idle {idle_sec / 60:.1f} min, no children"
            )
            kill_shell(pid, dry_run, verbose)
            killed += 1

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    return killed


def run_daemon(config: Config, dry_run: bool, verbose: bool) -> None:
    print(
        f"idle-term-killer daemon started  "
        f"(idle={config.idle_time_seconds / 60:.0f} min, "
        f"interval={config.check_interval_seconds} s, "
        f"dry-run={dry_run})"
    )
    while True:
        try:
            run_check(config, dry_run, verbose)
        except Exception as exc:
            print(f"[error] {exc}", file=sys.stderr)
        time.sleep(config.check_interval_seconds)
