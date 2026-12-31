"""Read what a video says about itself."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING
from typing import Final

if TYPE_CHECKING:
    from pathlib import Path

HDR_TRANSFERS: Final = frozenset({"arib-std-b67", "smpte2084"})
QUARTER_TURN: Final = 90


class VideoError(RuntimeError):
    """A video that can't be used."""


@dataclass(frozen=True, slots=True)
class Video:
    """The properties that matter for the overlay."""

    path: Path
    duration: float
    # As displayed, after rotation.
    width: int
    height: int
    bit_rate: int | None
    ten_bit: bool
    primaries: str | None
    transfer: str | None
    matrix: str | None
    # From the iPhone Camera app. None for most edited videos.
    start_utc_ms: float | None

    @property
    def hdr(self) -> bool:
        return self.transfer in HDR_TRANSFERS


def run(command: list[str]) -> str:
    """Run a command and return its output."""
    try:
        done = subprocess.run(command, check=True, capture_output=True, text=True)  # noqa: S603
    except FileNotFoundError as error:
        msg = f"{command[0]} isn't installed. Run `mise install`."
        raise VideoError(msg) from error
    except subprocess.CalledProcessError as error:
        msg = f"{command[0]} failed:\n{error.stderr}"
        raise VideoError(msg) from error
    return done.stdout


def _dict(value: object) -> dict[str, object]:
    return {str(k): v for k, v in value.items()} if isinstance(value, dict) else {}


def _list(value: object) -> list[dict[str, object]]:
    return [_dict(item) for item in value] if isinstance(value, list) else []


def _known(value: object) -> str | None:
    return value if isinstance(value, str) and value not in {"unknown", "reserved"} else None


def parse(path: Path, output: str) -> Video:
    """Read the JSON that ffprobe writes."""
    data = _dict(json.loads(output))
    form = _dict(data.get("format"))
    streams = _list(data.get("streams"))
    if not streams or "duration" not in form:
        msg = f"{path.name} has no video"
        raise VideoError(msg)
    stream = streams[0]
    width, height = int(str(stream["width"])), int(str(stream["height"]))
    for side in _list(stream.get("side_data_list")):
        if abs(int(str(side.get("rotation", 0)))) % 180 == QUARTER_TURN:
            width, height = height, width
    created = _dict(form.get("tags")).get("com.apple.quicktime.creationdate")
    rate = stream.get("bit_rate")
    return Video(
        path=path,
        duration=float(str(form["duration"])),
        width=width,
        height=height,
        bit_rate=int(str(rate)) if rate is not None else None,
        ten_bit="10" in str(stream.get("pix_fmt")),
        primaries=_known(stream.get("color_primaries")),
        transfer=_known(stream.get("color_transfer")),
        matrix=_known(stream.get("color_space")),
        start_utc_ms=(
            datetime.fromisoformat(created).timestamp() * 1000 if isinstance(created, str) else None
        ),
    )


def probe(path: Path) -> Video:
    """Read a video's properties with ffprobe."""
    if not path.is_file():
        msg = f"{path} doesn't exist"
        raise VideoError(msg)
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-of", "json"]
    return parse(path, run([*command, "-show_streams", "-show_format", str(path)]))
