"""CLI entry point for idle-term-killer."""

import argparse
import shutil
import subprocess
import sys
from importlib.resources import files
from pathlib import Path

from idle_term_killer.config import CONFIG_PATH, load_config

SERVICE_NAME = "idle-term-killer.service"
SYSTEMD_USER_DIR = Path.home() / ".config" / "systemd" / "user"
SYSTEMD_SERVICE_PATH = SYSTEMD_USER_DIR / SERVICE_NAME


def _require_config():
    """Load config or exit with a clear message."""
    cfg = load_config()
    if cfg is None:
        print(
            f"No configuration found at {CONFIG_PATH}\n"
            f"Create it to enable idle-term-killer for this user.\n"
            f"\nMinimal example:\n"
            f"  [daemon]\n"
            f"  idle_time_minutes = 5\n"
            f"  check_interval_seconds = 60\n"
        )
        sys.exit(0)
    return cfg


def cmd_install(args) -> None:
    """Install and enable the systemd user service."""
    SYSTEMD_USER_DIR.mkdir(parents=True, exist_ok=True)

    service_text = (
        files("idle_term_killer").joinpath("data").joinpath(SERVICE_NAME).read_text()
    )
    SYSTEMD_SERVICE_PATH.write_text(service_text)
    print(f"Wrote {SYSTEMD_SERVICE_PATH}")

    for cmd in (
        ["systemctl", "--user", "daemon-reload"],
        ["systemctl", "--user", "enable", "--now", SERVICE_NAME],
    ):
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"Error running {' '.join(cmd)}:\n{result.stderr}", file=sys.stderr)
            sys.exit(1)

    print(f"Service {SERVICE_NAME} enabled and started.")
    print(f"Run 'idle-term-killer status' to check.")


def cmd_uninstall(args) -> None:
    """Stop, disable, and remove the systemd user service."""
    for cmd in (
        ["systemctl", "--user", "stop", SERVICE_NAME],
        ["systemctl", "--user", "disable", SERVICE_NAME],
    ):
        subprocess.run(cmd, capture_output=True)  # ignore errors if not running

    if SYSTEMD_SERVICE_PATH.exists():
        SYSTEMD_SERVICE_PATH.unlink()
        print(f"Removed {SYSTEMD_SERVICE_PATH}")

    subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
    print(f"Service {SERVICE_NAME} uninstalled.")


def cmd_status(args) -> None:
    """Show systemd status of the service."""
    result = subprocess.run(
        ["systemctl", "--user", "status", SERVICE_NAME], text=True
    )
    sys.exit(result.returncode)


def cmd_run(args) -> None:
    """Run the killer (daemon mode or one-shot)."""
    from idle_term_killer.killer import run_check, run_daemon

    cfg = _require_config()

    # CLI flags override config values when explicitly provided
    if args.idle_time is not None:
        cfg.idle_time_seconds = args.idle_time * 60
    if args.interval is not None:
        cfg.check_interval_seconds = args.interval

    if args.daemon:
        run_daemon(cfg, dry_run=args.dry_run, verbose=args.verbose)
    else:
        run_check(cfg, dry_run=args.dry_run, verbose=args.verbose)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="idle-term-killer",
        description="Kill terminal shells idle for longer than configured threshold.",
    )
    sub = parser.add_subparsers(dest="command")

    # ── install ──────────────────────────────────────────────────────────────
    sub.add_parser("install", help="Install and enable the systemd user service.")
    sub.add_parser("uninstall", help="Stop, disable, and remove the systemd user service.")
    sub.add_parser("status", help="Show systemd status of the service.")

    # ── run (default, no subcommand) ─────────────────────────────────────────
    parser.add_argument("--daemon", action="store_true", help="Run continuously.")
    parser.add_argument(
        "--interval",
        type=int,
        default=None,
        metavar="SEC",
        help="Check interval in daemon mode (overrides config).",
    )
    parser.add_argument(
        "--idle-time",
        type=float,
        default=None,
        metavar="MIN",
        help="Idle threshold in minutes (overrides config).",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print without killing.")
    parser.add_argument("--verbose", action="store_true", help="Verbose output.")

    args = parser.parse_args()

    if args.command == "install":
        cmd_install(args)
    elif args.command == "uninstall":
        cmd_uninstall(args)
    elif args.command == "status":
        cmd_status(args)
    else:
        cmd_run(args)
