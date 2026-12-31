# scoreboard

[![test](https://github.com/FlavioAmurrioCS/scoreboard/actions/workflows/main.yaml/badge.svg)](https://github.com/FlavioAmurrioCS/scoreboard/actions/workflows/main.yaml)

Wallyball score logging, video overlay and remote display.

A small board between the scoreboard's buttons and its display filters out
double clicks and logs every score change. A laptop tool matches that log with
the game video and adds the score.

- `tools/`: `wally`, the Python tool that runs on the laptop
- `firmware/`: the logger, for ESP32 boards
- `hardware/`: wiring, measurements and the enclosure
- `docs/`: file formats and guides

## Development

`.config/mise/config.toml` pins the tools.

```sh
mise install
mise run setup  # sync vale styles, install the git hooks
mise run lint   # every pre-commit hook on every file
mise run test   # every test
```

## License

`scoreboard` is distributed under the terms of the [MIT](LICENSE) license.
