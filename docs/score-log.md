# Score log

The logger writes one JSON object per line, and only ever adds lines:

```json
{"seq":41,"boot":7,"up_ms":812345,"utc_ms":1798600000000,"type":"home_inc","home":12,"guest":9}
```

| Field | Meaning |
|---|---|
| `seq` | Event number. It keeps counting up after a restart. |
| `boot` | How many times the logger has started. |
| `up_ms` | Milliseconds since that start. |
| `utc_ms` | Milliseconds since 1970 in UTC. `null` on a logger without a clock. |
| `type` | `boot`, `clock`, `reset`, `home_inc`, `home_dec`, `guest_inc` or `guest_dec` |
| `home`, `guest` | The score after the event, from 0 to 99. |

A `clock` event means that a phone set the time. It dates every event of the same
boot, including the earlier ones. `wally pull` also fills in a missing `utc_ms`
before it saves the log. The other commands leave out events that still have no
time. A last line that is cut off, from a power loss, is ignored.

## Cleanup

- Changes within 4 seconds of each other count as one. This hides a double
  click and the hold that fixes it.
- A reset continues the same game if someone then counts back up to about the
  old score. Pauses in the count can be up to 8 seconds.
- Any other reset starts a new game, if the old one had at least 5 points.

## Edits

To fix a mistake without changing the log, list the fixes in a file and pass it
with `--edits`:

```json
{"type":"drop","seq":57}
{"type":"set","after":63,"utc_ms":1798600500000,"home":14,"guest":9}
```

`drop` removes an event, and `set` adds a score after event 63. Both also change
the later scores of that game to match.
