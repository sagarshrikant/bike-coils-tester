# CH-PU pickup input driver: range switches, loads, self-test, threshold DAC and waveform capture.
# Hardware is injected (expanders, ADC, DAC, comparator pins) so the host tests can use fakes.
import time

import pumath
import rmath
from hw_pins import PU_LOADS, PU_RANGES, PU_TEST, PU_VBIAS

SETTLE_MS = 20             # after a range or test-drive change
SELF_TEST_TOL = 0.10       # +-10 % of the calculated step (ch-pu-pickup.md)
COMP_MIN_STEP = 0.05       # below this step (the 100 V range, 23 mV) buffer offsets and comparator
                           # hysteresis are as large as the thresholds: the comparator states are
                           # reported but not judged
AUTO_ORDER = ["100", "20", "5"]       # least sensitive first
LOW_FRACTION = 0.15        # peak below this part of full scale: step to a more sensitive range
CLIP_NODE_V = 0.15         # node within this of a rail: the buffer or ADC is clipping

_sleep_ms = getattr(time, "sleep_ms", None) or (lambda ms: time.sleep(ms / 1000))
_ticks_us = getattr(time, "ticks_us", None) or (lambda: int(time.monotonic() * 1e6))


class PickupInput:
    def __init__(self, expanders, adc, dac, pos_pin, neg_pin, v_bias=PU_VBIAS):
        self._ex = expanders
        self._adc = adc
        self._dac = dac
        self._pos = pos_pin
        self._neg = neg_pin
        self.v_bias = v_bias
        self.range = "100"                                   # hardware default after reset
        self.gain = {name: 1.0 for name in PU_RANGES}        # per-range correction from the self-test

    # --- lines ---
    def _w(self, spec, value):
        self._ex[spec[0]].write(spec[1], spec[2], value)

    def _release(self, spec):
        self._ex[spec[0]].release(spec[1], spec[2])

    def set_range(self, name):
        """Break before make: every range off, then the chosen one on."""
        if name not in PU_RANGES:
            raise ValueError("range must be one of %s" % sorted(PU_RANGES))
        for other, spec in PU_RANGES.items():
            if other != name:
                self._w(spec, 0)
        self._w(PU_RANGES[name], 1)
        self.range = name
        _sleep_ms(SETTLE_MS)

    def set_load(self, name, on):
        if name not in PU_LOADS:
            raise ValueError("load must be one of %s" % sorted(PU_LOADS))
        self._w(PU_LOADS[name], 1 if on else 0)

    def drive_test(self, level):
        """level 1 or 0 drives PU_TEST through R_INJ; None = high-Z (idle)."""
        if level is None:
            self._release(PU_TEST)
        else:
            self._w(PU_TEST, 1 if level else 0)
        _sleep_ms(SETTLE_MS)

    def safe(self):
        """Back to the hardware defaults: highest range on, loads off, test drive high-Z."""
        for spec in list(PU_RANGES.values()) + list(PU_LOADS.values()) + [PU_TEST]:
            self._release(spec)
        self.range = "100"

    # --- measurement ---
    def read_node(self, n=64):
        vals = [self._adc.read_u16() for _ in range(n)]
        return pumath.adc_to_volts(rmath.trimmed_mean(vals))

    def calibrate_bias(self):
        """With J7 open and PU_TEST idle the node sits at V_BIAS: store the measured value."""
        self.drive_test(None)
        self.v_bias = self.read_node()
        return self.v_bias

    def comparators(self):
        return (self._pos.value(), self._neg.value())

    def set_thresholds(self, offset):
        """Comparator thresholds at V_BIAS +- offset (node volts). VTHP on DAC A, VTHN on DAC B."""
        vthp, vthn = pumath.thresholds(self.v_bias, offset)
        self._dac.write_volts(0, vthp)
        self._dac.write_volts(1, vthn)
        return vthp, vthn

    def input_volts(self, v_node):
        r_b = PU_RANGES[self.range][3]
        return pumath.node_to_input(v_node, self.v_bias, r_b, self.gain[self.range])

    # --- self-test (clips open) ---
    def self_test(self, tol=SELF_TEST_TOL):
        results = {}
        try:
            self.calibrate_bias()
            for name in AUTO_ORDER:
                r_b = PU_RANGES[name][3]
                expected = pumath.expected_step(r_b)
                self.set_range(name)
                self.set_thresholds(0.3 * expected)
                self.drive_test(None)
                idle = self.comparators()
                self.drive_test(0)
                v_lo = self.read_node()
                cmp_lo = self.comparators()
                self.drive_test(1)
                v_hi = self.read_node()
                cmp_hi = self.comparators()
                self.drive_test(None)
                step = v_hi - v_lo
                err = (step - expected) / expected
                self.gain[name] = step / expected if expected else 1.0
                # polarity-agnostic: each comparator must change state when its threshold is crossed
                pos_toggles = cmp_hi[0] != idle[0]
                neg_toggles = cmp_lo[1] != idle[1]
                judge_cmp = expected >= COMP_MIN_STEP
                results[name] = {
                    "step_v": round(step, 4),
                    "expected_v": round(expected, 4),
                    "error_pct": round(err * 100, 2),
                    "pos_comparator_toggles": pos_toggles,
                    "neg_comparator_toggles": neg_toggles,
                    "comparators_judged": judge_cmp,
                    "comparator_states": {"idle": idle, "low": cmp_lo, "high": cmp_hi},
                    "pass": abs(err) <= tol and (not judge_cmp or (pos_toggles and neg_toggles)),
                }
        finally:
            self.safe()
            self.set_thresholds(0.0)          # thresholds back at V_BIAS (harmless, comparators idle)
        return {"ok": all(v["pass"] for v in results.values()), "v_bias": round(self.v_bias, 4),
                "results": results}

    # --- waveform capture ---
    def capture(self, n=2000, trigger_v=0.05, timeout_ms=5000, pre=50):
        """Wait until the node leaves its baseline by trigger_v, then record n samples.

        Returns (times_us, node_volts) with t = 0 at the first recorded sample (pre-trigger kept)."""
        base = self.read_node(32)
        ring = []
        t_start = _ticks_us()
        while True:
            v = pumath.adc_to_volts(self._adc.read_u16())
            if abs(v - base) > trigger_v:
                break
            ring.append((_ticks_us(), v))
            if len(ring) > pre:
                ring.pop(0)
            if (_ticks_us() - t_start) > timeout_ms * 1000:
                return [], []
        samples = ring + [(_ticks_us(), v)]
        for _ in range(n - 1):
            samples.append((_ticks_us(), pumath.adc_to_volts(self._adc.read_u16())))
        t0 = samples[0][0]
        return [s[0] - t0 for s in samples], [s[1] for s in samples]

    def capture_pulse(self, keep_samples=False, **kw):
        """One capture on the current range, converted to input volts and analysed."""
        times, v_node = self.capture(**kw)
        if not times:
            return {"status": "no_signal", "range": self.range}
        v_in = [self.input_volts(v) for v in v_node]
        res = pumath.analyze(times, v_in)
        r_b = PU_RANGES[self.range][3]
        fs = pumath.full_scale(r_b)
        clipped = any(v < CLIP_NODE_V or v > pumath.ADC_VREF - CLIP_NODE_V for v in v_node)
        if keep_samples:
            res["times_us"] = times
            res["v_in"] = v_in
        res["range"] = self.range
        res["full_scale_v"] = round(fs, 2)
        res["clipped"] = clipped
        res["rate_hz"] = round((len(times) - 1) * 1e6 / times[-1]) if times[-1] else None
        peak = max(abs(res.get("pos_peak", 0)), abs(res.get("neg_peak", 0)))
        res["advice"] = None
        if clipped and self.range != AUTO_ORDER[0]:
            res["advice"] = "clipped: use a higher range and flick again"
        elif clipped:
            res["advice"] = "clipped on the highest range: signal too large"
        elif peak < LOW_FRACTION * fs and self.range != AUTO_ORDER[-1]:
            res["advice"] = "small: use a more sensitive range and flick again"
        return res

    def capture_auto(self, max_attempts=3, **kw):
        """Start on the highest range; step to a more sensitive one while the peak is small.
        Each step needs a new flick (one pulse cannot be captured twice)."""
        self.set_range(AUTO_ORDER[0])
        res = {"status": "no_signal"}
        for _ in range(max_attempts):
            res = self.capture_pulse(**kw)
            if res.get("status") != "ok" or res.get("advice") is None or "small" not in res["advice"]:
                break
            nxt = AUTO_ORDER[AUTO_ORDER.index(self.range) + 1]
            self.set_range(nxt)
        return res
