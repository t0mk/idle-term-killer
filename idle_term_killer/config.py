"""Configuration loader for idle-term-killer.

Reads ~/.config/idle-term-killer/config.toml.
All settings are optional; missing keys fall back to defaults.
"""

import tomllib
from pathlib import Path

CONFIG_PATH = Path.home() / ".config" / "idle-term-killer" / "config.toml"

DEFAULTS = {
    "daemon": {
        "idle_time_minutes": 5,
        "check_interval_seconds": 60,
    },
    "terminals": {
        "emulators": [
            "xfce4-terminal",
            "gnome-terminal",
            "gnome-terminal-server",
            "konsole",
            "xterm",
            "alacritty",
            "kitty",
            "tilix",
            "xfce4-terminal.wrapper",
        ],
        "shells": ["zsh", "bash", "sh", "fish", "dash"],
    },
}


class Config:
    def __init__(self, data: dict) -> None:
        daemon = {**DEFAULTS["daemon"], **data.get("daemon", {})}
        terminals = {**DEFAULTS["terminals"], **data.get("terminals", {})}

        self.idle_time_seconds: float = daemon["idle_time_minutes"] * 60
        self.check_interval_seconds: int = int(daemon["check_interval_seconds"])
        self.terminal_emulators: set[str] = set(terminals["emulators"])
        self.shells: set[str] = set(terminals["shells"])


def load_config(path: Path = CONFIG_PATH) -> Config | None:
    """
    Load and return Config from *path*.

    Returns None if the file does not exist — callers should treat this as
    "not configured for this user" and exit gracefully.
    """
    if not path.exists():
        return None
    with open(path, "rb") as f:
        data = tomllib.load(f)
    return Config(data)
