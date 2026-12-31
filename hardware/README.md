# Hardware

## Design

The XIAO ESP32-C6 goes inside the scoreboard. It reads two new buttons on an
end cap, logs each press, and then presses the inputs of the original board.
The original electronics still run the display.

- **Inputs of the original board:** one NPN transistor per button connects
  `LED1` or `LED2` to `GND`. A 1k resistor goes between the XIAO's pin and the
  transistor's base.
- **Power:** the scoreboard's battery, after the on/off switch. The XIAO and
  the scoreboard each have a charger, so don't connect them until the power
  circuit is drawn.
- **Clock:** a DS3231 module, because the switch also turns off the XIAO.
- **Antenna:** the external one, by the front window or a plastic end cap. The
  metal case blocks the signal.

## Findings from photos

These need checking with a multimeter.

| Part | Finding |
|---|---|
| Battery | One lithium cell, 3.7 V and 2000 mAh, on connector `BAT1` |
| Button wires | White, on pads that look like `GND`, `LED2` and `LED1` |
| Spare pads | `GND`, `LED3` and `LED4` |
| Case | Metal body, plastic end caps, clear front window |

## Measurements

Fill this in before connecting a board. Unplug the battery for the first two
rows.

| Measurement | Result |
|---|---|
| Pad that the red button connects to `GND` | |
| Pad that the green button connects to `GND` | |
| Idle voltage of `LED1` and `LED2` | |
| Voltage of each switch pin, on and off | |
| Hold time that takes a point away | |
| Hold time of both buttons that resets the score | |
| Score after holding a button at 0 | |
| Score after pressing a button at 99 | |
| Depth from the circuit board to the back of the case | |
| Free space next to the battery | |
| Inside size of the end cap | |

The hold times set `PulseTiming` in `firmware/lib/score_core`.

## Pins

| Signal | ESP32-WROOM-32 breadboard | XIAO ESP32-C6 |
|---|---|---|
| HOME button to ground | GPIO25 | D0 (GPIO0) |
| GUEST button to ground | GPIO26 | D1 (GPIO1) |
| HOME output to transistor | none | D2 (GPIO2) |
| GUEST output to transistor | none | D3 (GPIO21) |

The outputs are high while a button is pressed.
