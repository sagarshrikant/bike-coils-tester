# CH-R2 2-wire resistance meter driver (PCB: voltages read by the ADS1115). Hardware is injected so
# tests can use fakes.
import asyncio
import json
import time

import rmath
from hw_pins import R2_ADS_NODE, R2_CAL, R2_RANGES

FS_TOP = 4.096             # ADS1115 full scale for the top sense and for the node (volts)
FS_LOW = 0.512             # finer range for a low node voltage (low ohms)
LOW_NODE_V = 0.45          # node below this: re-read on the finer range
SETTLE_MS = 60             # coil L/R settling (pickup coils: up to ~1 H / 1 kohm = 1 ms; margin)
DISCHARGE_MS = 20
SAMPLES = 8                # conversions per reading (860 SPS, about 10 ms)
CAL_FILE = "cal.json"
RELAY_MS = 10              # photo-relay turn-on time (a few ms) plus margin
SELF_TEST_TOL = 0.03       # self-test pass window: +-3 % (ch-r2-pcb.md)

# MicroPython has asyncio.sleep_ms; CPython (host tests) does not.
_sleep_ms = getattr(asyncio, "sleep_ms", None) or (lambda ms: asyncio.sleep(ms / 1000))


class ResistanceMeter:
    def __init__(self, ads, pin_cls, cal_path=CAL_FILE, expanders=None, input_off="auto"):
        """ads: object with read_volts(channel, full_scale) (ADS1115 driver or a fake).
        expanders: {"EXP1": MCP23017, "EXP2": MCP23017}, needed only for self_test().
        input_off: callable(gpio) that turns a high-Z pin's input buffer off (RP2350 erratum E9: a released drive pin
        floats to about 2.2 V and pushes current through its R_REF into the node). "auto" uses rp2pad on the Pico."""
        if input_off == "auto":
            try:
                from rp2pad import input_off
            except ImportError:                       # host tests: no machine module
                input_off = None
        self._input_off = input_off
        self._Pin = pin_cls
        self._ads = ads
        self._expanders = expanders or {}
        self._ranges = {}
        for name, (drive, top_ch, ref) in R2_RANGES.items():
            pin = pin_cls(drive, pin_cls.IN)          # high-Z = range off
            self._ranges[name] = (pin, top_ch, ref)
            self._release(pin, drive)
        self._cal_path = cal_path
        self._lock = asyncio.Lock()
        self.lead_ohms = self._load_cal().get("lead_ohms", 0.0)

    # --- calibration persistence ---
    def _load_cal(self):
        try:
            with open(self._cal_path) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _save_cal(self):
        with open(self._cal_path, "w") as f:
            json.dump({"lead_ohms": self.lead_ohms}, f)

    # --- measurement ---
    def _release(self, pin, gpio):
        pin.init(self._Pin.IN)
        if self._input_off:
            self._input_off(gpio)

    def _read_volts(self, channel, full_scale):
        vals = [self._ads.read_volts(channel, full_scale) for _ in range(SAMPLES)]
        return rmath.trimmed_mean(vals)

    def _read_node(self):
        v = self._read_volts(R2_ADS_NODE, FS_TOP)
        if v < LOW_NODE_V:                       # low ohms: the finer range has 8x the resolution
            v = self._read_volts(R2_ADS_NODE, FS_LOW)
        return max(0.0, v)

    async def _measure_range(self, name):
        pin, top_ch, ref = self._ranges[name]
        gpio = R2_RANGES[name][0]
        pin.init(self._Pin.OUT, value=1)
        try:
            await _sleep_ms(SETTLE_MS)
            # order from ch-r2-pcb.md: top, node, top again; the two top readings are averaged
            v_top1 = self._read_volts(top_ch, FS_TOP)
            v_node = self._read_node()
            v_top2 = self._read_volts(top_ch, FS_TOP)
            v_top = (v_top1 + v_top2) / 2
        finally:
            # Let the coil current decay through R_REF before going high-Z (limits inductive kick).
            pin.init(self._Pin.OUT, value=0)
            await _sleep_ms(DISCHARGE_MS)
            self._release(pin, gpio)
        status, ohms = rmath.compute(ref, v_top, v_node)
        status = rmath.classify_range(name, status, ohms)
        return {"range": name, "status": status, "raw_ohms": ohms, "v_top": v_top, "v_node": v_node}

    async def measure(self, range_name="auto"):
        if range_name not in ("auto",) + tuple(self._ranges):
            raise ValueError("range must be auto, " + ", ".join(self._ranges))
        async with self._lock:
            if range_name == "auto":
                r = await self._measure_range("1k")
                if rmath.needs_higher_range(r["status"], r["raw_ohms"]):
                    r = await self._measure_range("10k")
            else:
                r = await self._measure_range(range_name)
        ohms = rmath.apply_lead_offset(r["status"], r["raw_ohms"], self.lead_ohms)
        return {
            "ok": True,
            "status": r["status"],
            "ohms": _round(ohms, 2),
            "raw_ohms": _round(r["raw_ohms"], 2),
            "range": r["range"],
            "v_top": round(r["v_top"], 4),
            "v_node": round(r["v_node"], 4),
            "lead_ohms": round(self.lead_ohms, 3),
            "samples": SAMPLES,
            "t_ms": time.ticks_ms() if hasattr(time, "ticks_ms") else int(time.time() * 1000),
        }

    async def self_test(self, tol=SELF_TEST_TOL):
        """Clips open: switch each reference across the terminals and check the reading.
        A result far below nominal usually means something is connected: remove the clips."""
        if not self._expanders:
            raise RuntimeError("self test needs the expanders")
        results = {}
        async with self._lock:
            for name, (exp, port, bit, ref_ohms, rng) in R2_CAL.items():
                ex = self._expanders[exp]
                ex.write(port, bit, 1)
                try:
                    await _sleep_ms(RELAY_MS)
                    r = await self._measure_range(rng)
                finally:
                    ex.write(port, bit, 0)       # relay open again, driven low (same as the pull-down)
                raw = r["raw_ohms"]
                err = None if raw is None else (raw - ref_ohms) / ref_ohms
                results[name] = {
                    "range": rng,
                    "expected_ohms": ref_ohms,
                    "ohms": _round(raw, 2),
                    "error_pct": None if err is None else round(err * 100, 2),
                    "status": r["status"],
                    "pass": r["status"] == "ok" and err is not None and abs(err) <= tol,
                }
        return {"ok": all(v["pass"] for v in results.values()), "results": results}

    async def calibrate_zero(self):
        """Clips shorted together: store the lead resistance measured on the 1k range."""
        old = self.lead_ohms
        self.lead_ohms = 0.0
        r = await self.measure("1k")
        if r["status"] not in ("ok", "short") or (r["raw_ohms"] or 0) > 5.0:
            self.lead_ohms = old
            raise ValueError("leads not shorted (read %s, %s ohm)" % (r["status"], r["raw_ohms"]))
        self.lead_ohms = r["raw_ohms"] or 0.0
        self._save_cal()
        return self.lead_ohms


def _round(v, n):
    return None if v is None else round(v, n)
