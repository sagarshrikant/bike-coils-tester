# CH-PU pickup input driver: range switches, loads, self-test, threshold DAC and waveform capture.
# Hardware is injected (expanders, ADC, DAC, comparator pins) so the host tests can use fakes.
import gc
import time
from array import array

import pumath
import rmath
import wdog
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
_ticks_diff = getattr(time, "ticks_diff", None) or (lambda a, b: a - b)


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
        """Measures V_BIAS and each range gain. They are kept only if every range passes: a failed test (something
        on J7, a fault) would otherwise leave wrong gains behind and spoil later captures."""
        results = {}
        old_bias, old_gain = self.v_bias, dict(self.gain)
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
            ok = len(results) == len(AUTO_ORDER) and all(v["pass"] for v in results.values())
            v_bias = self.v_bias
            if not ok:
                self.v_bias, self.gain = old_bias, old_gain
            self.safe()
            self.set_thresholds(0.0)          # thresholds back at V_BIAS (harmless, comparators idle)
        return {"ok": ok, "v_bias": round(v_bias, 4), "results": results}

    # --- waveform capture ---
    def capture(self, n=2000, trigger_v=0.015, timeout_ms=5000, pre=50):
        """Wait until the node leaves its rest level by trigger_v, then record n samples.

        Returns (times_us, raw, base_v): times relative to the first kept sample, the raw 16-bit ADC
        readings (pre-trigger samples included) and the rest level (node volts) measured first.
        Compact arrays are used so the Pico heap does not fragment."""
        gc.collect()
        base = self.read_node(32)
        ring_t = array("I", range(pre))
        ring_r = array("H", range(pre))
        k = 0
        t_start = _ticks_us()
        while True:
            raw = self._adc.read_u16()
            t = _ticks_us()
            if abs(pumath.adc_to_volts(raw) - base) > trigger_v:
                break
            ring_t[k % pre] = t
            ring_r[k % pre] = raw
            k += 1
            if not k & 1023:
                wdog.feed()                           # the wait can be longer than the watchdog timeout
            if _ticks_diff(t, t_start) > timeout_ms * 1000:
                return [], [], base
        kept = min(k, pre)
        total = kept + n
        times = array("I", range(total))
        rawv = array("H", range(total))
        for i in range(kept):                     # pre-trigger samples in time order
            j = (k - kept + i) % pre
            times[i] = ring_t[j]
            rawv[i] = ring_r[j]
        times[kept] = t
        rawv[kept] = raw
        for i in range(kept + 1, total):
            rawv[i] = self._adc.read_u16()
            times[i] = _ticks_us()
        t0 = times[0]
        for i in range(total):
            times[i] = _ticks_diff(times[i], t0)
        return times, rawv, base

    def log_lobes(self, seconds=30, thr_v=0.3, max_lobes=2000):
        """Record every lobe on J7 for a number of seconds (current range): start, length and peak of each
        excursion beyond thr_v (input volts). For finding a CDI trigger threshold with a spinning pickup rig."""
        gc.collect()
        base = self.read_node(32)
        scale = pumath.ratio(PU_RANGES[self.range][3]) * self.gain[self.range]
        counts_per_v = scale * pumath.ADC_FULL / pumath.ADC_VREF          # ADC counts per input volt
        base_raw = int(base * pumath.ADC_FULL / pumath.ADC_VREF)
        tr = pumath.LobeTracker(thr_v * counts_per_v, 0.5 * thr_v * counts_per_v, max_lobes)
        lo = int(CLIP_NODE_V / pumath.ADC_VREF * pumath.ADC_FULL)
        hi = pumath.ADC_FULL - lo
        rmin = rmax = base_raw
        read = self._adc.read_u16
        feed = tr.feed
        t0 = _ticks_us()
        end_us = seconds * 1000000
        n = 0
        t = 0
        while t < end_us:
            raw = read()
            t = _ticks_diff(_ticks_us(), t0)
            feed(t, raw - base_raw)
            if raw < rmin:
                rmin = raw
            elif raw > rmax:
                rmax = raw
            n += 1
            if not n & 1023:
                wdog.feed()
        if tr._sign:
            tr._close(t)
        dropped = tr.dropped
        rows = ["t_ms,dur_us,peak_v,t_peak_ms"]
        for i in range(len(tr)):
            a, b, c, d = tr.row(i)
            rows.append("%.2f,%d,%.3f,%.2f" % (a / 1000, b, c / counts_per_v, d / 1000))
        del tr
        gc.collect()
        return {"status": "ok", "range": self.range, "full_scale_v": round(pumath.full_scale(PU_RANGES[self.range][3]), 2),
                "seconds": seconds, "thr_v": thr_v, "rate_hz": round(n * 1e6 / t) if t else None,
                "clipped": rmin < lo or rmax > hi, "dropped": dropped, "count": len(rows) - 1, "csv": "\n".join(rows)}

    def capture_pulse(self, keep_samples=False, **kw):
        """One capture on the current range, as terminal volts relative to the rest level, analysed.

        The pickup coil is a near-short, so the rest level is not V_BIAS: it is measured first."""
        times, rawv, base = self.capture(**kw)
        if not len(times):
            return {"status": "no_signal", "range": self.range}
        r_b = PU_RANGES[self.range][3]
        scale = pumath.ratio(r_b) * self.gain[self.range]
        v_in = array("f", range(len(rawv)))
        lo = int(CLIP_NODE_V / pumath.ADC_VREF * pumath.ADC_FULL)
        hi = pumath.ADC_FULL - lo
        clipped = False
        for i in range(len(rawv)):
            r = rawv[i]
            v_in[i] = (pumath.adc_to_volts(r) - base) / scale
            if r < lo or r > hi:
                clipped = True
        res = pumath.analyze(times, v_in)
        if res.get("status") == "ok":
            res.update(pumath.lobe_areas(times, v_in))
        fs = pumath.full_scale(r_b)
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
