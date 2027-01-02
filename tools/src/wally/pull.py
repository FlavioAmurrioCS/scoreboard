"""Copy the log from the logger. docs/serial-protocol.md describes the commands."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import UTC
from datetime import datetime
from typing import TYPE_CHECKING
from typing import Final
from typing import Protocol

import serial
from serial.tools import list_ports

from wally.events import clock_starts
from wally.events import date
from wally.events import integer

if TYPE_CHECKING:
    from pathlib import Path

BAUD: Final = 115_200
TIMEOUT: Final = 3.0
# Espressif, Silicon Labs and WCH, which make the USB chips on ESP32 boards.
VENDORS: Final = frozenset({0x303A, 0x10C4, 0x1A86})


class PullError(RuntimeError):
    """The logger isn't there, or gave an unexpected answer."""


class Port(Protocol):
    """The part of serial.Serial that this module uses."""

    def write(self, data: bytes, /) -> int | None: ...
    def readline(self) -> bytes: ...


@dataclass(frozen=True, slots=True)
class Result:
    """A saved log."""

    path: Path
    count: int
    last_seq: int
    warnings: tuple[str, ...]


def connect(name: str | None) -> serial.Serial:
    """Open the logger's port, and find it first if there is no name."""
    if name is None:
        found = [port.device for port in list_ports.comports() if port.vid in VENDORS]
        if len(found) != 1:
            msg = (
                f"found several boards, pick one with --port: {', '.join(found)}"
                if found
                else "found no logger. Is it plugged in with a data cable?"
            )
            raise PullError(msg)
        name = found[0]
    port = serial.Serial(baudrate=BAUD, timeout=TIMEOUT)
    port.port = name
    # On many boards these lines restart the chip, which would lose its clock.
    port.dtr = False
    port.rts = False
    port.open()
    return port


def _line(port: Port) -> str:
    data = port.readline()
    if not data.endswith(b"\n"):
        msg = "the logger stopped answering"
        raise PullError(msg)
    return data.decode("utf-8", errors="replace").strip()


def _object(line: str) -> dict[str, object] | None:
    try:
        value: object = json.loads(line)
    except json.JSONDecodeError:
        return None
    return {str(key): item for key, item in value.items()} if isinstance(value, dict) else None


def _info(port: Port) -> dict[str, object]:
    port.write(b"\nINFO\n")  # the first line end clears a half-typed command
    for _ in range(20):
        row = _object(_line(port))
        if row is not None and "up_ms" in row:
            return row
    msg = "this board doesn't answer like the logger"
    raise PullError(msg)


def _date(
    lines: list[str], boot: int, started_utc_ms: int
) -> tuple[list[dict[str, object]], list[str]]:
    """Fill in missing times. Returns the usable rows and the warnings."""
    found = [_object(line) for line in lines if line]
    rows = [row for row in found if row is not None]
    damaged = len(found) - len(rows)
    starts = {**clock_starts(rows), boot: started_utc_ms}
    dated = [row for row in rows if date(row, starts)]
    undated = len(rows) - len(dated)
    warnings: list[str] = []
    if damaged:
        warnings.append(f"left out {damaged} damaged lines")
    if undated:
        warnings.append(f"left out {undated} events from before a restart, which have no time")
    return dated, warnings


def pull(port: Port, folder: Path) -> Result:
    """Save the log as it is, and a copy with every time filled in."""
    info = _info(port)
    boot, up_ms, last_seq = (integer(info, key) for key in ("boot", "up_ms", "seq"))
    if boot is None or up_ms is None or last_seq is None:
        msg = "the logger sent an incomplete answer to INFO"
        raise PullError(msg)
    now_ms = time.time_ns() // 1_000_000
    warnings: list[str] = []
    if info.get("log_ok") is not True:
        warnings.append("the logger couldn't save its last event")
    clock = integer(info, "utc_ms")
    if clock is not None:
        warnings.append(f"the logger's clock was off by {(clock - now_ms) / 1000:+.1f} seconds")
    port.write(b"LOG\n")
    lines: list[str] = []
    while (line := _line(port)) != "END":
        lines.append(line)
    rows, problems = _date(lines, boot, now_ms - up_ms)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.fromtimestamp(now_ms / 1000, tz=UTC).astimezone().strftime("%Y-%m-%d-%H%M%S")
    path = folder / f"{stamp}.jsonl"
    raw = "".join(f"{line}\n" for line in lines)
    path.with_suffix(".raw.jsonl").write_text(raw, encoding="utf-8")
    text = "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows)
    path.write_text(text, encoding="utf-8")
    port.write(f"TIME {time.time_ns() // 1_000_000}\n".encode())
    if _line(port) != "OK":
        warnings.append("the logger didn't accept the time")
    return Result(path, len(rows), last_seq, (*warnings, *problems))


def wifi(port: Port) -> tuple[str, str, str]:
    """Return the name, the password and the address of the logger's network."""
    _info(port)
    port.write(b"WIFI\n")
    row = _object(_line(port)) or {}
    name, password, url = (row.get(key) for key in ("ssid", "password", "url"))
    if not (isinstance(name, str) and isinstance(password, str) and isinstance(url, str)):
        msg = "the logger didn't send its Wi-Fi details. Does it have the newest firmware?"
        raise PullError(msg)
    return name, password, url


def clear(port: Port, result: Result) -> None:
    """Empty the logger, unless it has events that the pull didn't see."""
    port.write(f"CLEAR {result.last_seq}\n".encode())
    if _line(port) != "OK":
        msg = "the logger has new events, so it kept its log. Pull again."
        raise PullError(msg)
