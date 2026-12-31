from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

import pytest
from PIL import Image

from wally import text
from wally import timeline
from wally import video
from wally.__main__ import main
from wally.config import Config
from wally.config import ConfigError
from wally.config import read_config
from wally.events import Edits
from wally.events import Event
from wally.events import LogError
from wally.events import apply_edits
from wally.events import read_edits
from wally.events import read_log
from wally.render import build_command
from wally.render import draw_score
from wally.timeline import Score
from wally.timeline import Segment

if TYPE_CHECKING:
    from pathlib import Path

START = 1_798_600_000_000


def play(*steps: tuple[float, str]) -> list[Event]:
    """Make up a log from (seconds, type) steps."""
    events: list[Event] = []
    home = guest = 0
    for seq, (seconds, kind) in enumerate(steps, start=1):
        if kind in {"boot", "reset"}:
            home = guest = 0
        elif kind.startswith("home"):
            home += 1 if kind == "home_inc" else -1
        else:
            guest += 1 if kind == "guest_inc" else -1
        events.append(Event(seq, START + round(seconds * 1000), kind, home, guest))
    return events


def points(
    start: float, count: int, kind: str = "home_inc", gap: float = 20
) -> list[tuple[float, str]]:
    return [(start + index * gap, kind) for index in range(count)]


def write_log(path: Path, events: list[Event]) -> Path:
    rows = [
        {"seq": e.seq, "utc_ms": e.utc_ms, "type": e.type, "home": e.home, "guest": e.guest}
        for e in events
    ]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


def shown(events: list[Event]) -> list[tuple[int, int, int]]:
    return [(s.game, s.home, s.guest) for s in timeline.clean(events)]


def test_points_show_when_they_are_scored() -> None:
    scores = timeline.clean(play((0, "boot"), (20, "home_inc"), (40, "guest_inc")))
    assert scores == [
        Score(START, 1, 0, 0),
        Score(START + 20_000, 1, 1, 0),
        Score(START + 40_000, 1, 1, 1),
    ]


def test_double_click_and_its_fix_count_once() -> None:
    events = play((0, "boot"), (20, "home_inc"), (20.2, "home_inc"), (22, "home_dec"))
    assert shown(events) == [(1, 0, 0), (1, 1, 0)]


def test_reset_starts_a_new_game_and_keeps_the_final_score() -> None:
    events = play((0, "boot"), *points(20, 15), (301, "reset"), (330, "guest_inc"))
    assert shown(events)[-3:] == [(1, 15, 0), (2, 0, 0), (2, 0, 1)]


def test_reset_and_climb_is_a_correction() -> None:
    climb = [(405 + index, "home_inc") for index in range(9)]
    events = play((0, "boot"), *points(20, 10), (400, "reset"), *climb, (450, "guest_inc"))
    assert shown(events)[-3:] == [(1, 10, 0), (1, 9, 0), (1, 9, 1)]


def test_climb_to_the_same_score_changes_nothing() -> None:
    climb = [(405 + index, "home_inc") for index in range(10)]
    events = play((0, "boot"), *points(20, 10), (400, "reset"), *climb)
    assert shown(events)[-1] == (1, 10, 0)
    assert len(shown(events)) == 11


def test_trying_the_buttons_is_not_a_game() -> None:
    events = play((0, "boot"), *points(20, 2), (100, "reset"), *points(120, 6), (300, "reset"))
    scores = timeline.clean(events)
    assert {score.game for score in scores} == {1, 2}
    assert [(s.home, s.guest) for s in timeline.finals(scores)] == [(6, 0)]


def test_second_reset_does_not_add_a_game() -> None:
    events = play((0, "boot"), *points(20, 6), (200, "reset"), (220, "reset"), (240, "home_inc"))
    assert shown(events)[-1] == (2, 1, 0)


def test_fit_clamps_to_the_video() -> None:
    scores = [Score(START + s * 1000, 1, n, 0) for n, s in enumerate((0, 20, 40, 90))]
    assert timeline.fit(scores, START + 30_000, 30) == [
        Segment(0, 10, 1, 1, 0),
        Segment(10, 30, 1, 2, 0),
    ]
    assert timeline.fit(scores, START - 60_000, 30) == []


def test_edits_carry_to_the_end_of_the_game() -> None:
    events = play((0, "boot"), *points(20, 3), (100, "reset"), (120, "home_inc"))
    dropped = apply_edits(events, Edits(dropped=frozenset({2})))
    assert [e.home for e in dropped] == [0, 1, 2, 0, 1]
    added = apply_edits(events, Edits(scores=(Event(2, START + 25_000, "set", 1, 4),)))
    assert [(e.home, e.guest) for e in added] == [
        (0, 0),
        (1, 0),
        (1, 4),
        (2, 4),
        (3, 4),
        (0, 0),
        (1, 0),
    ]


def test_dropped_reset_continues_the_game() -> None:
    events = play((0, "boot"), *points(20, 3), (100, "reset"), (120, "home_inc"))
    assert [e.home for e in apply_edits(events, Edits(dropped=frozenset({5})))] == [0, 1, 2, 3, 4]


def test_edits_must_name_known_events() -> None:
    with pytest.raises(LogError, match=r"\[9\]"):
        apply_edits(play((0, "boot")), Edits(dropped=frozenset({9})))


def test_read_edits(tmp_path: Path) -> None:
    path = tmp_path / "edits"
    path.write_text(
        '{"type":"drop","seq":2}\n{"type":"set","after":3,"utc_ms":5,"home":1,"guest":2}\n',
        encoding="utf-8",
    )
    assert read_edits(path) == Edits(frozenset({2}), (Event(3, 5, "set", 1, 2),))


def test_cut_off_last_line_is_ignored(tmp_path: Path) -> None:
    events = play((0, "boot"), (20, "home_inc"))
    path = write_log(tmp_path / "log", events)
    with path.open("a", encoding="utf-8") as file:
        file.write('{"seq":3,"utc')
    assert read_log(path) == events


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("nope\n{}", "not valid JSON"),
        ("[]", "expected an object"),
        ('{"type":"goal"}', "unknown type"),
        ('{"type":"boot","seq":1,"utc_ms":null}', "utc_ms must be a whole number"),
        ('{"type":"boot","seq":1,"utc_ms":1,"home":100,"guest":0}', "home must be from 0 to 99"),
        ("", "no events"),
    ],
    ids=["json", "object", "type", "clock", "range", "empty"],
)
def test_bad_logs(tmp_path: Path, line: str, message: str) -> None:
    path = tmp_path / "log"
    path.write_text(line, encoding="utf-8")
    with pytest.raises(LogError, match=message):
        read_log(path)


def test_clocks() -> None:
    assert text.parse_clock("1:01:30") == 3690
    assert text.format_clock(3690.9) == "1:01:30"
    assert text.format_clock(90) == "1:30"


def test_captions_and_chapters() -> None:
    segments = [Segment(2, 3661.5, 1, 15, 12), Segment(3661.5, 3700, 2, 0, 0)]
    assert text.srt(segments, "Near", "Far") == (
        "1\n00:00:02,000 --> 01:01:01,500\nNear 15 - 12 Far\n\n"
        "2\n01:01:01,500 --> 01:01:40,000\nNear 0 - 0 Far\n"
    )
    assert text.chapters(segments, "Near", "Far") == (
        "0:00 Game 1: Near 15 - 12 Far\n1:01:01 Game 2: Near 0 - 0 Far\n"
    )


IPHONE = {
    "streams": [
        {
            "width": 3840,
            "height": 2160,
            "bit_rate": "52000000",
            "pix_fmt": "yuv420p10le",
            "color_primaries": "bt2020",
            "color_transfer": "arib-std-b67",
            "color_space": "bt2020nc",
            "side_data_list": [{"rotation": -90}],
        }
    ],
    "format": {
        "duration": "60.5",
        "tags": {"com.apple.quicktime.creationdate": "2026-12-29T19:00:00-0500"},
    },
}


def test_iphone_video(tmp_path: Path) -> None:
    info = video.parse(tmp_path / "a.mov", json.dumps(IPHONE))
    assert (info.width, info.height, info.hdr, info.ten_bit) == (2160, 3840, True, True)
    assert info.start_utc_ms == 1_798_588_800_000
    command = " ".join(build_command(info, tmp_path / "p", tmp_path / "o.mov", "top-left", None))
    assert "out_color_matrix=bt2020:" in command
    assert "color_trc=arib-std-b67" in command
    assert "format=yuv420p10:" in command


def test_digits_are_red_and_green() -> None:
    image = draw_score(Segment(0, 1, 1, 21, 9), ("Near", "Far"), 200, hdr=False)
    colors = {color for _, color in image.getcolors(1 << 20) or []}
    assert (255, 72, 72, 255) in colors
    assert (64, 224, 120, 255) in colors


def test_config(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    assert read_config(path) == Config()
    path.write_text('offset = 1\nposition = "bottom-left"\n', encoding="utf-8")
    assert read_config(path) == Config(offset=1.0, position="bottom-left")
    for bad in ('position = "middle"', 'offset = "1"', "ofset = 1", "offset ="):
        path.write_text(bad, encoding="utf-8")
        with pytest.raises(ConfigError):
            read_config(path)


@pytest.fixture
def session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """Make a 6-second gray video and a log with a point at 2 and 4.5 seconds."""
    monkeypatch.setattr("wally.config.default_path", lambda: tmp_path / "none.toml")
    source = tmp_path / "game.mov"
    video.run(
        [
            *("ffmpeg", "-loglevel", "error", "-f", "lavfi"),
            *("-i", "color=gray:size=1280x720:rate=30:duration=6"),
            *("-f", "lavfi", "-i", "sine=duration=6", "-c:v", "libx264", "-pix_fmt", "yuv420p"),
            *("-metadata", "com.apple.quicktime.creationdate=2026-12-29T19:00:00-0500"),
            *("-movflags", "use_metadata_tags", str(source)),
        ]
    )
    base = 1_798_588_800_000 - START
    steps = play((-9, "boot"), (2, "home_inc"), (4.5 + 2, "guest_inc"))
    events = [Event(e.seq, e.utc_ms + base, e.type, e.home, e.guest) for e in steps]
    return source, write_log(tmp_path / "log.jsonl", events)


def frame(path: Path, seconds: float) -> Image.Image:
    target = path.with_suffix(f".{seconds}.png")
    command = ["ffmpeg", "-loglevel", "error", "-y", "-ss", str(seconds), "-i", str(path)]
    video.run([*command, "-frames:v", "1", str(target)])
    with Image.open(target) as image:
        return image.convert("RGB")


def packets(path: Path) -> list[str]:
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-of", "csv=p=0"]
    lines = video.run([*command, "-show_entries", "frame=pts_time", str(path)]).split()
    return [f"{float(line.strip(',')):.3f}" for line in lines]


def lit(image: Image.Image) -> tuple[int, int]:
    """Count the red and green pixels."""
    red = green = 0
    data = image.crop((0, 0, 320, 160)).tobytes()
    for r, g, b in zip(data[::3], data[1::3], data[2::3], strict=True):
        red += r > g + 80 and r > b + 80
        green += g > r + 80 and g > b + 40
    return red, green


def test_render_changes_the_score_on_time(session: tuple[Path, Path]) -> None:
    source, log = session
    assert main(["render", str(source), str(log)]) == 0
    output = source.with_name("game-score.mov")
    assert packets(output) == packets(source)
    # A 1 lights fewer segments than a 0.
    before, after = lit(frame(output, 1.8)), lit(frame(output, 2.2))
    assert after[0] < before[0] * 0.7
    assert after[1] == pytest.approx(before[1], rel=0.1)
    assert before[1] > 100
    assert "audio" in video.run(["ffprobe", "-v", "error", "-show_streams", str(output)])
    # The outside of the graphic keeps its color.
    assert frame(output, 2.2).getpixel((900, 500)) == pytest.approx(
        frame(source, 2.2).getpixel((900, 500)), abs=3
    )


def test_variable_frame_rate_is_kept(session: tuple[Path, Path]) -> None:
    source, log = session
    uneven = source.with_name("uneven.mov")
    # Like an iPhone: some frames are missing, and the others are a bit off.
    timing = "select='mod(n+1,7)',settb=1/600,setpts='PTS+mod(N,3)'"
    video.run(
        [
            *("ffmpeg", "-loglevel", "error", "-i", str(source), "-an", "-vf", timing),
            *("-fps_mode", "passthrough", "-enc_time_base", "filter"),
            *("-c:v", "libx264", "-video_track_timescale", "600", str(uneven)),
        ]
    )
    assert main(["render", str(uneven), str(log), "--sync", "0:02@2"]) == 0
    assert packets(uneven.with_name("uneven-score.mov")) == packets(uneven)


def test_render_clip(session: tuple[Path, Path]) -> None:
    source, log = session
    output = source.with_name("clip.mov")
    arguments = ["render", str(source), str(log), "--clip", "1", "3", "-o", str(output)]
    assert main(arguments) == 0
    assert video.probe(output).duration == pytest.approx(3, abs=0.1)
    assert lit(frame(output, 1.3))[0] < lit(frame(output, 0.7))[0] * 0.7


def test_hdr_video_stays_hdr(session: tuple[Path, Path]) -> None:
    _, log = session
    source = log.with_name("hdr.mov")
    colors = "color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc"
    encoder = ["hevc_videotoolbox", "-profile:v", "main10"]
    if sys.platform != "darwin":
        encoder = ["libx265"]
    video.run(
        [
            *("ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i"),
            f"color=gray:size=640x360:rate=30:duration=3,format=p010le,setparams={colors}",
            *("-c:v", *encoder, "-tag:v", "hvc1", str(source)),
        ]
    )
    assert video.probe(source).hdr
    assert main(["render", str(source), str(log), "--sync", "0:01@2"]) == 0
    before, after = video.probe(source), video.probe(source.with_name("hdr-score.mov"))
    assert after.ten_bit
    assert (after.primaries, after.transfer, after.matrix) == (
        before.primaries,
        before.transfer,
        before.matrix,
    )


def test_captions_command(session: tuple[Path, Path], capsys: pytest.CaptureFixture[str]) -> None:
    source, log = session
    assert main(["captions", str(source), str(log), "--sync", "0:03@2"]) == 0
    subtitles = source.with_suffix(".srt").read_text(encoding="utf-8")
    assert "00:00:03,000 --> 00:00:06,000\nNear 1 - 0 Far" in subtitles
    assert main(["captions", str(source), str(log)]) == 1
    assert "--force" in capsys.readouterr().err


def test_games_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("wally.config.default_path", lambda: tmp_path / "none.toml")
    log = write_log(tmp_path / "log", play((0, "boot"), *points(20, 15), (400, "reset")))
    assert main(["games", str(log)]) == 0
    assert capsys.readouterr().out == "Game 1: Near 15 - 0 Far\n"


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (["--sync", "soon"], "--sync must look like"),
        (["--sync", "1:00@99"], "no event 99"),
        (["--offset", "-9000"], "no scores during this video"),
    ],
    ids=["shape", "event", "offset"],
)
def test_bad_options(
    session: tuple[Path, Path],
    capsys: pytest.CaptureFixture[str],
    extra: list[str],
    message: str,
) -> None:
    source, log = session
    assert main(["captions", str(source), str(log), *extra]) == 1
    assert message in capsys.readouterr().err
