# SPARKBENCH mainboard Rev A: bring-up results

Plan: `docs/bring-up-revA.md`. Board: JLCPCB order Y30-2414780A. Results are the user's bench measurements; Claude only logs them.

## Stage 0: bare board (2026-11-30, board #1, nothing fitted)

| Check | Result |
|---|---|
| Slot cut through, no copper bridges, silkscreen fine, no scratches | OK |
| GND_L to GND_P | open |
| AGND to GND_L | 0.2 ohm (net tie NT1; probe leads) |
| AGND to GND_P | open |
| 3V3 to GND_L | open |
| 3V3A to AGND | open |
| VSYS to GND_L | open |
| 12V_RAW to GND_P | open |
| 3V3_P to GND_P | open |
| 12V_MID to GND_P | open |
| 12V_ARMED to GND_P | open |
| 3V3 (J8.1) to J1 + | open |

**Stage 0 passed.** Next: stage 1 (logic power).

## Assembly, first pass (2026-11-30)

Soldered by the user: U403, C405, C406, R416, the peak-hold group (D402, D403, R417 to R420, C407, C408), the Pico sockets and SW301.
R210 fitted with a 10 Ω through-hole resistor (no 10 Ω 0805 on hand), bent to fit the 0805 pads. User checked for shorts visually.
Not yet measured: Stage 1 power checks.
