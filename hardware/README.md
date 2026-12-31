# Hardware

## Measurements

Fill this in before connecting a board to the scoreboard. Measure with the
scoreboard on and the button box unplugged, unless the row says otherwise.

| Measurement | Result |
|---|---|
| Contacts on the 3.5 mm plug | |
| Contacts that the red button connects | |
| Contacts that the green button connects | |
| Idle voltage between each pair of contacts | |
| Current through a pressed button | |
| Shortest press that counts | |
| Hold time that takes a point away | |
| Hold time of both buttons that resets the score | |
| Score after holding a button at 0 | |
| Score after pressing a button at 99 | |

The last three set `PulseTiming` and the limits in `firmware/lib/score_core`.

## Pins

| Signal | ESP32-WROOM-32 breadboard | XIAO ESP32-C6 |
|---|---|---|
| HOME button to ground | GPIO25 | D0 (GPIO0) |
| GUEST button to ground | GPIO26 | D1 (GPIO1) |
| HOME output to optocoupler | none | D2 (GPIO2) |
| GUEST output to optocoupler | none | D3 (GPIO21) |

The outputs are high while a button is pressed. Each one connects through a
resistor to the LED of an optocoupler, so the board and the scoreboard have
separate circuits.
