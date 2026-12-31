"""Draw the score and burn it into a video."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING
from typing import Final

from PIL import Image
from PIL import ImageDraw
from PIL import ImageFont

from wally.video import VideoError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from wally.timeline import Segment
    from wally.video import Video

type Color = tuple[int, int, int]

RED: Final[Color] = (255, 72, 72)
GREEN: Final[Color] = (64, 224, 120)
WHITE: Final[Color] = (255, 255, 255)
GRAY: Final[Color] = (170, 176, 186)
BACKGROUND: Final = (12, 14, 18, 225)
POSITIONS: Final = {
    "top-left": "{m}:{m}",
    "top-right": "W-w-{m}:{m}",
    "bottom-left": "{m}:H-h-{m}",
    "bottom-right": "W-w-{m}:H-h-{m}",
}
# White text at full signal level would glow in HDR video.
HDR_LEVEL: Final = 0.75
DEFAULT_BIT_RATE: Final = 50_000_000
# The lit segments of each digit: top, top right, bottom right, bottom,
# bottom left, top left, middle.
LIT: Final = (
    "012345",
    "12",
    "01346",
    "01236",
    "1256",
    "02356",
    "023456",
    "012",
    "0123456",
    "012356",
)


def _digit(
    draw: ImageDraw.ImageDraw, digit: int, box: tuple[int, int, int, int], fill: Color
) -> None:
    left, top, right, bottom = box
    middle = (top + bottom) // 2
    width = max((right - left) // 5, 2)
    half = width // 2
    lines = (
        (left, top, right, top),
        (right, top, right, middle),
        (right, middle, right, bottom),
        (left, bottom, right, bottom),
        (left, middle, left, bottom),
        (left, top, left, middle),
        (left, middle, right, middle),
    )
    for name in LIT[digit]:
        x1, y1, x2, y2 = lines[int(name)]
        draw.rounded_rectangle((x1 - half, y1 - half, x2 + half, y2 + half), half, fill=fill)


def draw_score(segment: Segment, labels: tuple[str, str], height: int, *, hdr: bool) -> Image.Image:
    """Draw the score graphic, with red for HOME and green for GUEST."""

    def shade(color: Color) -> Color:
        level = HDR_LEVEL if hdr else 1.0
        red, green, blue = (round(part * level) for part in color)
        return red, green, blue

    height = max(height, 40) // 2 * 2
    width = round(height * 2.6) // 2 * 2
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, width - 1, height - 1), height // 8, fill=BACKGROUND)
    font = ImageFont.load_default(height * 0.19)
    small = ImageFont.load_default(height * 0.13)
    digit_width, gap = round(height * 0.24), round(height * 0.15)
    top, bottom = round(height * 0.40), round(height * 0.87)
    sides = ((labels[0], segment.home, RED), (labels[1], segment.guest, GREEN))
    for index, (label, score, color) in enumerate(sides):
        center = round(width * (0.25 + 0.5 * index))
        draw.text((center, height * 0.18), label.upper(), shade(WHITE), font, "mm")
        digits = [int(digit) for digit in str(score)]
        left = center - (len(digits) * digit_width + (len(digits) - 1) * gap) // 2
        for digit in digits:
            _digit(draw, digit, (left, top, left + digit_width, bottom), shade(color))
            left += digit_width + gap
    draw.text((width / 2, height * 0.52), "GAME", shade(GRAY), small, "mm")
    draw.text((width / 2, height * 0.70), str(segment.game), shade(GRAY), font, "mm")
    return image


def _encoder(video: Video) -> list[str]:
    if sys.platform == "darwin":
        profile = "main10" if video.ten_bit else "main"
        options = ["-c:v", "hevc_videotoolbox", "-profile:v", profile]
    else:
        options = ["-c:v", "libx265", "-preset", "fast"]
    return [*options, "-b:v", str(video.bit_rate or DEFAULT_BIT_RATE), "-tag:v", "hvc1"]


def _finish(video: Video) -> str:
    """Return the filters that give the encoder the right pixels and color tags."""
    ten_bit = "p010le" if sys.platform == "darwin" else "yuv420p10le"
    pixels = ten_bit if video.ten_bit else "yuv420p"
    tags = {
        "color_primaries": video.primaries,
        "color_trc": video.transfer,
        "colorspace": video.matrix,
    }
    known = [f"{name}={value}" for name, value in tags.items() if value is not None]
    return ",".join([f"format={pixels}", *([f"setparams={':'.join(known)}"] if known else [])])


def build_command(
    video: Video, playlist: Path, output: Path, position: str, clip: tuple[float, float] | None
) -> list[str]:
    """Build the ffmpeg command."""
    pixels = "yuv420p10" if video.ten_bit else "yuv420"
    alpha = "yuva420p10le" if video.ten_bit else "yuva420p"
    matrix = "bt2020" if video.matrix == "bt2020nc" else "bt709"
    place = POSITIONS[position].format(m=video.height // 30)
    graph = (
        f"[1:v]scale=out_color_matrix={matrix}:out_range=tv,format={alpha}[score];"
        f"[0:v:0][score]overlay={place}:format={pixels}:eof_action=repeat,"
        f"{_finish(video)}[out]"
    )
    seek = ["-ss", str(clip[0]), "-t", str(clip[1])] if clip else []
    hardware = ["-hwaccel", "videotoolbox"] if sys.platform == "darwin" else []
    return [
        *("ffmpeg", "-hide_banner", "-loglevel", "error", "-stats", "-y"),
        *hardware,
        *seek,
        *("-i", str(video.path)),
        *("-f", "concat", "-safe", "0", "-i", str(playlist)),
        *("-filter_complex", graph, "-map", "[out]", "-map", "0:a:0?"),
        *_encoder(video),
        # Keep every frame's own time. iPhone videos have a variable frame rate.
        *("-fps_mode", "passthrough", "-enc_time_base", "filter", "-c:a", "copy"),
        # Phone videos can carry the place where they were recorded.
        *("-map_metadata", "-1", "-movflags", "+faststart"),
        str(output),
    ]


def _write_playlist(
    folder: Path, segments: Sequence[Segment], labels: tuple[str, str], video: Video
) -> Path:
    height = video.height // 8
    lines = ["ffconcat version 1.0"]
    clock = 0.0
    blank = draw_score(segments[0], labels, height, hdr=video.hdr)
    blank.paste((0, 0, 0, 0), (0, 0, *blank.size))
    blank.save(folder / "blank.png")
    for index, segment in enumerate(segments):
        if segment.start > clock:
            lines += ["file blank.png", f"duration {segment.start - clock:.3f}"]
        name = f"{index}.png"
        draw_score(segment, labels, height, hdr=video.hdr).save(folder / name)
        lines += [f"file {name}", f"duration {segment.end - segment.start:.3f}"]
        clock = segment.end
    # The overlay holds the last score. An end time here would add a frame there.
    lines.pop()
    playlist = folder / "scores.ffconcat"
    playlist.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return playlist


def render(  # noqa: PLR0913
    video: Video,
    segments: Sequence[Segment],
    output: Path,
    *,
    labels: tuple[str, str],
    position: str,
    clip: tuple[float, float] | None = None,
) -> None:
    """Write a copy of the video with the score. Segments are relative to the clip."""
    if not segments:
        msg = "the log has no scores during this video"
        raise VideoError(msg)
    partial = output.with_name(f".{output.stem}.partial{output.suffix}")
    try:
        with tempfile.TemporaryDirectory() as name:
            playlist = _write_playlist(Path(name), segments, labels, video)
            command = build_command(video, playlist, partial, position, clip)
            code = subprocess.run(command, check=False).returncode  # noqa: S603
        if code != 0:
            msg = f"ffmpeg failed with exit code {code}"
            raise VideoError(msg)
        os.replace(partial, output)
    finally:
        partial.unlink(missing_ok=True)
