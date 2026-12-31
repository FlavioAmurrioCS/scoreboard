# wally

Adds the score to Wallyball videos, using the log from the scoreboard's logger.

```sh
cd tools
uv run wally games LOG            # list the games in a log
uv run wally captions VIDEO LOG   # write an .srt file and a chapter list
uv run wally render VIDEO LOG     # write a copy of the video with the score
```

`render --clip 5:00 60` renders one minute that starts at 5:00, for a quick
look before a full render.

## Match the log with the video

An iPhone stores the start time in each video, and `wally` reads it from there.
Pick one of these if the score changes at the wrong moment:

- `--offset 1.5` shows every change 1.5 seconds later.
- `--sync 12:34@41` says that event 41 of the log happens at 12:34 in the
  video. Use it for videos without a start time, such as an edited one.

## Settings

`~/.config/wally/config.toml` is optional. These are the defaults:

```toml
offset = 0.0
home_label = "Near"
guest_label = "Far"
position = "top-left"  # or top-right, bottom-left, bottom-right
```
