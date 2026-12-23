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

## Stage 1, unpowered checks, Pico not inserted (2026-11-30)

All Stage 1 parts fitted (C204, C205, R301, R302, C301, C302, R210 as 10 Ω through-hole).

| Check | Result |
|---|---|
| 3V3 (J8.1) to GND_L (J8.2), 2000k range | 160 kΩ, climbing to 291 kΩ (capacitors charging) |
| same, 2000 Ω range | about 500 Ω (diode-like path, see below) |
| diode mode, red on 3V3, black on GND_L | OL |
| diode mode, red on GND_L, black on 3V3 | 0.609 V |
| VSYS (J8.13) to GND_L | OL |
| GND_L to GND_P | OL |

Note: the 0.6 V path from GND_L toward 3V3 is the expected IC protection diodes. Nothing is reversed or shorted.

| 3V3 (J8.1) to 3V3A (J10.7), 200 Ω range, unpowered | 10.6 Ω (R210) |
| 3V3A to GND_L, 2000k range, unpowered | climbing from a few hundred to 1830 (capacitors charging), not a short |

## Stage 1, powered from USB only (2026-11-30)

New Pico 2 W inserted (blank, no firmware, onboard LED off as expected). 12 V side not connected.

| Point | Reading |
|---|---|
| 3V3 (J8.1) to GND_L | 3.29 V |
| 3V3A (J10.7) to GND_L | 3.28 V |
| VSYS (J8.13) to GND_L | 4.8 V |

Not yet done: USB current, SW301 reset test, GND_L to GND_P with power on.

| GND_L to GND_P with USB on, 2000k range | OL |
| SW301 reset | 3V3 does not dip (expected: SW301 pulls RUN low, the 3V3 regulator keeps running). PC heard USB disconnect and reconnect, so the reset works. |

**Stage 1 passed** (2026-11-30). USB current not measured.

## Stage 2 assembly (2026-12-01)

Fitted: R303, R310 to R326 (10 kΩ), sockets for U2/U3, and from Stage 4: U401, U402, C402, C403, C404.
R412 (R_B100) was fitted with a 10 kΩ by mistake and removed again. It needs 3 kΩ 0.1 % (SPR-0805 3,00K) at Stage 4.
3V3 to GND_L unpowered, Pico out, chips out: charging curve as before, no short (user: "looks fine").

## Stage 2: I²C scan (2026-12-01)

MicroPython v1.29.0 (RPI_PICO2_W-20260824) flashed on the new Pico 2 W. U2 and U3 fitted in their sockets.
I²C scan (SDA GP4, SCL GP5): **['0x20', '0x21']**, as expected. 0x48 absent (JM1 and the ADS1115 module not fitted yet).
Note: needs the user in group `dialout` (serial port /dev/ttyACM0); worked via `sg dialout`.

Pull defaults read back (EXP1 A/B, EXP2 A/B): 0x04, 0x00, 0x00, 0x00. EXP1.A2 (PU_RANGE100, R324) high, the rest low: as expected.
EXP2.A5 (MID_SENSE) reads 0: expected for now. Its pull-up is R114 on the ARM sheet (Stage 5), not fitted yet. Re-check at Stage 5; it must read 1.
EXP_RESET (GP20) test (`tools/bringup/exp_reset_test.py`): printed `0x1 0xff 0x4` = A0 driven high, then after the reset all inputs and the pulled default again. Passed.

**Stage 2 passed except the ADS1115 (0x48)** (2026-12-01): JM1 header and module not fitted yet. Module pin order must be compared with JM1 first.

## Stage 2 complete (2026-12-01)

JM1 female header fitted; ADS1115 module with male header plugged in after the pin order was checked (VDD, GND, SCL, SDA, ADDR, ALRT, A0 to A3).
I²C scan (`tools/bringup/i2c_scan.py`): **['0x20', '0x21', '0x48']**. **Stage 2 passed.**

## Stage 3: first look at CH-R2 (2026-12-02)

Host tests of the new firmware (ADS1115 driver, `resistance.py`): 13 passed (simulation). Firmware copied to the Pico.
`tools/bringup/r2_check.py`, J6 open, no clamp module in JC1, PR3/PR4 off:
- ADS1115 AIN0..AIN3 at rest: 0.001, 0.0016, 0.002, 0.9364 V (AIN3 is the unconnected spare input, floating).
- 1k range: v_top 3.2934, v_node 3.2811, status over_range, 265 kΩ.
- 10k range: v_top 3.2937, v_node 3.1784, status over_range, 275 kΩ.

The ADS1115 and the I²C path work. **Finding:** with J6 open the node sits 12 mV (1k range) / 115 mV (10k range) below the top, i.e. a steady leak of about 12 µA from the node to ground at 3.2 V (about 275 kΩ). It should read "open". Suspect: D201 (SMAJ5.0CA TVS) leakage near 3.3 V (flagged in the BOM list: "check leakage near 3.3 V"). To test: remove D201 and repeat.

**D201 removed (2026-12-02), repeat of `r2_check.py` with J6 open:** AIN0..AIN2 at rest 0.0445 / 0.0455 / 0.0462 V (floating, no DC path now), 1k range: v_top 3.3181, v_node 3.3177, status `open`; 10k range: v_top 3.318, v_node 3.3149, status `open`; auto: `open` on 10k. Leak now about 0.3 µA. **Cause confirmed: D201 TVS leakage.** See D28.

**Known resistor on J6 (2026-12-02), no clamp module, D201 off:** 47 kΩ (marked value, not measured with a meter).
- 10k range: 46 970.6 Ω (status ok). 1k range: 47 033 Ω (status over_range, as the 1k range limit is 20 kΩ; the number still agrees). auto: 46 958 Ω on the 10k range.
- Deviation from 47 000: about -0.1 %, within the tolerance of the resistor itself. First good CH-R2 reading on the PCB.

**100 Ω (marked) on J6 (2026-12-02):** 1k range 99.72 Ω (status ok, v_node 0.2891 V, v_top 3.1886 V), 10k range 102.5 Ω, auto: 99.73 Ω on the 1k range. Deviation -0.27 % on the 1k range (the 10k range has less resolution at this low value, as expected).

**Clamp module (BAT54S-7-F on adapter) in JC1 (2026-12-02):** wiring BAT54S pin 1 to JC1.3 (AGND), pin 3 to JC1.2 (NODE), pin 2 to JC1.1 (3V3A). Diode-mode check on the bare module: AGND to NODE 266 mV, NODE to 3V3A 266 mV, reverse OL. (With the module plugged into the board, the diode-mode reverse reading NODE to AGND showed about 1.07 V: the other chips' protection diodes and R_REF form a path, not a module fault.)
`r2_check.py`, J6 open, clamp fitted: 1k range v_top 3.3183 / v_node 3.3184, 10k range v_top 3.3182 / v_node 3.3145, status `open` on every range. Same as without the clamp, so the clamp leakage is negligible. (AIN0..2 at rest 0.528 V: floating inputs.)

**Golden pickup coil on J6, clamp fitted (2026-12-02):** 1k range 500.11 Ω (v_node 1.0745 V, v_top 3.2232 V), 10k range 503.46 Ω, auto 500.14 Ω on the 1k range.
Phase 1 perfboard: 508.66 Ω (+1.2 % against the multimeter's 502 to 503 Ω). PCB: 500.1 Ω, which is 0.5 % to 0.6 % below the multimeter value. The multimeter was not read right before this run (step 63 open); its own lead resistance and tolerance can account for 1 to 2 Ω, and the PCB agreed within 0.3 % with the 100 Ω and within 0.1 % with the 47 kΩ resistors.

## Stage 4: CH-PU, first power-on (2026-12-03)

Fitted: R410 to R415, R407, R403, R406, D401, PR1, PR2, R402, R405, R408, R409, J7, JC2, socket and chip U404 (MCP4822-E/P). Peak-hold parts were fitted earlier. R412 now 3 kΩ 0.1 %.
- Unpowered, Pico out: 3V3 to GND_L about 19 kΩ (V_BIAS divider R414 + R415 = 20 kΩ in parallel with the rest), GND_L to GND_P OL.
- U404 pins: 1 = 3.29 V (3V3A), 5 and 7 = 0 V. U404 sits correctly. (An earlier confusion came from probing U404 instead of U401.)
- V_BIAS divider R414/R415 midpoint 1.65 V. **U401 pin 1 (V_BIAS output) 1.65 V.** V_BIAS passes.

## Stage 3: CH-R2 self-test (2026-12-03)

Firmware with the MCP23017 driver and `ResistanceMeter.self_test()` (host tests: 16 passed). `tools/bringup/r2_selftest.py`, J6 empty, clamp in JC1:
- cal1 (PR3, R_CAL1 510 Ω, 1k range): 510.89 Ω, +0.17 %, pass.
- cal2 (PR4, R_CAL2 47 kΩ, 10k range): 46 772 Ω, -0.48 %, pass.
- Overall `ok: True`. Both photo-relays, the expander lines EXP2.A6 / A7 and the reference resistors work. The relays opened again afterwards.

**Stage 3 passed** except the extra known values (47 Ω, 1 kΩ, 10 kΩ), still to do on the bench.

## Stage 4: CH-PU self-test (2026-12-03)

CH-PU firmware (`mcp4822.py`, `pumath.py`, `pickup.py`), `tools/bringup/pu_check.py`, J7 open, JC2 empty.
- First run: V_BIAS 1.656 V; ±100 V step 0.0249 V (+6.4 %); ±5 V step 0.078 V (expected 0.553); ±20 V step 3.3 V (expected 0.125).
- Fault 1: **R410 was a 10 kΩ** (the range-5 leg measured about 10 kΩ), replaced with the 84.5 kΩ SPR-0805. ±5 V then read 0.5557 V (+0.54 %).
- Fault 2: ±20 V showed the full 3.3 V swing = open bottom leg. With the range held on (`pu_hold.py`): U402 pin 5 = 3.3 V, pins 3 and 4 = 1.65 V (switch closes). R411 read 16.5 kΩ across its pads, but a **cold joint** at its node end was the cause. After reflowing R411: ±20 V step 0.1265 V (+1.4 %).
- Final run: `ok: True`, v_bias 1.6556 V. Steps: ±100 V 0.0249 V (+6.5 %), ±5 V 0.5558 V (+0.55 %), ±20 V 0.1265 V (+1.4 %). Comparators toggle on ±5 V and ±20 V (both polarities). The comparator outputs are active-high (pos high above VTHP, neg high below VTHN).
- ±100 V: the step is 25 mV, the same size as buffer offsets and comparator hysteresis, so the comparators are shown but not judged (idle state was pos = 1). The comparator thresholds on that range are therefore only meaningful at real signal levels.
- Gain corrections are stored per range; the ±100 V step is high because of the 4066 on-resistance, which the correction absorbs.

**Stage 4 self-test passed** (2026-12-03). Not yet done: the flick test with the golden pickup on J7, loads PR1/PR2 (P6), JC2 clamp module.

## Stage 4: flick test with the golden pickup on J7 (2026-12-03)

`tools/bringup/pu_flick.py`, JC2 clamp module fitted, golden pickup coil on J7, a small magnet or steel tab moved past the tip by hand.
Pulses are measured against the rest level (the coil is a near-short, so the node rests at V_BIAS·(1 − ratio), not at V_BIAS). Sampling 57 kHz, 2050 samples per capture, no MemoryError after the array change.
- ±100 V range: +0.975 V / −0.100 V, positive first (small: stepped to ±20 V).
- ±20 V range: +1.085 V / −0.219 V, positive first.
- ±5 V range: **+1.370 V / −0.285 V**, positive first, peak gap 1.08 ms, no advice (not small, not clipped).
Waveform on ±5 V (terminal volts relative to rest): slow rise from 0.04 V to the +1.37 V peak over about 17 ms, a fast fall through zero to −0.24 V within about 1 ms, then settling to +0.1 V. Typical pickup shape.
The three flicks were of different strength (hand flicks), so the amplitudes are not comparable between ranges; the amplitude versus RPM (P5) needs the rig.
First attempt (before the fix): peaks read −1.40 / −1.67 V because the conversion used V_BIAS as the rest level; fixed by measuring the rest level first. Second attempt hit MemoryError (lists of tuples); fixed by using arrays.

## Stage 4: load relays PR1 / PR2 (2026-12-03)

`tools/bringup/pu_loads.py`, pickup disconnected, multimeter across J7 while the load is on (board powered).
- PR1 on: about 1 kΩ (R_L1): correct.
- PR2 on: 69 kΩ on the wrong range, then 16.2 to 16.6 kΩ on the 200k range, against about 9.5 kΩ expected. R405 itself measures 10 kΩ out of circuit, so the part is right. The reading is high because the board is powered: the V_BIAS source (1.65 V) behind the 203 kΩ divider pushes current against the meter's test current. Not a fault; PR2 does close and puts a load across J7.
- A quantitative check of both loads should be done with the firmware and a known excitation (rig). Open item for P6.

## Stage 5: 12 V input (2026-12-05)

Supply 12.0 V, limit 100 mA, J1 pin 1 = 12V_IN, pin 2 = GND_P (beeps to JP22). J21/J22 wires first IN, then OUT for the power-up. Q1, U501 to U503, F1 fitted.
- Q1 diode test (corrected): input side (middle pin) to 12V_RAW 0.559 V, other way OL. Gate (square pad) beeps to R101, source to U501 pin 3. (My first Step 96 instruction had the probes the wrong way round.)
- **Reverse test with the four J21/J22 wires IN: supply collapsed to 1.32 V at the 100 mA limit.** With the wires OUT: 0 mA, no voltage drop. So Q1 blocks, but a reverse path exists while the arm chain is closed (relay coil/Q3 body diode path suspected, not traced). **Open item (Rev A finding):** with the real SW1/E-STOP closed, a reversed supply may draw current. Only ever connect the supply the right way round. To be analysed before real battery use.
- Correct polarity, wires OUT: 12V_RAW 12 V, 5V_RAW 5 V, 3V3_P 3.3 V, 12V_MID and 12V_ARMED 0 V, LED101 on, LED102 off, supply current a few tens of mA: **pass**.

## Stage 5: arm stage (2026-12-05)

`tools/bringup/arm_check.py` (modes idle / relay / mid / full), wires in J21/J22, U101 to U104 fitted, U503, U505, U504 (ICL7660) fitted, JP1 without jumper, U511 to U513 and PR5 to PR9 not fitted, Pico on USB.
- Idle: 12V_MID and 12V_ARMED 0 V, Q2 gate 12 V (Q2 off). Reverse polarity with the wires out: 0 mA (Q1 blocks).
- **Fault found and fixed: U503 (78L05) had a bad solder joint** (+5V_P read 0.4 V, then 5 V after resoldering). It was not damaged by the earlier tests.
- Relay only (K1 closed, Q2 off): 12V_MID and 12V_ARMED 0 V, green LED on, 43 mA (meter, 200 mA range).
- PWR_EN only (Q2 on, K1 open): 14 mA. So Q2 and the 12V_MID side are fine.
- Armed (full): 12V_MID, 12V_ARMED 12 V, +5V_P 5 V, +9V_P 9 V, MID_SENSE and ARM_SENSE both LIVE, LED102 on; disarm gives both dead. -5V_P at U504 pin 5: -4.26 V. **Supply current 137 mA (DMM and supply display agree).**
- **Open item:** the armed rail draws about 90 mA more than estimated (about 25 to 30 mA expected). Nothing gets hot (U503, U505, U509, U510, Q2, K1, F2, F3, D101 touched). Not the resistors (R105 3.3k, R106 3.3k, R107 4.7k, R109 2.2k, R110/R112 330 all measured), not the DACs (set to 0 V: no change), not U504 (adds about 9 mA), not a shorted rail (unpowered 12V_ARMED to GND_P reads 4 kΩ). The current starts at 143 mA and creeps down to 136 mA over 20 s. To revisit with the Stage 6 data (JP1 jumper, U510 supplied).
- The supply's own display reads 0 mA below about 10 mA and agrees with the DMM at 130 mA. Use the DMM mA range for small currents.
- R106 and R108/R109 values were confirmed (R106 first looked like 2.2 kΩ because the wrong pad was probed).
- Still to do in Stage 5: fault drops (E-STOP wire, SW301, USB unplug), weld check, isolation with 12 V on, then the current limit raised to 1 A.
- **Fault drops while armed (all pass):** pulling the J21 E-STOP wire (3-4), pulling the J22 E-STOP wire (3-4), pressing SW301 and unplugging USB each dropped 12V_ARMED to 0 V.
- **Weld check:** MID_SENSE LIVE, ARM_SENSE dead: PASS.
- **Isolation with 12 V on:** DC volts between GND_L (J8.2) and GND_P (JP22) floats and settles at 0.00 V, no fixed voltage; resistance with the supply off OL: PASS.
- **Stage 5 passed (2026-12-05)**, except the open 90 mA item and the "remove J21 jumpers: commanded outputs do nothing" tick (covered by the E-STOP wire pulls). Current limit to be raised to 1 A when needed.

## Stage 6: CH-TG first output test (2026-12-05)

`tools/bringup/tg_check.py` (arms the board, DACs 1.0 V / 1.0 V, 100 ohm source impedance, J5 not connected), JP1 jumper on 2-3, U504 (ICL7660), U511 to U513 and PR5 to PR9 fitted. JM2 / second ADS1115 not fitted yet (postponed).
- **The 90 mA armed-rail excess was the 4052 with its supply pin floating** (MUX_VDD unconnected without the JP1 jumper): with the jumper on, the armed current fell from 137 mA to 73 mA. Document: fit the JP1 jumper before arming.
- First run: J5.1 stuck at 1.09 V in every phase. **Two bad solder joints found and reworked: some U510 (4052) legs and U509 (TL072) pin 4 (V-).** With pin 4 open both amplifier outputs sat at the positive rail (9.7 V). Lesson: after the first soldering of fine-pitch ICs, check every leg, not only pin 1.
- After the rework: U509 pin 3 = pin 2 = 1.00 V, V_AMP+ = 2.98 V; pin 5 = pin 6 = 0 V, V_AMP- = -1.00 V. **J5.1 to J5.3: phase A (enabled, no pulse) 0 V, pulse A +2.98 V, pulse B -0.98 V: PASS.**
- Still to do in Stage 6: source impedances PR5/PR6/PR7 under load, kill relays PR8/PR9 on J5.2, disabled state with pulse on, V_AMP/V_OUT readbacks on the second ADS1115 (JM2, postponed), short pulse timing on a scope.
- **Source impedances (tg_imp.py, 1 kohm load across J5, V_AMP+ about 2.98 V):** 100 ohm: 2.45 V, 470 ohm: 1.88 V, 2k2: 0.90 V. Effective series resistance 224 / 596 / 2330 ohm, i.e. the nominal value plus about 125 to 130 ohm (mux + photo-relay on-resistance). PASS. Firmware: add about 127 ohm to the nominal source impedance.
- **Kill relays (tg_kill.py), J5.2 against J5.3:** both off 0 V (floating), KILL_GND (PR8) 0 V, KILL_HI (PR9) 12 V: PASS.
- **Disable (INH):** output disabled with pulse A on: J5.1 floats (about 1 V of leakage with the meter alone, a high-impedance node); with a 1 kohm load across J5 it reads 0 V. The pulse does not reach the output: PASS.
- **Stage 6 status (2026-12-05):** done except the JM2 / second ADS1115 readbacks (V_AMP+, V_AMP-, V_OUT_M, V_ARM_M; module postponed) and the short-pulse timing on a scope.

## Stage 6: trigger sequencer on the board (2026-12-05)

`tools/bringup/tg_run.py` with `arm.py` / `trigger.py` (arm with weld check, then timed pulses), J5 unloaded, 20 MHz scope on J5.1 (ground clip on J5.3 only).
- Slow blink (60 RPM, 300 ms positive pulse, 5 V, LED + 1 kohm on J5): the LED flashes once a second. PASS.
- Biphasic 6000 RPM, 500 us / 200 us gap / 300 us at +3 V / -1 V, 100 ohm source: levels +3 V and -1 V, widths and gap as programmed (the gap was first misread at 100 us/div; at 50 us/div it is 200 us, and a 1000 us gap shows as 1 ms). PASS.
- **Edge times: rise and fall below 20 us (about 10 us)**, from the scope at 10 us/div. The minimum pulse width in the firmware is now 50 us.
- Not done: ringing and overshoot with a real CDI input connected, jitter statistics, the other two source impedances on the scope.

## P2: flex test with the golden pickup on J6 (2026-12-07)

`tools/bringup/p2_flex.py` (CH-R2 auto range, repeated readings for 40 s while the lead is bent by hand at the coil body, along the wire and at the connector), USB only.
- First attempt: `OSError: [Errno 5] EIO` from the ADS1115 (0x48) on the very first reading, before any flexing (no I²C answer). The second run worked; cause not found (module seating after the trip is the suspect). Watch for it again.
- Result: baseline 497.63 Ω (1k range), 328 readings, all ok, **0 events**, min 497.56 Ω, max 499.04 Ω, mean 498.19 Ω, **spread 0.30 %**, largest jump between readings 0.03 %. **Verdict: pass** (limit 2 %).
- 498.2 Ω against 500.1 Ω on 2026-12-02 (-0.4 %): within what the copper's temperature coefficient (about 0.4 % per °C) explains.

## Stage 3: known resistors 47 Ω, 1 kΩ, 10 kΩ on J6 (2026-12-07)

`r2_check.py`, marked values (not measured with a meter):

| DUT | 1k range | 10k range | auto | AIN0..2 at rest |
|---|---|---|---|---|
| 47 Ω | 46.99 Ω (−0.02 %) | 49.74 Ω (low resolution, expected) | 46.99 Ω | 0.000 V |
| 1 kΩ | **1025.94 Ω (+2.6 %)** | 998.77 Ω (−0.12 %) | 1025.95 Ω (1k) | 0.000 V |
| 10 kΩ | 10163 Ω (+1.6 %) | **15373 Ω (+54 %)** | 15372 Ω (10k) | **1.59 / 1.69 / 2.11 V** |

**Finding:** with the 10 kΩ on J6 the node rests at 1.59 V, and the two "top" inputs sit above it (1.69 V, 2.11 V): the released drive pins
GP14/GP15 push current through R_REF into the node. This is **RP2350 erratum E9**: a GPIO left as an input with its input buffer enabled
floats up to about 2.2 V and sources current into a weak load. It explains the numbers: 1 kΩ on the 1k range: GP15 (about 2.1 V) feeds
about 46 µA through R_REF2 into a node at 1.64 V, on top of 1.6 mA from GP14: +2.9 % expected, +2.6 % read. The 10 kΩ on the 10k range:
GP14 feeds the node through only 1 kΩ: large error. Low ohms (47 Ω, 100 Ω) and 47 kΩ (node above 2.2 V) were not affected, which is why
the earlier readings were good.
**Fix (firmware):** `rp2pad.input_off()` turns the input buffer off on each released drive pin (`ResistanceMeter._release`). Re-test pending.
**Re-test with the fix (2026-12-07), USB re-plugged:**
- 10 kΩ: at rest AIN0..2 0.001 / 0.002 / 0.002 V (was 1.59 / 1.69 / 2.11 V). 1k range 10 168 Ω, 10k range 10 179.6 Ω, auto 10 180.5 Ω (10k). The two ranges agree within 0.1 % (was 54 % apart); +1.8 % against the marked value is the resistor's own tolerance.
- 1 kΩ: at rest 0.000 V. 1k range 995.9 Ω, 10k range 998.6 Ω, auto 995.9 Ω (1k). The ranges agree within 0.3 % (was 2.7 % apart).
- **Fix confirmed. Stage 3 complete:** 47 Ω, 100 Ω, 1 kΩ, 10 kΩ, 47 kΩ, the golden pickup and the self-test all pass.

## Stage 6: JM2 readbacks (2026-12-07)

Second ADS1115 module fitted in JM2 (0x49, 12 V side). `tools/bringup/tg_readback.py` (divider maths `tgmath.readback`), 12 V at 100 mA limit, JP1 on 2-3, J5 open.
- I²C scan: 0x20 0x21 0x48 **0x49** 0x60 0x61 (0x49 through the ADuM1250).
- Disarmed: OUT +1.23 V (J5 open, OUT floats; matches the meter), V_AMP+ +0.03 V, 12V_ARMED +0.04 V. V_AMP- reads +0.21 V: the TL072 has no supply while disarmed, so this value means nothing.
- Armed, enabled, no pulse: OUT +0.01 V, V_AMP+ +2.99 V, V_AMP- −1.00 V, 12V_ARMED +11.99 V.
- Pulse A held: OUT **+2.99 V**. Pulse B held: OUT **−0.98 V**. Same as the meter on 2026-12-05 (+2.98 / −0.98 V). Disarm: both sense lines dead. **PASS.**
- **One-off weld-check failure:** the first `tg_readback.py` run stopped at the weld check (ARM_SENSE live with K1 open). Checked at once: `arm_check.py` "mid" (Q2 on, K1 open, 40 s): 12V_MID 12 V at Q2 pin 2, J3 0 V, LED102 off, K1 silent, ARM_SENSE dead; "weld" mode PASS; the next `tg_readback.py` armed normally. K1 is not welded. Cause not found (a sense glitch during the 50 ms check is the suspect). **Watch item:** if it happens again, scope GP13 (ARM_SENSE) during the weld check.
- **Stage 6 complete** except the short-pulse checks with a real CDI input (Stage 7).

## Wi-Fi on the PCB (2026-12-07)

First Wi-Fi use on the PCB (all bring-up so far ran over USB). Firmware 0.2.0 fell back to AP mode (`wifi_config.py` still holds the old STA network), printed `Wi-Fi AP 'CoilTester' up, IP 192.168.4.1`, LED steady (server running), but **the iPhone does not list the CoilTester network**.
**Design finding (Rev A, Claude's routing miss):** the board has **copper pour under the Pico 2 W antenna** (the end past pins 20/21, board x about 50 to 57.4 mm): GND_L fill covers about 70 % (F.Cu) and 83 % (B.Cu) of that area, and 12 track segments cross it (R2_DRIVE_1K/10K, PU_DAC_CS, EXP_INT, GP16_SPARE, HV_RANGE0/1). The footprint's own antenna keep-out zone sat off the board (stale coordinates) and no replacement rule area was drawn, so the pours filled in. The Pico sits in a socket about 8 mm above the board, which helps, but the range is likely reduced.
- **Rev B:** a rule area (no copper, no tracks, no vias, both layers) under the antenna end of U1, or the antenna end overhanging the board edge (Raspberry Pi Pico W datasheet layout guidance).
- Rev A checks (2026-12-07): STA mode connected but RSSI only **-80 dBm** (weak, confirms the antenna is damped). AP mode: **CoilTester is visible and the app connects to 192.168.4.1 with the iPhone about 30 cm from the board** (not visible from further away). Use AP mode at bench distance on Rev A.

## CH-PU self-test FAULT: flux leak under D401 (2026-12-08)

First pickup self-test from the app (fw 0.2.0, J7 open, 1 kΩ on J6): **FAULT**, v_bias 1.630 V, every step about 20 % of expected (±100 V 0.0048 vs 0.0234 V, ±20 V 0.0258 vs 0.1247 V, ±5 V 0.1024 vs 0.5527 V). Fits a load of about 25 kΩ from PU_IN to AGND (predicted 20.3 / 19.8 / 17.9 %).
- J7 IN+ powered: 0.18 V (healthy: about V_BIAS, 1.65 V). Same after a USB replug, so hardware.
- Load paths clean: R405 (PR2_B) 0 mV, R402 (PR1_B) 0 mV, PU_LOAD1/PU_LOAD2 0 V. PR1/PR2 are off and not leaking.
- Unpowered, across J7: **25 kΩ both polarities**. With **D401 (P4SMAJ120CA) removed: 169 kΩ** (the divider and R407 paths into the unpowered circuit).
- The removed D401 reads **open on 200 kΩ** (and OL in diode mode, which cannot show a 25 kΩ leak anyway). The part is good: the leak was **residue under D401 between the PU_IN and AGND pads** (flux), broken up when the part came off. It passed on 2026-12-03, so the residue built up or became conductive with the later soldering nearby.
- Fix: clean the D401 pads with isopropyl alcohol, check J7 about 169 kΩ unpowered, refit the same D401 with little flux, clean, recheck J7. Lesson: clean flux off the CH-PU input area (high-impedance node, 200 kΩ divider) after any soldering nearby.
- **Retest after cleaning and refitting D401 (2026-12-08):** J7 169 kΩ unpowered; app self-test **READY**, errors ±100 V 5.9 %, ±20 V 1.4 %, ±5 V 0.4 % (12-03: 6.5 / 1.4 / 0.55 %). Fixed.
- **App capture, no load (P4, 2026-12-08):** golden pickup on J7, auto-range settled on ±5 V: **+1.3 V / −0.3 V, positive first**. Matches the 12-03 script result (+1.370 / −0.285 V). API capture + app chart work end to end.
- **App capture under load (P6, 2026-12-08), hand flicks:** 1 kΩ up to +2.28 V; 10 kΩ from about +1.x to +2.6 V, once +3.15 V. Loads switch and captures work, but the flick speed varies by 2x or more between flicks (pickup volts scale with speed), so the load drop (expected about 67 % at 1 kΩ and 95 % at 10 kΩ for a ~500 Ω coil) is hidden. **P6 not judged:** needs a repeatable excitation (pendulum or the rig).
- **App flex test (P2, 2026-12-08):** golden pickup on J6, 40 s from the pickup screen: **PASS**.
- **App on the iPhone (2026-12-08):** release web build (`--no-web-resources-cdn`, Roboto bundled) served from the laptop on CoilTester loads on the phone in about 40-50 s (the Pico AP relays ~10 MB). The debug build and the first release build (Roboto fetched from fonts.gstatic.com) never loaded. Steps in app/README.md.
- **Reverse-supply recheck with the J21/J22 wires IN (2026-12-09):** USB unplugged, nothing on J3/J4/J6/J7, supply reversed at J1 (+ to GND_P, − to 12V_IN): 3 V / 50 mA limit **0 mA**, 12 V / 100 mA limit **0 mA**, nothing warm. Q1 blocks with the arm chain closed. The board file shows no path from the arm chain to the input side (only Q1 drain touches IN_FUSED), so the 2026-12-05 collapse to 1.32 V was a one-off, most likely a wiring slip at the time (cause not identified). **Open item closed.**

## 2026-12-20: garage (India), CDI arming and trigger

- TVS Pep DC-CDI (2-wire trigger, − to ground, + on J5.1): **sparks** with the guided test (mostly steady).
- Hero Splendor 6-pin DC-CDI (single-wire trigger, 2 pins to the carburettor left open): **no spark** at any level, also with fw 0.3.1
  (negative-first "flipped" and "maximum" levels). Its pickup on J7 gives +3.5 / −2.8 V by hand. Suspects: the 0.2 ms gap between the
  halves (a real rotor gives several ms at 600 RPM), or the open carburettor input. Next: manual runs with a 5–8 ms gap.
- **Arming unreliable with a CDI on J3** (also seen before the trip): often several tries, sometimes only after switching everything off;
  a K1 click on one failed try, then the next try arms. Likely causes: the CDI's input capacitors hold 12V_ARMED up after a disarm
  (R_BL 4.7 kΩ drains them slowly, so the "live before arming" check fails), and they slow the rail's rise after K1 + Q2 close (the
  old fixed 100 ms check fails, disarms; the next try finds them precharged). fw 0.3.2: arm waits up to 6 s for the rail to drain and up to
  2 s for it to rise, feeding the watchdog, with a plain "wait 10 s" message. To be confirmed on the bench.
- fw 0.3.2 did not fix it (still many tries). fw 0.3.3: found that an I2C error on MID_SENSE during arming left K1 and Q2 on while
  the app showed disarmed (fixed: any arm failure switches both off); MID_SENSE reads retry I2C glitches; the weld check waits up to
  300 ms for MID_SENSE, then holds 50 ms before judging ARM_SENSE; Engineer mode shows the raw error text. Next: the exact error.
- Splendor CDI: also no spark with manual runs at +8 / −3.3 V, 100 Ω, 1000 µs pulses, gap 5000 µs, both orders, 600 and 1500 RPM.
  Supply current while armed, no run: Splendor 0.105 A, Pep 0.123 A (baseline without a CDI still to measure).
- **The same Splendor CDI sparks from the service person's rig** (a pickup coil with a spinning magnet; one wire signal, the other the
  rig's common ground) on our J3 power, coil and plug. The rig's pickup on J7: about 0.9 V at low speed, about ±10 V faster, about ±16 V
  faster still. So this digital CDI needs a larger trigger than CH-TG's +8 / −3.3 V: Rev B item B4. Spark threshold speed and its
  J7 peaks still to record.
- **J7 log of the rig** (fw 0.3.4, ±20 V range, 31 kS/s, 30 s): per turn a + − + triple, each lobe about 3.5 ms, peaks about 4.6 ms
  apart, then a − lobe about 17 ms later (−3.6 to −4.8 V). Peaks rose from about 1.5 V (185 ms per turn) to about ±4 V (120–130 ms per
  turn, about 460–500 RPM). If the CDI sparks at that speed, the threshold is about 4 V and the difference from CH-TG is the lobe width
  and shape, not only the amplitude. fw 0.3.5: free trigger pattern (`pattern=p3500,g500,...`) to replay the rig shape.
- Confirmed by the user: the Splendor CDI **sparks from the rig at that speed** (about 460–500 RPM, about ±4 V lobes). So its threshold is
  at most about 4 V; next: replay the rig pattern with fw 0.3.5.
- **fw 0.3.5 pattern replay works:** RPM 460, source 470, +4 / −3.3 V, pattern `p3500 g500 n3500 g500 p3500 g13000 n3500`: steady spark
  on the Splendor CDI and on 3 more digital CDIs. The TVS Pep CDI does not fire on it (it fires on the gentle short pulse).
  So two trigger types are needed: fw 0.3.6 adds the pattern as the guided test's second step ("digital"), scaled with RPM.

## 2026-12-21: fake tester (no board), fw 0.3.7

- `tools/fake_tester` runs the real firmware on simulated hardware. Smoke test (under Pyodide in the container) found two firmware bugs,
  fixed in fw 0.3.7: (1) a **failed pickup self-test kept its wrong gains** (something on J7): later captures read up to 30× high; now
  V_BIAS and gains are kept only when all ranges pass. (2) Arming with **no 12 V or the ARM switch off** showed "relay fault, tell the
  engineer" (weld check: MID_SENSE dead); now the plain "12 V did not switch on, ARM switch ON?". An I2C error while arming now reads
  "could not read its safety lines" instead of "arm failed: 5".
- fw 0.3.8 (at home, no hardware): captures report the **lobe areas** (V·ms), which do not depend on the swipe speed (Faraday); the web
  app's signal step takes **5 swipes** and judges the median area against the known-good pickup. Host tests (Pyodide) and a jsdom
  click-through pass. **To check in the garage:** golden pickup, 5 slow and 5 fast swipes: the areas should agree within about 15 %
  while the peaks differ by 2× or more; then save it as known-good and test a suspect pickup.
- fw 0.3.9 (at home): garage app redesign: animated SVG illustrations (pickup + flywheel tooth + pulse trace, bend, J6/J7, DC-CDI
  wiring with spark), pickup hub with three connector buttons (J6 wire, J6 bend, J7 signal) in any order, the CH-PU self-test runs
  at power-up (`pickup_ready` in /info) and quietly in the app, the CDI safety checklist once a day, "Test again (same CDI)".
  Host tests (Pyodide) and a jsdom click-through pass; to see on a phone: fake tester or the board.
