# CH-TG trigger generator: sets the amplitudes (two DACs), the source impedance and the output enable, and
# fires timed pulses (one event per revolution at a given RPM). Hardware is injected (i2c, expanders, pins, arm).
# The output only works while the arm stage reports 12V_ARMED live (ARM_SENSE), and it is dropped at once if it
# stops. Pulse A = positive pulse at OUT (V_AMP+), pulse B = negative pulse (V_AMP-), both off = 0 V (GND).
import asyncio
import time

import tgmath
from hw_pins import TG_DAC_N_ADDR, TG_DAC_P_ADDR, TG_EN, TG_IMP

_sleep_ms = getattr(asyncio, "sleep_ms", None) or (lambda ms: asyncio.sleep(ms / 1000))
_ticks_us = getattr(time, "ticks_us", None) or (lambda: int(time.monotonic() * 1e6))
_ticks_diff = getattr(time, "ticks_diff", None) or (lambda a, b: a - b)

COARSE_MARGIN_US = 2000    # wake up this long before an event and busy-wait the rest (asyncio sleeps are 1 ms steps)


class TriggerError(Exception):
    pass


class TriggerGenerator:
    def __init__(self, i2c, expanders, pulse_a_pin, pulse_b_pin, arm):
        self._i2c = i2c
        self._ex = expanders
        self._pa = pulse_a_pin
        self._pb = pulse_b_pin
        self._arm = arm
        self._stop = False
        self.running = False
        self.enabled = False
        self.source = None
        self.v_pos = 0.0
        self.v_neg = 0.0
        self.safe()

    # --- lines ---
    def _w(self, spec, value):
        self._ex[spec[0]].write(spec[1], spec[2], value)

    def _dac(self, addr, code):
        self._i2c.writeto(addr, bytes([(code >> 8) & 0x0F, code & 0xFF]))   # MCP4725 fast mode, normal power

    def safe(self):
        """Everything off: no pulse, output disabled, no source impedance, both DACs at 0 V."""
        self._pa.value(0)
        self._pb.value(0)
        self._w(TG_EN, 0)
        for spec in TG_IMP.values():
            self._w(spec, 0)
        try:
            self._dac(TG_DAC_P_ADDR, 0)
            self._dac(TG_DAC_N_ADDR, 0)
        except OSError:              # no 12 V: the DACs (3V3_P side) are unpowered, so already at 0 V
            pass
        self.enabled = False
        self.source = None
        self.v_pos = 0.0
        self.v_neg = 0.0

    def set_amplitude(self, v_pos, v_neg):
        code_p, code_n = tgmath.amplitude_codes(v_pos, v_neg)
        self._dac(TG_DAC_P_ADDR, code_p)
        self._dac(TG_DAC_N_ADDR, code_n)
        self.v_pos = v_pos
        self.v_neg = v_neg

    def set_source(self, name):
        """name '100', '470' or '2k2'; None = no source impedance (OUT open). Break before make."""
        if name is not None and name not in TG_IMP:
            raise ValueError("source must be one of %s or None" % sorted(TG_IMP))
        for other, spec in TG_IMP.items():
            if other != name:
                self._w(spec, 0)
        if name is not None:
            self._w(TG_IMP[name], 1)
        self.source = name

    def enable(self):
        if not self._arm.is_armed():
            raise TriggerError("not armed: 12V_ARMED is not live")
        if self.source is None:
            raise TriggerError("select a source impedance first")
        self._w(TG_EN, 1)
        self.enabled = True

    def disable(self):
        self._pa.value(0)
        self._pb.value(0)
        self._w(TG_EN, 0)
        self.enabled = False

    # --- pulses ---
    def _wait_until(self, target):
        while _ticks_diff(target, _ticks_us()) > 0:
            pass

    def _fire(self, t0, pos_us, gap_us, neg_us, order="pos"):
        """One event starting at t0 (ticks_us): first pulse, gap, second pulse. order "pos" = positive first
        (pickup wired one way), "neg" = negative first (the other way)."""
        first, second = (self._pa, pos_us), (self._pb, neg_us)
        if order == "neg":
            first, second = second, first
        t = t0
        if first[1]:
            self._wait_until(t)
            first[0].value(1)
            t += first[1]
            self._wait_until(t)
            first[0].value(0)
            if second[1]:
                t += gap_us
        if second[1]:
            self._wait_until(t)
            second[0].value(1)
            t += second[1]
            self._wait_until(t)
            second[0].value(0)

    def _fire_pattern(self, t0, segs):
        """One event from a parsed pattern: each step sets the lines (both off between steps, never both on)."""
        t = t0
        for kind, us in segs:
            self._wait_until(t)
            self._pa.value(0)
            self._pb.value(0)
            if kind == "p":
                self._pa.value(1)
            elif kind == "n":
                self._pb.value(1)
            t += us
        self._wait_until(t)
        self._pa.value(0)
        self._pb.value(0)

    def pulse_once(self, pos_us=0, gap_us=0, neg_us=0, order="pos"):
        tgmath.check_profile(1, pos_us, gap_us, neg_us)
        tgmath.check_order(order)
        if not self.enabled or not self._arm.is_armed():
            raise TriggerError("output not enabled or not armed")
        self._fire(_ticks_us(), pos_us, gap_us, neg_us, order)

    def stop(self):
        self._stop = True

    async def run(self, rpm, pos_us, gap_us=0, neg_us=0, seconds=None, count=None, pulses_per_rev=1, order="pos",
                  pattern=None):
        """Fire one event per period until seconds or count is reached, stop() is called, or the rail drops.
        Returns a summary dict. The output is left enabled; the caller disables or disarms."""
        if pattern:                                # a free shape (parsed) replaces pos/gap/neg
            period = tgmath.check_pattern(rpm, pattern, pulses_per_rev)
        else:
            period = tgmath.check_profile(rpm, pos_us, gap_us, neg_us, pulses_per_rev)
            tgmath.check_order(order)
        if self.running:
            raise TriggerError("already running")
        if not self.enabled or not self._arm.is_armed():
            raise TriggerError("output not enabled or not armed")
        self.running = True
        self._stop = False
        events = 0
        late_max = 0
        status = "done"
        start = _ticks_us()
        target = start + 1000                      # first event right away
        try:
            while True:
                if self._stop:
                    status = "stopped"
                    break
                if count is not None and events >= count:
                    break
                if seconds is not None and _ticks_diff(target, start) >= seconds * 1000000:
                    break
                if not self._arm.is_armed():
                    status = "disarmed"
                    break
                rem = _ticks_diff(target, _ticks_us())
                if rem > COARSE_MARGIN_US + 1000:
                    await _sleep_ms((rem - COARSE_MARGIN_US) // 1000)
                self._wait_until(target)
                late = _ticks_diff(_ticks_us(), target)
                if late > late_max:
                    late_max = late
                if pattern:
                    self._fire_pattern(target, pattern)
                else:
                    self._fire(target, pos_us, gap_us, neg_us, order)
                events += 1
                target += period
                now = _ticks_us()
                if _ticks_diff(now, target) > period:       # fell behind by more than a period: skip, do not burst
                    target = now + period
                    status = "late"
                await _sleep_ms(0)
        finally:
            self._pa.value(0)
            self._pb.value(0)
            self.running = False
        return {"status": status, "events": events, "period_us": period, "late_max_us": late_max,
                "shape": "pattern" if pattern else tgmath.shape(pos_us, neg_us), "order": order, "rpm": rpm}

    def status(self):
        return {"enabled": self.enabled, "running": self.running, "source": self.source,
                "v_pos": self.v_pos, "v_neg": self.v_neg, "armed": self._arm.is_armed()}
