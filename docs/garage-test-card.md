# SPARKBENCH Rev A: garage test card

One page for the bench. Details: `docs/test-plan.md`, safety: `docs/safety.md`, results go in `docs/test-results/`.
Golden references (2026-12-07/08): pickup 497.6 Ω, flex spread 0.30 %, hand flick about +1.4 V / −0.3 V positive first.

## 0. Before every session

- [ ] Board looks clean (no flux or debris around J6/J7, D401, PR1/PR2). JC1 and JC2 clamp modules fitted.
- [ ] JP2 open. J3/J4/J5 empty unless doing section 3.
- [ ] Power the Pico (USB charger or power bank). LED blinks, then steady = server up.
- [ ] Phone or laptop on Wi-Fi **CoilTester** (password `coiltest123`), within about 30 cm (Rev A antenna).
- [ ] Phone browser: **`http://192.168.4.1`** (the web app is on the Pico, no install). Header shows **Connected**.
- [ ] Engineer details: Settings → Engineer mode. The Flutter app is for development only.

## 1. Pickup coil: resistance (P1) and flex (P2), coil on J6

Web app → **Pickup coil**: three buttons (J6 Wire check, J6 Bend test, J7 Signal test), any order. Pickup unplugged from the bike, connector cleaned.

| Step | Do | Pass |
|---|---|---|
| 1 | Wire check: coil on J6 | GOOD: 50–1000 Ω, or within ±15 % of the saved known-good one (golden: 497.6 Ω). Open = broken, < 5 Ω = shorted |
| 2 | Bend test 30 s: bend the lead at the coil body, along the wire, at the connector | GOOD: spread < 2 %, no break |

Failing step 2 with a good step 1 = intermittent wire or connector (the most common field fault).

## 2. Pickup coil: voltage curve (P4, P6), coil on J7

J7 is for pickup coils only: never a CDI output or an ignition coil.

| Step | Do | Pass |
|---|---|---|
| 3 | (automatic) The tester checks its signal input at power-up with J7 empty; the app repeats it quietly. Only if the app says "Signal input not ready": unplug J7, press CHECK | READY (errors about 6 / 1.4 / 0.5 %). FAULT: clean flux around J7/D401, check J7 ≈ 169 kΩ unpowered |
| 4 | Coil on J7, Start, then **5 swipes** of a steel tip or magnet past the face, touching it lightly, **always the same direction** | GOOD: at least 0.3 V, same polarity order as the known-good one (golden: positive first), **strength** (pulse area, V·ms, does not depend on the swipe speed) 80–140 % of the known-good one; below 60 % = BAD (weak magnet, damaged face, shorted turns) |
| P6 | Engineer mode: range ±5 V and the load selector; pendulum, 3 passes each: no load, 10 kΩ, 1 kΩ | 1 kΩ peak drops < 30 % against no load |

Hand flicks vary by 2× or more: judge shape and polarity by hand, amplitude only with the pendulum (or the rig).
No pulse at all with a good resistance: magnet or air gap problem, or the tip is damaged.

## 3. DC-CDI + ignition coil spark test (Stage 7, first time)

**Not yet run on Rev A.** Web app → **DC-CDI + ignition coil** (it walks through the steps below). The Pico runs from a
power bank or charger: **no USB to a laptop while the CDI is powered** (safety rule 5). Keep the phone awake and near:
if the app loses contact for 5 s the tester switches the CDI power off. The red **STOP** bar stops everything.

Needs: ignition coil (e.g. GY6), spark plug + cap or adjustable gap, in a closed non-conductive box ≥ 30 cm from the board,
phone and laptop; 12 V supply with current limit 1–2 A (or battery + 5 A fuse); 10 kΩ / 5 W discharge resistor.

Wiring, everything **off**:
- CDI `+12 V` ← J3 +, CDI ground ← J3 − (GND_P). Supply into J1.
- CDI trigger (pickup) input ← J5.1, its return ← J5.3. Single-wire trigger CDI (no return pin; the pickup returns through the frame = CDI ground): J5.1 only, J5.3 open, the return goes through CDI ground ← J3 − (same net). J5.2 (kill) only if the CDI has a kill wire; otherwise open.
- CDI output → coil primary; coil primary return and plug body → CDI ground. Plug lead into the box.
- ARM switch off, E-STOP within reach.

| Step | Do | Pass |
|---|---|---|
| 1 | Supply on, ARM switch on, app: "Switch on the CDI power" | red HIGH VOLTAGE bar, current < 0.5 A idle |
| 2 | App runs 600 RPM, gentle trigger (+2 / −1 V, 500 / 200 / 300 µs), 8 s; answer what you see | regular spark in the box |
| 3 | No spark: the app tries **digital** (a real pickup shape, + − + then −, 3.5 ms lobes at 460 RPM, scaled with speed: Hero Splendor-type digital CDIs fire only on this), then steps the trigger up (+3.5 V, +6 V, negative-only, then **flipped** = negative first, then **maximum** = negative first, +8 V, 100 Ω) | spark; needing more than gentle = CHECK (C6). Single-wire trigger CDIs may fire only on flipped: note it for that model |
| 4 | App runs 1500, 3000, 6000 RPM, 8 s each | steady spark at every step |
| 5 | The app switches off at the result. Supply off, wait 30 s, discharge the CDI output with the 10 kΩ / 5 W before touching | — |

Compare a suspect CDI with the golden one on the same coil and the same settings: no spark where the golden sparks = CDI fault.
A suspect coil: swap it into the golden CDI's setup; no spark (or weak, yellow) = coil fault.

## Record

The app saves each result on the phone (Saved results → Show as text to copy). Test a known-good pickup first and press
"Save as known-good pickup": later pickups are compared with it.
