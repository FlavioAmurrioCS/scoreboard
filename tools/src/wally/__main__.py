"""The wally command."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
from typing import TYPE_CHECKING
from typing import Final

from wally import config
from wally import events
from wally import pull
from wally import render
from wally import text
from wally import timeline
from wally import video

if TYPE_CHECKING:
    from collections.abc import Sequence


# A video that starts longer than this after the last event is from another day.
MAX_SILENCE_MS: Final = 3_600_000


class UsageError(ValueError):
    """Options that don't work together."""


@dataclass
class Args(argparse.Namespace):
    """The parsed command line."""

    command: str = ""
    log: Path = field(default_factory=Path)
    video: Path = field(default_factory=Path)
    edits: Path | None = None
    offset: float | None = None
    sync: str | None = None
    clip: list[str] | None = None
    output: Path | None = None
    force: bool = False
    port: str | None = None
    clear: bool = False
    folder: Path = field(default_factory=Path)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="wally", description="Add the score to Wallyball videos.")
    commands = parser.add_subparsers(dest="command", required=True)
    log = argparse.ArgumentParser(add_help=False)
    log.add_argument("log", type=Path, help="score log")
    log.add_argument("--edits", type=Path, help="file with corrections made by hand")
    match = argparse.ArgumentParser(add_help=False)
    match.add_argument("video", type=Path)
    match.add_argument("--force", action="store_true", help="replace existing files")
    where = match.add_mutually_exclusive_group()
    where.add_argument("--offset", type=float, help="seconds to delay every score change")
    where.add_argument("--sync", metavar="TIME@SEQ", help="event SEQ happens at TIME in the video")
    fetch = commands.add_parser("pull", help="copy the log from the logger over USB")
    fetch.add_argument("folder", type=Path, nargs="?", default=Path("sessions"))
    fetch.add_argument("--port", help="serial port, if there is more than one")
    fetch.add_argument("--clear", action="store_true", help="empty the logger afterward")
    network = commands.add_parser("wifi", help="show the logger's Wi-Fi password, over USB")
    network.add_argument("--port", help="serial port, if there is more than one")
    commands.add_parser("games", parents=[log], help="list the games in a log")
    commands.add_parser("captions", parents=[match, log], help="write an .srt file and chapters")
    burn = commands.add_parser("render", parents=[match, log], help="burn in the score")
    burn.add_argument("--clip", nargs=2, metavar=("START", "SECONDS"), help="render only a part")
    burn.add_argument("-o", "--output", type=Path)
    return parser


def _check_new(path: Path, *, force: bool) -> Path:
    if path.exists() and not force:
        msg = f"{path} already exists. Pass --force to replace it."
        raise UsageError(msg)
    return path


def _start(args: Args, info: video.Video, log: Sequence[events.Event], offset: float) -> float:
    """Return the UTC time, in milliseconds, of the start of the video."""
    if args.sync is not None:
        clock, _, seq = args.sync.partition("@")
        try:
            seconds, wanted = text.parse_clock(clock), int(seq)
        except ValueError as error:
            msg = "--sync must look like 12:34@41"
            raise UsageError(msg) from error
        for event in log:
            if event.seq == wanted:
                return event.utc_ms - seconds * 1000
        msg = f"the log has no event {wanted}"
        raise UsageError(msg)
    if info.start_utc_ms is None:
        msg = f"{info.path.name} doesn't say when it was recorded. Use --sync."
        raise UsageError(msg)
    return info.start_utc_ms - (offset if args.offset is None else args.offset) * 1000


def _games(scores: Sequence[timeline.Score], settings: config.Config) -> None:
    for number, score in enumerate(timeline.finals(scores), start=1):
        home, guest = settings.labels
        print(f"Game {number}: {home} {score.home} - {score.guest} {guest}")


def _captions(args: Args, segments: Sequence[timeline.Segment], settings: config.Config) -> None:
    subtitles = _check_new(args.video.with_suffix(".srt"), force=args.force)
    chapters = _check_new(args.video.with_suffix(".chapters.txt"), force=args.force)
    subtitles.write_text(text.srt(segments, *settings.labels), encoding="utf-8")
    chapters.write_text(text.chapters(segments, *settings.labels), encoding="utf-8")
    print(f"Wrote {subtitles} and {chapters}")


def _pull(args: Args) -> None:
    with pull.connect(args.port) as port:
        result = pull.pull(port, args.folder)
        for warning in result.warnings:
            _warn(warning)
        print(f"Wrote {result.path} with {result.count} events")
        if args.clear:
            pull.clear(port, result)
            print("Emptied the logger")


def _wifi(args: Args) -> None:
    with pull.connect(args.port) as port:
        name, password, url = pull.wifi(port)
    print(f"Network: {name}\nPassword: {password}\nPage: {url}")


def _warn(message: str) -> None:
    print(f"wally: {message}", file=sys.stderr)


def _run(args: Args) -> None:
    if args.command == "wifi":
        _wifi(args)
        return
    if args.command == "pull":
        _pull(args)
        return
    settings = config.read_config(config.default_path())
    raw = events.read_log(args.log, _warn)
    edits = events.read_edits(args.edits) if args.edits else events.Edits()
    scores = timeline.clean(events.apply_edits(raw, edits))
    if args.command == "games":
        _games(scores, settings)
        return
    info = video.probe(args.video)
    start, duration, clip = _start(args, info, raw, settings.offset), info.duration, None
    if args.clip is not None:
        try:
            clip = text.parse_clock(args.clip[0]), text.parse_clock(args.clip[1])
        except ValueError as error:
            msg = "--clip needs a start and a length, such as 5:00 60"
            raise UsageError(msg) from error
        start, duration = start + clip[0] * 1000, min(clip[1], info.duration - clip[0])
    segments = timeline.fit(scores, start, duration)
    if not segments or start > raw[-1].utc_ms + MAX_SILENCE_MS:
        msg = "the log has no scores during this video"
        raise UsageError(msg)
    if args.command == "captions":
        _captions(args, segments, settings)
        return
    default = args.video.with_name(f"{args.video.stem}-score.mov")
    output = _check_new(args.output or default, force=args.force)
    if output.resolve() == args.video.resolve():
        msg = "the output can't replace the original video"
        raise UsageError(msg)
    render.render(
        info, segments, output, labels=settings.labels, position=settings.position, clip=clip
    )
    print(f"Wrote {output}")


ERRORS: Final = (
    events.LogError,
    video.VideoError,
    config.ConfigError,
    pull.PullError,
    UsageError,
    OSError,
)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command and return its exit code."""
    args = _parser().parse_args(argv, namespace=Args())
    try:
        _run(args)
    except ERRORS as error:
        print(f"wally: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
