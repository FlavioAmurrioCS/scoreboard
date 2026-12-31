"""Read score logs. docs/score-log.md describes the format."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING
from typing import Final

if TYPE_CHECKING:
    from pathlib import Path

RESET_TYPES: Final = frozenset({"reset", "boot"})
EVENT_TYPES: Final = RESET_TYPES | {"home_inc", "home_dec", "guest_inc", "guest_dec"}
MAX_SCORE: Final = 99


class LogError(ValueError):
    """A log or edits file that can't be used."""


@dataclass(frozen=True, slots=True)
class Event:
    """One score change, with the score after it."""

    seq: int
    utc_ms: int
    type: str
    home: int
    guest: int

    @property
    def is_reset(self) -> bool:
        return self.type in RESET_TYPES


@dataclass(frozen=True, slots=True)
class Edits:
    """Corrections made by hand. The log itself never changes."""

    dropped: frozenset[int] = frozenset()
    scores: tuple[Event, ...] = ()


def _rows(path: Path) -> list[tuple[str, dict[str, object]]]:
    rows: list[tuple[str, dict[str, object]]] = []
    lines = path.read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        where = f"{path.name}, line {number}"
        try:
            row: object = json.loads(line)
        except json.JSONDecodeError as error:
            if number == len(lines):
                break  # power was lost during the last write
            msg = f"{where}: not valid JSON"
            raise LogError(msg) from error
        if not isinstance(row, dict):
            msg = f"{where}: expected an object"
            raise LogError(msg)
        rows.append((where, {str(key): value for key, value in row.items()}))
    return rows


def _integer(row: dict[str, object], key: str, where: str) -> int:
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        msg = f"{where}: {key} must be a whole number"
        raise LogError(msg)
    return value


def _score(row: dict[str, object], key: str, where: str) -> int:
    value = _integer(row, key, where)
    if not 0 <= value <= MAX_SCORE:
        msg = f"{where}: {key} must be from 0 to {MAX_SCORE}"
        raise LogError(msg)
    return value


def read_log(path: Path) -> list[Event]:
    """Read a log, in the order the events happened."""
    events: list[Event] = []
    for where, row in _rows(path):
        kind = row.get("type")
        if not isinstance(kind, str) or kind not in EVENT_TYPES:
            msg = f"{where}: unknown type {kind!r}"
            raise LogError(msg)
        event = Event(
            seq=_integer(row, "seq", where),
            utc_ms=_integer(row, "utc_ms", where),
            type=kind,
            home=_score(row, "home", where),
            guest=_score(row, "guest", where),
        )
        if events and event.seq <= events[-1].seq:
            msg = f"{where}: seq must increase"
            raise LogError(msg)
        events.append(event)
    if not events:
        msg = f"{path.name}: no events"
        raise LogError(msg)
    return events


def read_edits(path: Path) -> Edits:
    """Read an edits file."""
    dropped: set[int] = set()
    scores: list[Event] = []
    for where, row in _rows(path):
        kind = row.get("type")
        if kind == "drop":
            dropped.add(_integer(row, "seq", where))
        elif kind == "set":
            scores.append(
                Event(
                    seq=_integer(row, "after", where),
                    utc_ms=_integer(row, "utc_ms", where),
                    type="set",
                    home=_score(row, "home", where),
                    guest=_score(row, "guest", where),
                )
            )
        else:
            msg = f"{where}: type must be drop or set"
            raise LogError(msg)
    return Edits(frozenset(dropped), tuple(scores))


def apply_edits(events: list[Event], edits: Edits) -> list[Event]:
    """Apply edits, and carry their effect to the end of the game."""
    unknown = (edits.dropped | {e.seq for e in edits.scores}) - {e.seq for e in events}
    if unknown:
        msg = f"the edits name events that aren't in the log: {sorted(unknown)}"
        raise LogError(msg)
    result: list[Event] = []
    home_shift = guest_shift = home = guest = 0
    for event in events:
        if event.seq in edits.dropped:
            home_shift -= event.home - home
            guest_shift -= event.guest - guest
        else:
            if event.is_reset:
                home_shift = guest_shift = 0
            result.append(
                Event(
                    seq=event.seq,
                    utc_ms=event.utc_ms,
                    type=event.type,
                    home=min(max(event.home + home_shift, 0), MAX_SCORE),
                    guest=min(max(event.guest + guest_shift, 0), MAX_SCORE),
                )
            )
        home, guest = event.home, event.guest
        for score in edits.scores:
            if score.seq == event.seq:
                home_shift, guest_shift = score.home - home, score.guest - guest
                result.append(score)
    return result
