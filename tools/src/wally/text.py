"""Write captions and chapters."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from wally.timeline import Segment


def parse_clock(text: str) -> float:
    """Read seconds from 90, 1:30 or 1:01:30."""
    seconds = 0.0
    for part in text.split(":"):
        seconds = seconds * 60 + float(part)
    return seconds


def format_clock(seconds: float) -> str:
    """Write 1:30 or 1:01:30, the way YouTube expects it."""
    minutes, rest = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{rest:02}" if hours else f"{minutes}:{rest:02}"


def _srt_clock(seconds: float) -> str:
    total, millis = divmod(round(seconds * 1000), 1000)
    minutes, rest = divmod(total, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{rest:02},{millis:03}"


def srt(segments: Sequence[Segment], home_label: str, guest_label: str) -> str:
    """Write one caption per score."""
    return "\n".join(
        f"{number}\n{_srt_clock(segment.start)} --> {_srt_clock(segment.end)}\n"
        f"{home_label} {segment.home} - {segment.guest} {guest_label}\n"
        for number, segment in enumerate(segments, start=1)
    )


def chapters(segments: Sequence[Segment], home_label: str, guest_label: str) -> str:
    """Write one chapter per game, with its last score in the video."""
    starts: dict[int, float] = {}
    last: dict[int, Segment] = {}
    for segment in segments:
        starts.setdefault(segment.game, segment.start)
        last[segment.game] = segment
    lines: list[str] = []
    for game, start in starts.items():
        # YouTube ignores the list unless its first chapter starts at 0:00.
        clock = format_clock(start if lines else 0)
        score = last[game]
        lines.append(
            f"{clock} Game {game}: {home_label} {score.home} - {score.guest} {guest_label}\n"
        )
    return "".join(lines)
