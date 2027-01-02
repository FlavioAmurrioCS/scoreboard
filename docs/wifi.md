# Wi-Fi page

The logger creates its own Wi-Fi network, called `Scoreboard`. It works without
internet and without an app.

## Set it up once

1. Connect the logger to the computer over USB.
2. Run `uv run wally wifi` in `tools/` to see the password. Each board makes its
   own password the first time it starts.
3. Join the network on the phone.

## After a game

1. Join the `Scoreboard` network. The phone may warn that it has no internet.
2. Open `http://192.168.4.1` in the browser. This also sets the logger's clock.
3. Tap **Download log**.
4. Send the log to the computer with the video, and pass it to `wally` as it is.

Do this before switching the scoreboard off. The logger has no clock module yet,
so it can only date the events since it started.

## Addresses

| Request | Answer |
|---|---|
| `GET /` | The page |
| `GET /status` | `home`, `guest`, `seq`, `clock_set` and `log_ok` as JSON |
| `GET /log` | The log as a file |
| `POST /time` | Takes the UTC time in milliseconds as the body |

The page can't clear the log. Use `wally pull --clear` for that.
