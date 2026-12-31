"""Read the settings file."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from wally.render import POSITIONS


class ConfigError(ValueError):
    """A settings file that can't be used."""


@dataclass(frozen=True, slots=True)
class Config:
    """The settings, with their defaults."""

    offset: float = 0.0
    home_label: str = "Near"
    guest_label: str = "Far"
    position: str = "top-left"

    @property
    def labels(self) -> tuple[str, str]:
        return self.home_label, self.guest_label


def default_path() -> Path:
    return Path.home() / ".config" / "wally" / "config.toml"


def read_config(path: Path) -> Config:
    """Read the settings, or return the defaults if there is no file."""
    if not path.exists():
        return Config()
    try:
        data = dict[str, object](tomllib.loads(path.read_text(encoding="utf-8")))
    except tomllib.TOMLDecodeError as error:
        msg = f"{path}: {error}"
        raise ConfigError(msg) from error
    unknown = data.keys() - {"offset", "home_label", "guest_label", "position"}
    if unknown:
        msg = f"{path}: unknown settings {sorted(unknown)}"
        raise ConfigError(msg)
    offset = data.get("offset", 0.0)
    if isinstance(offset, bool) or not isinstance(offset, int | float):
        msg = f"{path}: offset must be a number of seconds"
        raise ConfigError(msg)
    position = str(data.get("position", Config().position))
    if position not in POSITIONS:
        msg = f"{path}: position must be one of {', '.join(POSITIONS)}"
        raise ConfigError(msg)
    return Config(
        offset=float(offset),
        home_label=str(data.get("home_label", Config().home_label)),
        guest_label=str(data.get("guest_label", Config().guest_label)),
        position=position,
    )
