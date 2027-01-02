# Hardware

## Design

The XIAO ESP32-C6 goes inside the scoreboard. It reads two new buttons on an
end cap, logs each press, and then presses the inputs of the original board.
The original electronics still run the display.

- **Inputs of the original board:** one NPN transistor per button connects
  `LED1` or `LED2` to `GND`. A 1k resistor goes between the XIAO's pin and the
  transistor's base.
- **Power:** probably from the `+` tab of capacitor B, which turns off with the
  scoreboard. The XIAO and the scoreboard each have a charger, so don't connect
  them until the power circuit is drawn. A diode has to stop the XIAO from
  charging the scoreboard's battery.
- **Clock:** a DS3231 module, because the switch also turns off the XIAO.
- **Antenna:** the external one, by the front window or a plastic end cap. The
  metal case blocks the signal.

## Findings from photos

| Part | Finding |
|---|---|
| Battery | One lithium cell, 3.7 V and 2000 mAh, on connector `BAT1` |
| Button wires | White, on pads `GND`, `LED2` and `LED1` |
| Spare pads | `GND`, `LED3` and `LED4` |
| Case | Metal body, plastic end caps, clear front window |

## Measurements

Fill this in before connecting a board. Voltages are relative to `GND`, with
the battery at 3.86 V.

| Measurement | Result |
|---|---|
| Pad that the red button connects to `GND` | `LED2` |
| Pad that the green button connects to `GND` | `LED1` |
| Idle voltage of `LED1` and `LED2` | 3.7 V each |
| Voltage of `LED1` and `LED2` while pressed | 0 V each |
| Hold time that takes a point away | |
| Hold time of both buttons that resets the score | |
| Score after holding a button at 0 | |
| Score after pressing a button at 99 | |
| Depth from the circuit board to the back of the case | 10.7 mm |
| Free space next to the battery | 20.8 mm in one direction |
| Circuit board, from a photo | about 167 by 67 mm |
| Free area by the button wires, from a photo | about 30 by 27 mm |
| Outside size of the end cap | 75 by 24 mm |
| Inside size of the end cap | |

| Point in the power circuit | Switched off | Switched on |
|---|---|---|
| Switch pin nearest `BAT1`'s edge of the board | 0.038 V | a few mV |
| Middle switch pin | 3.863 V | 3.787 V |
| Switch pin nearest `USB1` | 3.863 V | a few mV |
| `Q3`, the leg facing `BAT1` | 3.8 V | 3.8 V |
| Capacitor A, next to `USB1` | 0 V | 0 V |
| Capacitor B, the tilted one | drains slowly from 3 V | 3.6 V |

Capacitor B was at 2.3 V and still falling when the reading ended.

The hold times set `PulseTiming` in `firmware/lib/score_core`.

## Pins

| Signal | ESP32-WROOM-32 breadboard | XIAO ESP32-C6 |
|---|---|---|
| HOME button to ground | GPIO25 | D0 (GPIO0) |
| GUEST button to ground | GPIO26 | D1 (GPIO1) |
| HOME output to transistor | none | D2 (GPIO2) |
| GUEST output to transistor | none | D3 (GPIO21) |

The outputs are high while a button is pressed.
