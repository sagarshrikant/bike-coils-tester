# SPARKBENCH mainboard: changes for the next revision (Rev B)

Rev A works and stays in use; no respin is planned. This list collects what a next board should change,
so findings from the Rev A bring-up are not lost. Add an entry whenever a test finds a design issue.
Evidence: `docs/test-results/pcb-revA.md`.

## Design changes

| # | Area | Change | Why (Rev A finding) | Status |
|---|---|---|---|---|
| B1 | Pico antenna (U1) | Rule area under the antenna end of U1, both layers: no copper pour, no tracks, no vias (or let the antenna end overhang the board edge). Re-route the 12 tracks that cross it. | GND_L pour under the antenna (Claude's routing miss): STA RSSI −80 dBm, AP visible only at about 30 cm, phone web load about 45 s (2026-12-07/08) | to do |
| B2 | CH-R2 TVS D201 | Higher stand-off TVS, e.g. SMAJ6.5CA (same SMA footprint); check its leakage at 3.3 V before ordering. | SMAJ5.0CA leaked about 12 µA at 3.2 V and spoiled "open" readings; D201 left off on Rev A (D28) | to do |
| B3 | Armed 12 V rail | Find and fix the extra about 90 mA on the armed rail (137 mA against about 30 mA expected). | Stage 5 (2026-12-05); nothing hot, cause not found yet | open: cause unknown |
| B4 | CH-TG trigger amplitude | Raise the trigger output to about ±20 V (both polarities) with a pickup-like source impedance; today +8 / −3.3 V (mux supply +9 V, DAC_N 3.3 V, −5 V pump). Needs a new output stage (wider supplies or a step-up pulse transformer). | Hero Splendor 6-pin digital DC-CDI: no spark with any Rev A setting (up to +8 / −3.3 V, gaps up to 8 ms), but sparks from a real spinning-magnet pickup that J7 records at about ±10 to ±16 V (garage, 2026-12-20). TVS Pep DC-CDI fires at +2 / −1 V. | lower priority: the Splendor-type CDIs fire at about ±4 V with the right shape (fw 0.3.5 pattern replay, 2026-12-20); a wider range is still useful for marginal units and the late − lobe (rig −3.6 to −4.8 V) |

## Assembly notes (not design changes)

- **Clean the flux around the CH-PU input** (J7, D401, PR1, PR2, R407, R408) after any soldering nearby. The node
  sits behind a 200 kΩ divider, so a few µA of flux leakage fail the self-test (2026-12-08: 25 kΩ under D401).
- **R410 is 84.5 kΩ**, not 10 kΩ (wrong part fitted on Rev A, 2026-12-03).
- Inspect R411-type joints on the range legs: a cold joint opened the ±20 V leg on Rev A.

## Firmware-only fixes (no board change needed)

- RP2350 erratum E9: released CH-R2 drive pins get their input buffer turned off (D31, `firmware/src/rp2pad.py`).
