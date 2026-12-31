"""Turn raw events into the scores to show, split into games."""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace
from typing import TYPE_CHECKING
from typing import Final

if TYPE_CHECKING:
    from collections.abc import Sequence

    from wally.events import Event

# Rallies take longer than this, so faster changes are someone fixing the score.
FIX_GAP_MS: Final = 4_000
# After a reset, people count up to the old score with short pauses.
CLIMB_GAP_MS: Final = 8_000
# How far from the old score a climb can end and still be a correction.
CLIMB_TOLERANCE: Final = 3
# Fewer points than this is someone trying the buttons.
MIN_GAME_POINTS: Final = 5


@dataclass(frozen=True, slots=True)
class Score:
    """A score, from the moment it applies."""

    utc_ms: int
    game: int
    home: int
    guest: int

    @property
    def points(self) -> int:
        return self.home + self.guest


@dataclass(frozen=True, slots=True)
class Segment:
    """A score, for a span of the video in seconds."""

    start: float
    end: float
    game: int
    home: int
    guest: int


def _bursts(events: Sequence[Event]) -> list[list[Event]]:
    """Group changes that belong together. A reset always starts a group."""
    bursts: list[list[Event]] = []
    for event in events:
        if bursts and not event.is_reset:
            burst = bursts[-1]
            gap = CLIMB_GAP_MS if burst[0].is_reset else FIX_GAP_MS
            if event.utc_ms - burst[-1].utc_ms <= gap:
                burst.append(event)
                continue
        bursts.append([event])
    return bursts


def _is_correction(before: Score, after: Event) -> bool:
    distance = abs(before.home - after.home) + abs(before.guest - after.guest)
    return after.home + after.guest > 0 and distance <= CLIMB_TOLERANCE


def clean(events: Sequence[Event]) -> list[Score]:
    """Collapse corrections and number the games."""
    scores: list[Score] = []
    game = 1
    most_points = 0
    for burst in _bursts(events):
        first, last = burst[0], burst[-1]
        if first.is_reset and scores and not _is_correction(scores[-1], last):
            if most_points >= MIN_GAME_POINTS:
                game += 1
            most_points = 0
        score = Score(first.utc_ms, game, last.home, last.guest)
        most_points = max(most_points, score.points)
        if not scores or replace(score, utc_ms=0) != replace(scores[-1], utc_ms=0):
            scores.append(score)
    return scores


def fit(scores: Sequence[Score], start_utc_ms: float, duration: float) -> list[Segment]:
    """Place the scores on a video that starts at start_utc_ms."""
    segments: list[Segment] = []
    for index, score in enumerate(scores):
        start = max((score.utc_ms - start_utc_ms) / 1000, 0.0)
        end = duration
        if index + 1 < len(scores):
            end = min((scores[index + 1].utc_ms - start_utc_ms) / 1000, duration)
        if end > start:
            segments.append(Segment(start, end, score.game, score.home, score.guest))
    return segments


def finals(scores: Sequence[Score]) -> list[Score]:
    """Return the last score of each game that was played."""
    last: dict[int, Score] = {}
    for score in scores:
        last[score.game] = score
    return [score for score in last.values() if score.points >= MIN_GAME_POINTS]
