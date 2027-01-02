# Serial protocol

`wally pull` talks to the logger over USB at 115200 baud. Commands and replies
are lines of text.

| Command | Reply |
|---|---|
| `INFO` | One JSON object: `boot`, `seq`, `up_ms`, `utc_ms` and `log_ok` |
| `LOG` | The whole log, then `END` |
| `WIFI` | One JSON object: `ssid`, `password` and `url` |
| `TIME <utc_ms>` | Sets the clock until the next restart, then `OK` |
| `CLEAR <seq>` | Deletes the log if `seq` is the last event, then `OK` |

Anything else gets `ERROR`. `CLEAR` also resets the score, and event numbers
keep counting up.

## Time without a clock module

A logger that lost power doesn't know the time. `INFO` gives its uptime, so
`wally pull` can work out when it started and date every event since then.
Events from before a restart can't be dated that way. Until the logger has a
clock module, keep it powered from the game until the pull.
