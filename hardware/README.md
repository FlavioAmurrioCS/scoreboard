# Hardware

## Design

The XIAO ESP32-C6 goes inside the scoreboard. It reads the original button box,
logs each press, and then presses the inputs of the original board. The original
electronics still run the display.

Version 1 reuses the button box, the jack and the end cap. Version 2 replaces
them with a printed end cap that has the buttons built in.

- **Buttons:** the two signal wires from the jack move from `LED1` and `LED2` to
  the XIAO. The ground wire stays on `GND`. Moving the two wires back undoes the
  change.
- **Inputs of the original board:** T3 and T4 connect `LED2` and `LED1` to `GND`,
  which is what the buttons did.
- **Position:** over the unused `USB2` pads, with the USB-C port in the end cap's
  opening. Put insulation under the XIAO, because those pads are bare. Hold it
  firmly, because plugging in a cable pushes on it.
- **Power:** straight from the battery through T1 and T2. See below.
- **Clock:** a DS3231 module, because the switch also turns off the XIAO.
- **Antenna:** the external one, by the front window or a plastic end cap. The
  metal case blocks the signal.

## Wiring

![Wiring of the XIAO inside the scoreboard](wiring.svg)

Nobody has built this circuit yet. Run the bench test below before connecting it
to the scoreboard.

- **T1 follows the scoreboard's switch.** The switch pin nearest `USB1` is at
  battery voltage when off and near 0 V when on. A P-channel
  MOSFET needs exactly that signal. The XIAO turns on and off with the scoreboard.
- **T2 blocks the XIAO's charger.** With USB plugged in, the XIAO's `5V` pin turns
  T2 off, so only the scoreboard's own charger reaches the battery.
- **The capacitor** covers the short current bursts of Wi-Fi.
- **The 10k resistors** stop false presses while the XIAO starts.

Capacitor B was the first choice for power. It was 0.19 V below the battery, and
a small diode next to it may limit the current. T1 and T2 lose about
0.05 V at 0.3 A. The XIAO's regulator loses about 0.1 V more, so the chip should
get its minimum of 3.0 V until the battery is down to about 3.2 V.

An AO3401A in the SOT-23 package has the gate on pin 1 and the source on pin 2.
The drain is pin 3, the one by itself. Check the datasheet of the part you buy.

### Bench test

Use a spare battery and a loose XIAO, without the scoreboard. A wire from the gate
of T1 plays the switch.

1. Gate of T1 to battery `+`: the XIAO is off, and its `BAT +` is near 0 V.
2. Gate of T1 to `GND`: the XIAO starts, and its `BAT +` is within 0.1 V of the
   battery.
3. Lift the battery off and plug in USB: the battery side of T1 stays near 0 V.
4. With the battery and USB both connected, the current into the battery is zero.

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

The outputs are high while a button is pressed. The XIAO also uses GPIO3 and
GPIO14 to select the external antenna. Attach the antenna before turning it on,
or the Wi-Fi signal is very weak.
