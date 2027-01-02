from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING
from typing import Self

import pytest

from wally import pull
from wally.__main__ import main
from wally.events import read_log

if TYPE_CHECKING:
    from pathlib import Path


def line(seq: int, boot: int, up_ms: int, utc_ms: int | None = None) -> str:
    kind = "boot" if up_ms == 0 else "home_inc"
    row = {"seq": seq, "boot": boot, "up_ms": up_ms, "utc_ms": utc_ms, "type": kind}
    return json.dumps({**row, "home": min(up_ms, 1), "guest": 0})


class Logger:
    """Answers like the firmware."""

    def __init__(self, log: list[str], boot: int, up_ms: int, seq: int) -> None:
        self.log = log
        self.info = {"boot": boot, "seq": seq, "up_ms": up_ms, "utc_ms": None, "log_ok": True}
        self.network = {"ssid": "Scoreboard", "password": "example", "url": "http://192.168.4.1"}
        self.seq = seq
        self.output: list[str] = ["ESP-ROM:esp32c6-20220919"]
        self.time: int | None = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        pass

    def write(self, data: bytes, /) -> int:
        for command in data.decode().splitlines():
            if command == "INFO":
                self.output.append(json.dumps(self.info))
            elif command == "WIFI":
                self.output.append(json.dumps(self.network))
            elif command == "LOG":
                self.output += [*self.log, "END"]
            elif command.startswith("TIME "):
                self.time = int(command.removeprefix("TIME "))
                self.output.append("OK")
            elif command == f"CLEAR {self.seq}":
                self.log.clear()
                self.output.append("OK")
            else:
                self.output.append("ERROR")
        return len(data)

    def readline(self) -> bytes:
        return f"{self.output.pop(0)}\r\n".encode() if self.output else b""


def test_pull_dates_events_since_the_last_start(tmp_path: Path) -> None:
    log = [line(1, 1, 0), line(2, 2, 0), '{"seq":3,"bo', "", line(4, 2, 60_000)]
    logger = Logger(log, boot=2, up_ms=100_000, seq=4)
    result = pull.pull(logger, tmp_path / "sessions")
    now = time.time() * 1000
    events = read_log(result.path)
    assert [event.seq for event in events] == [2, 4]
    assert events[1].utc_ms - events[0].utc_ms == 60_000
    assert events[1].utc_ms == pytest.approx(now - 40_000, abs=5_000)
    assert logger.time == pytest.approx(now, abs=5_000)
    assert result.warnings == (
        "left out 1 damaged lines",
        "left out 1 events from before a restart, which have no time",
    )
    raw = result.path.with_suffix(".raw.jsonl").read_text(encoding="utf-8")
    assert raw.splitlines() == log


def test_older_events_keep_their_own_time(tmp_path: Path) -> None:
    logger = Logger([line(1, 1, 5, 1_798_600_000_000), line(2, 2, 0)], boot=2, up_ms=9, seq=2)
    result = pull.pull(logger, tmp_path)
    assert read_log(result.path)[0].utc_ms == 1_798_600_000_000
    assert result.warnings == ()


def test_clear_keeps_a_log_with_new_events(tmp_path: Path) -> None:
    logger = Logger([line(1, 1, 0)], boot=1, up_ms=9, seq=1)
    result = pull.pull(logger, tmp_path)
    logger.seq = 2
    with pytest.raises(pull.PullError, match="Pull again"):
        pull.clear(logger, result)
    assert logger.log


def test_pull_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    logger = Logger([line(1, 1, 0)], boot=1, up_ms=9, seq=1)

    def connect(_: str | None) -> Logger:
        return logger

    monkeypatch.setattr(pull, "connect", connect)
    assert main(["pull", str(tmp_path), "--clear"]) == 0
    assert logger.log == []
    assert "with 1 events" in capsys.readouterr().out


def test_silent_and_strange_boards(tmp_path: Path) -> None:
    silent = Logger([], boot=1, up_ms=1, seq=1)
    silent.info = {}
    with pytest.raises(pull.PullError, match="stopped answering"):
        pull.pull(silent, tmp_path)
    silent.output = ["hello"] * 30
    with pytest.raises(pull.PullError, match="doesn't answer like the logger"):
        pull.pull(silent, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_clock_event_dates_an_earlier_boot(tmp_path: Path) -> None:
    clock = line(3, 1, 9_000, 1_798_600_009_000).replace("home_inc", "clock")
    logger = Logger([line(1, 1, 0), line(2, 1, 5_000), clock, line(4, 2, 0)], 2, up_ms=9, seq=4)
    result = pull.pull(logger, tmp_path)
    assert [event.seq for event in read_log(result.path)] == [1, 2, 4]
    assert read_log(result.path)[1].utc_ms == 1_798_600_005_000
    assert result.warnings == ()


def test_wifi_command(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    logger = Logger([], boot=1, up_ms=9, seq=1)

    def connect(_: str | None) -> Logger:
        return logger

    monkeypatch.setattr(pull, "connect", connect)
    assert main(["wifi"]) == 0
    assert "Password: example" in capsys.readouterr().out
    logger.network = {}
    assert main(["wifi"]) == 1


def test_downloaded_log(tmp_path: Path) -> None:
    clock = line(4, 2, 9_000, 1_798_600_009_000).replace("home_inc", "clock")
    path = tmp_path / "score-5.jsonl"
    rows = [line(1, 1, 0), line(2, 2, 0), line(3, 2, 5_000), clock, line(5, 2, 9_500, 1)]
    path.write_text("\n".join(rows), encoding="utf-8")
    warnings: list[str] = []
    times = {
        event.seq: event.utc_ms - 1_798_600_000_000 for event in read_log(path, warnings.append)
    }
    assert times == {2: 0, 3: 5_000, 5: 9_500}
    assert warnings == ["left out 1 events that have no time"]
