# Architecture

Block diagram: [`hardware/diagrams/system-block-diagram.drawio.svg`](../hardware/diagrams/system-block-diagram.drawio.svg)

![System block diagram](../hardware/diagrams/system-block-diagram.drawio.svg)

## Layers

1. **Units under test (UUT):** pickup coil, CDI (AC/DC), ignition coil + spark gap; optional motor
   rig with a reluctor disc.
2. **Analog front-end (AFE):** one block per measurement channel, each on its own perfboard
   module at first (easy to debug and replace). They connect to the Pico board through a common
   header: 3V3, 5V, GND, signals.
3. **Pico W controller:** RP2040 ADC (12-bit, 500 kS/s shared), PIO for µs-accurate edge timing and
   trigger generation, GPIO for range/arm switching, CYW43439 for Wi-Fi/BLE.
4. **Transport:** Wi-Fi HTTP JSON (Phase 1). WebSocket streaming for waveforms (Phase 3).
   BLE GATT (Phase 7).
5. **App (Flutter):** connect, live values, guided test sequences, PASS/FAIL against spec
   presets, reports.

## Measurement channels

| Channel | Purpose | Circuit block | Pico resources | Phase |
|---|---|---|---|---|
| CH-R2 | 2-wire resistance 20 Ω – 200 kΩ (P1, I2) | Ratiometric divider, 1 k / 10 k ranges. Perfboard: Pico ADC0-2. **PCB (proposed): ADS1115**, see `hardware/circuits/ch-r2-pcb.md` | GP14, GP15 (+ I²C on the PCB) | **1** |
| CH-R4 | 4-wire low ohm 0.05 – 10 Ω (I1) | LM317 100 mA CC source + ADS1115 (I²C) | I2C0 GP4/GP5, GP13 enable | 4 |
| CH-INS | Insulation / leakage (P3, I3) | 50 V boost (nixie-type HV module) + 1 MΩ sense + ADS1115 | ADS1115 ch, GP12 enable | 4 |
| CH-PU | Pickup signal input ±100 V (P4–P6) | Fixed HV divider + 3 switched ranges + 1.65 V bias → buffer → ADC; dual comparator → PIO. **Proposed:** see `hardware/circuits/ch-pu-pickup.md`, pins in `docs/pin-budget.md` | GP26, GP2, GP3, SPI0 | 2 |
| CH-TG | Trigger generator (simulated pickup) | **Proposed:** CD4052B mux between DAC-set V_AMP+ / V_AMP− and GND, optocoupler selects, isolated I²C measurement, see `hardware/circuits/ch-tg-trigger.md` | GP6, GP7 (+ expander and isolated I²C) | 3 |
| CH-HV | CDI output / coil flyback 0 – 500 V | 100:1 HV divider, peak detector with reset, comparator → PIO | ADC1 (muxed), GP19, GP20 | 3 |
| CH-I | Primary / supply current | 10 mΩ shunt + LM358 gain stage | ADC2 (muxed) | 3–5 |
| CH-SP | Spark detection | HT-lead inductive loop → RC → LM393 → PIO | GP21 | 5 |
| DRV | Coil driver (TCI dwell) | Opto (6N137) → ignition IGBT (ISL9V3040 / BU941ZP) | GP22 + arm switch | 5 |
| RIG | Motor + optical RPM sensor | PWM motor driver + TCRT5000/slot sensor | GP10, GP11 | 2 (optional) |

The Pico has only three usable ADC inputs (GP26-28), so from Phase 2 on the analog channels go
through a **CD4051 analog mux** or an external ADS1115. That decision gets made at Phase 2.

## Pin map (Phase 1)

Source of truth: `firmware/src/hw_pins.py`.

| Pin | Function |
|---|---|
| GP4 / GP5 | I²C0 SDA / SCL: ADS1115 module JM1 (0x48), MCP23017 U2 (0x20) and U3 (0x21) |
| GP20 | EXP_RESET: both MCP23017 RESET (low = reset), pull-up R303 |
| ADS1115 AIN0 | CH-R2 node (DUT+), via R_S + BAT54S clamp |
| ADS1115 AIN1 / AIN2 | CH-R2 top of the 1 kΩ / 10 kΩ reference |
| GP14 | CH-R2 drive, 1 kΩ range (output high = active, input = off) |
| GP15 | CH-R2 drive, 10 kΩ range |
| LED (WL_GPIO0) | Status: blinking = connecting, solid = ready |

## Data protocol — HTTP JSON (`/api/v1`)

The device runs an HTTP server on port 80. Every response is JSON and includes CORS headers, so the
Flutter **web** build can call it.

| Method | Path | Response |
|---|---|---|
| GET | `/api/v1/info` | `{device, fw_version, ip, mode, uptime_s, lead_ohms, features, pickup_ready}`; `features` lists `resistance`, `flex`, `pickup`, `cdi`; `pickup_ready` = the last CH-PU self-test passed (run at power-up since fw 0.3.9, J7 normally empty), `null` = not run |
| GET | `/api/v1/resistance?range=auto\|1k\|10k` | Resistance result (below) |
| POST | `/api/v1/calibrate/zero` | Measures with clips shorted, stores the lead offset → `{ok, lead_ohms}` |
| POST | `/api/v1/resistance/flex?seconds=40` | P2: CH-R2 reads over and over for 1–120 s while the lead is flexed (the request takes that long) → flex result (below) |
| POST | `/api/v1/pickup/selftest` | CH-PU self-test, **J7 open** → `{ok, pass, v_bias, results{100,20,5}}`; stores the per-range gain used by captures |
| POST | `/api/v1/pickup/capture?range=100\|20\|5&load=none\|10k\|1k&timeout_s=15` | P4/P6: waits up to `timeout_s` (1–30) for one pulse on J7 → capture result (below) |
| POST | `/api/v1/pickup/log?range=20\|5\|100&seconds=30&thr_v=0.3` | Engineer: records every lobe on J7 for `seconds` (1–60) → `{range, full_scale_v, seconds, thr_v, rate_hz, clipped, dropped, count, csv: "t_ms,dur_us,peak_v,t_peak_ms\n…"}` (one row per excursion beyond ±`thr_v`; up to 2000). Blocks the tester while it runs |
| GET | `/api/v1/cdi/status` | CDI spark-test session → `{ok, armed, running, run_id, last_run, last_disarm, run_params, sense{mid_live, armed_live}, readback?}`. **Polling it is the dead-man signal**: while armed, no poll for 5 s disarms. `readback` (JM2: `v_out`, `v_amp_pos`, `v_amp_neg`, `v_armed`) only while armed and not running |
| POST | `/api/v1/cdi/arm` | Weld check, K1, Q2 (power-arm.md); starts the hardware watchdog → status, or 409 `arm failed: …` |
| POST | `/api/v1/cdi/run?rpm=600&pos_us=500&gap_us=200&neg_us=300&v_pos=2&v_neg=1&source=470&order=pos&seconds=10` | Starts a trigger run in the background (1–30 s, limits in tgmath; `order` = which pulse comes first, `pos` or `neg`; optional `pattern=p3500,g500,n3500,...` (p = positive, n = negative, g = 0 V, µs each, up to 16 steps) replaces pos/gap/neg/order) → status; the result appears in `last_run` `{id, status: done\|late\|stopped\|disarmed\|error, events, period_us, late_max_us, shape, order, rpm}` with `id` = the `run_id` returned here |
| POST | `/api/v1/cdi/stop` | Stops the run, stays armed → status |
| POST | `/api/v1/cdi/disarm` | Stops, all trigger outputs safe, Q2 then K1 off → status |
| GET | `/` and other paths | The web app from `firmware/src/www` (static files; no route = file). Without `www` on the Pico: a small HTML page |

While the CDI session is armed every other measurement route answers 409 (`disarm first`). The firmware also disarms on its own when the rail drops (ARM switch, E-STOP) and after 120 s armed without a run.

Resistance result:

```json
{
  "ok": true,
  "status": "ok",          // ok | open | short | over_range
  "ohms": 152.3,           // lead offset already subtracted; null if open
  "raw_ohms": 152.7,
  "range": "1k",
  "v_top": 3.212,
  "v_node": 0.418,
  "lead_ohms": 0.4,
  "samples": 64,
  "t_ms": 123456
}
```

Flex result (P2):

```json
{"ok": true, "verdict": "pass", "seconds": 40, "count": 328, "good": 328, "events": [],   // events: {t_ms, status, ohms}
 "baseline_ohms": 497.63, "min": 497.56, "max": 499.04, "mean": 498.19, "spread_pct": 0.297, "max_jump_pct": 0.026}
```

`verdict` is `pass` when there are no events and the spread is below 2 % (test-plan.md P2).

Capture result (P4 / P6):

```json
{"ok": true, "status": "ok",           // ok | no_signal (nothing crossed the trigger within timeout_s)
 "range": "5", "full_scale_v": 5.05, "load": "none", "self_tested": true,
 "pos_peak": 1.37, "neg_peak": -0.285, "first": "pos", "peak_gap_us": 1080, "width_us": 18000,
 "area_pos_vms": 3.8, "area_neg_vms": 3.7, "complete": true,   // lobe areas in V·ms (fw 0.3.8): independent of the swipe speed
 "clipped": false, "advice": null,     // or "small: use a more sensitive range and flick again", "clipped: ..."
 "rate_hz": 57000, "samples": 2050,
 "wave": {"t_us": [0, 35, ...], "v": [0.01, 0.02, ...]}}   // at most 400 points, min/max per bucket (peaks kept)
```

The lobe areas are N × the flux change (Faraday), so a hand swipe at any speed gives the same area; only the peak changes.
`complete` = the pulse was not cut off by the window (signal quiet at the end and + / − areas within 35 %). The garage web app
takes 5 swipes, uses the median of the larger area per swipe as the "strength", and compares it with the saved known-good pickup
(good 80–140 %, bad below 60 %; swipes more than 40 % apart: swipe again).

App: `app/lib/screens/pickup_screen.dart` (Pickup coil tests, opened from the resistance screen's chart icon) uses these routes; auto-range is done in the app (`logic/pickup_range.dart`), one new flick per range step.

Only one long job runs at a time: while a flex test, self-test or capture runs, the other routes answer **409** `{"ok": false, "error": "busy: ..."}`.

Errors: `{"ok": false, "error": "message"}` with HTTP 4xx/5xx.

## Wi-Fi modes

- **AP mode (default):** Pico creates the network `CoilTester` (password in `wifi_config.py`) and
  is reachable at `192.168.4.1`. Works anywhere, including a garage with no router.
- **STA mode:** Pico joins your Wi-Fi network. It falls back to AP mode if it can't connect within
  15 s. The IP is printed on the USB serial console.

## Power

12 V bench supply / battery → fuse → buck converter (MP1584 / LM2596 module) → 5 V → Pico VSYS
(through a Schottky diode so USB and VSYS can both be connected). From Phase 3 on, the Pico side
stays electrically separate from the HV stages, apart from the defined divider/opto paths. See
`docs/safety.md`.
