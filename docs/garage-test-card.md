# SPARKBENCH Rev A: garage test card

One page for the bench. Details: `docs/test-plan.md`, safety: `docs/safety.md`, results go in `docs/test-results/`.
Golden references (2026-12-07/08): pickup 497.6 Ω, flex spread 0.30 %, hand flick about +1.4 V / −0.3 V positive first.

## 0. Before every session

- [ ] Board looks clean (no flux or debris around J6/J7, D401, PR1/PR2). JC1 and JC2 clamp modules fitted.
- [ ] JP2 open. J3/J4/J5 empty unless doing section 3.
- [ ] Power the Pico (USB charger or power bank). LED blinks, then steady = server up.
- [ ] Phone or laptop on Wi-Fi **CoilTester** (password `coiltest123`), within about 30 cm (Rev A antenna).
- [ ] App connects to `192.168.4.1`. Resistance screen with J6 open shows **open**.

## 1. Pickup coil: resistance (P1) and flex (P2), coil on J6

Pickup unplugged from the bike, connector cleaned.

| Step | Do | Pass |
|---|---|---|
| 1 | Self-test (resistance screen) | ok |
| 2 | Coil on J6, read resistance | 80–500 Ω and within ±10 % of the same model's good unit (golden: 497.6 Ω). 0–5 Ω = short, open = broken |
| 3 | Pickup screen, flex test 40 s: bend the lead at the coil body, along the wire, at the connector | PASS: spread < 2 %, 0 events |

Failing step 3 with a good step 2 = intermittent wire or connector (the most common field fault).

## 2. Pickup coil: voltage curve (P4, P6), coil on J7

J7 is for pickup coils only: never a CDI output or an ignition coil.

| Step | Do | Pass |
|---|---|---|
| 1 | J7 **empty**, pickup screen, Run self-test | READY (errors about 6 / 1.4 / 0.5 %). FAULT: clean flux around J7/D401, check J7 ≈ 169 kΩ unpowered |
| 2 | Coil on J7, range auto, no load, Capture, flick a steel tab or magnet past the tip (flick again when asked) | a clear pulse, peaks well above 0.5 V, **same polarity order as the good unit** (golden: positive first) |
| 3 | P6: pendulum pass, fixed ±5 V, 3 passes each: no load, 10 kΩ, 1 kΩ | 1 kΩ peak drops < 30 % against no load |

Hand flicks vary by 2× or more: judge shape and polarity by hand, amplitude only with the pendulum (or the rig).
No pulse at all with a good resistance: magnet or air gap problem, or the tip is damaged.

## 3. DC-CDI + ignition coil spark test (Stage 7, first time)

**Not yet run on Rev A.** Needs the app's spark test (being added) so the Pico runs on a power bank over Wi-Fi:
**no USB to a laptop while the CDI is powered** (safety rule 5).

Needs: ignition coil (e.g. GY6), spark plug + cap or adjustable gap, in a closed non-conductive box ≥ 30 cm from the board,
phone and laptop; 12 V supply with current limit 1–2 A (or battery + 5 A fuse); 10 kΩ / 5 W discharge resistor.

Wiring, everything **off**:
- CDI `+12 V` ← J3 +, CDI ground ← J3 − (GND_P). Supply into J1.
- CDI trigger (pickup) input ← J5.1, its return ← J5.3. J5.2 (kill) only if the CDI has a kill wire; otherwise open.
- CDI output → coil primary; coil primary return and plug body → CDI ground. Plug lead into the box.
- ARM switch off, E-STOP within reach.

| Step | Do | Pass |
|---|---|---|
| 1 | Supply on, ARM switch on, app: arm | weld check ok, ARMED shown, current < 0.5 A idle |
| 2 | Spark test 600 RPM, biphasic 500 / 200 / 300 µs, +2 V / −1 V, 10 s | regular spark in the box |
| 3 | No spark: raise +V in 1 V steps up to +5 V, then try swapping the polarity (−first) | spark; note the lowest +V that fires (C6) |
| 4 | RPM steps 1000, 3000, 6000, 10 s each | spark at every step, no misses heard or seen |
| 5 | Disarm, supply off, wait 30 s, discharge the CDI output with the 10 kΩ / 5 W before touching | — |

Compare a suspect CDI with the golden one on the same coil and the same settings: no spark where the golden sparks = CDI fault.
A suspect coil: swap it into the golden CDI's setup; no spark (or weak, yellow) = coil fault.

## Record

For each unit: date, bike/model, part, readings, PASS/FAIL. Keep the golden unit's numbers as the reference.
