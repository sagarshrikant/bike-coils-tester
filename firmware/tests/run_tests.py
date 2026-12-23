#!/usr/bin/env python3
"""Host-side tests for the Pico firmware logic (CPython 3.8+, no dependencies).

Usage: python3 firmware/tests/run_tests.py
The circuit (GPIO drive, reference resistors, DUT, 16-bit ADS1115) is simulated, so the measurement
code is exercised end to end without hardware.
"""
import asyncio
import json
import os
import sys
import tempfile
import traceback

sys.dont_write_bytecode = True  # keep firmware/src clean: it is copied to the Pico as-is

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

import rmath  # noqa: E402
import ads1115  # noqa: E402
import mcp23017  # noqa: E402
import mcp4822  # noqa: E402
import pickup  # noqa: E402
import pumath  # noqa: E402
import resistance  # noqa: E402
import app  # noqa: E402
from hw_pins import PU_LOADS, PU_RANGES, PU_TEST, R2_ADS_NODE, R2_CAL, R2_RANGES  # noqa: E402

resistance.SETTLE_MS = 0
resistance.DISCHARGE_MS = 0


# ---------------------------------------------------------------- simulated hardware
class Circuit:
    VDD = 3.30
    R_GPIO = 35.0        # GPIO output resistance
    ADC_OFFSET_LSB = 2   # small ADS1115 offset (16-bit LSBs)

    def __init__(self, r_dut):
        self.r_dut = r_dut   # None = open
        self.pins = {}
        self.cal_on = {}     # closed self-test relays: name -> ohms

    def r_eff(self):
        """DUT in parallel with any closed self-test reference. None = open."""
        g = 0.0 if self.r_dut is None else 1.0 / max(self.r_dut, 1e-6)
        for ohms in self.cal_on.values():
            g += 1.0 / ohms
        return None if g == 0 else 1.0 / g

    def active(self):
        on = [(p, rng) for rng, (p, top, ref) in R2_RANGES.items()
              if self.pins.get(p) == ("out", 1)]
        assert len(on) <= 1, "two ranges driven at once"
        return on[0] if on else (None, None)

    def volts(self, channel):
        pin, rng = self.active()
        if pin is None:
            return 0.0
        _, top_ch, ref = R2_RANGES[rng]
        r_series = self.R_GPIO + ref
        r = self.r_eff()
        if r is None:
            i = 0.0
        else:
            i = self.VDD / (r_series + r)
        v_pin = self.VDD - i * self.R_GPIO
        v_node = self.VDD if r is None else i * r
        if channel == top_ch:
            return v_pin
        return v_node        # node channel, or the inactive range's top sense (reads node through R_REF)

    def ads(self):
        circuit = self

        class FakeADS:
            def read_volts(self, channel, full_scale=4.096):
                lsb = full_scale / 32768
                code = int(circuit.volts(channel) / lsb + 0.5) + circuit.ADC_OFFSET_LSB
                code = max(-32768, min(32767, code))      # the ADS1115 clips at full scale
                return code * lsb

        return FakeADS()

    def expanders(self):
        circuit = self

        class FakeExpander:
            def write(self, port, bit, value):
                for name, (exp, p, b, ohms, rng) in R2_CAL.items():
                    if (p, b) == (port, bit):
                        if value:
                            circuit.cal_on[name] = ohms
                        else:
                            circuit.cal_on.pop(name, None)

        return {"EXP1": FakeExpander(), "EXP2": FakeExpander()}

    def pin_cls(self):
        circuit = self

        class FakePin:
            IN, OUT = 0, 1

            def __init__(self, gpio, mode=0):
                self.gpio = gpio
                self.init(mode)

            def init(self, mode, value=0):
                circuit.pins[self.gpio] = ("out", value) if mode == 1 else ("in", None)

        return FakePin


def make_meter(r_dut, cal_dir):
    c = Circuit(r_dut)
    return c, resistance.ResistanceMeter(c.ads(), c.pin_cls(), os.path.join(cal_dir, "cal.json"),
                                                 expanders=c.expanders())


def run(coro):
    return asyncio.run(coro)


class FakeI2C:
    """Just enough of an ADS1115 on an I2C bus: records the config write, returns a fixed conversion."""
    def __init__(self, raw, ready=True):
        self.raw = raw
        self.ready = ready
        self.writes = []

    def writeto_mem(self, addr, reg, data):
        self.writes.append((addr, reg, bytes(data)))

    def readfrom_mem(self, addr, reg, n):
        if reg == ads1115.REG_CONFIG:
            return bytes([0x80 if self.ready else 0x00, 0x83])
        v = self.raw & 0xFFFF
        return bytes([v >> 8, v & 0xFF])


# ---------------------------------------------------------------- tests
def test_ads1115_config_word():
    # AIN0, +-4.096 V, 860 SPS, single-shot, comparator off: 0xC3E3
    assert ads1115.config_word(0, 4.096, 860) == 0xC3E3
    # AIN2, +-0.512 V, 128 SPS: 0x8000 | 0b110<<12 | 4<<9 | 0x100 | 4<<5 | 3
    assert ads1115.config_word(2, 0.512, 128) == 0x8000 | (0b110 << 12) | (4 << 9) | 0x100 | (4 << 5) | 3
    for bad in [(4, 4.096, 860), (0, 3.3, 860), (0, 4.096, 100)]:
        try:
            ads1115.config_word(*bad)
        except ValueError:
            pass
        else:
            raise AssertionError("expected ValueError for %s" % (bad,))


def test_ads1115_read_and_sign():
    i2c = FakeI2C(16384)                                  # half of full scale
    adc = ads1115.ADS1115(i2c, 0x48)
    assert abs(adc.read_volts(1, 4.096) - 2.048) < 1e-9
    addr, reg, data = i2c.writes[0]
    assert addr == 0x48 and reg == ads1115.REG_CONFIG
    assert data == bytes([0xD3, 0xE3])                    # AIN1, otherwise as above
    assert adc.read_raw(0) == 16384
    assert ads1115.ADS1115(FakeI2C(-100), 0x48).read_raw(0) == -100


class FakeExpanderI2C:
    """Register file of an MCP23017: IODIR resets to 0xFF, latch to 0, inputs read the pull defaults."""
    def __init__(self, pulled=0x04):
        self.regs = {0x00: 0xFF, 0x01: 0xFF, 0x12: pulled, 0x13: 0x00, 0x14: 0x00, 0x15: 0x00}
        self.pulled = pulled

    def readfrom_mem(self, addr, reg, n):
        if reg == 0x12:                                   # GPIOA: outputs show the latch, inputs the pull
            out = ~self.regs[0x00] & 0xFF
            return bytes([(self.regs[0x14] & out) | (self.pulled & ~out & 0xFF)])
        return bytes([self.regs[reg]])

    def writeto_mem(self, addr, reg, data):
        self.regs[reg] = data[0]


def test_mcp23017_write_release_read():
    i2c = FakeExpanderI2C()
    ex = mcp23017.MCP23017(i2c, 0x21)
    ex.write("A", 6, 1)
    assert i2c.regs[0x14] == 0x40 and i2c.regs[0x00] == 0xFF & ~0x40   # latch high, bit 6 is an output
    assert ex.read("A", 6) == 1
    ex.write("A", 6, 0)
    assert i2c.regs[0x14] == 0x00 and ex.read("A", 6) == 0
    ex.release("A", 6)
    assert i2c.regs[0x00] == 0xFF                                       # back to input
    assert ex.read("A", 2) == 1                                         # the pulled default (PU_RANGE100)
    ex.write("B", 7, 1)
    assert i2c.regs[0x15] == 0x80 and i2c.regs[0x01] == 0x7F


def test_ads1115_timeout():
    adc = ads1115.ADS1115(FakeI2C(0, ready=False), 0x48)
    try:
        adc.read_raw(0)
    except OSError:
        pass
    else:
        raise AssertionError("expected OSError")

def test_compute_basic():
    st, r = rmath.compute(1000, 3.3, 1.65)
    assert st == "ok" and abs(r - 1000) < 1e-9
    assert rmath.compute(1000, 3.3, 0.001)[0] == "short"
    assert rmath.compute(1000, 3.3, 3.2995) == ("open", None)
    assert rmath.compute(1000, 1.0, 0.5) == ("fault", None)


def test_range_logic():
    assert rmath.classify_range("1k", "ok", 25000) == "over_range"
    assert rmath.classify_range("10k", "ok", 25000) == "ok"
    assert rmath.needs_higher_range("ok", 4700)
    assert not rmath.needs_higher_range("ok", 150)
    assert rmath.needs_higher_range("open", None)
    assert rmath.apply_lead_offset("ok", 150.4, 0.4) == 150.0
    assert rmath.apply_lead_offset("open", None, 0.4) is None


def test_trimmed_mean_rejects_spikes():
    vals = [1000] * 56 + [4000] * 4 + [0] * 4
    assert rmath.trimmed_mean(vals) == 1000


def test_meter_accuracy_across_values():
    with tempfile.TemporaryDirectory() as d:
        for r_true, expect_range, tol in [(47, "1k", 0.03), (150, "1k", 0.02), (1000, "1k", 0.02),
                                          (2700, "1k", 0.02), (10000, "10k", 0.02),
                                          (47000, "10k", 0.02), (150000, "10k", 0.04)]:
            _, m = make_meter(r_true, d)
            res = run(m.measure("auto"))
            assert res["status"] == "ok", res
            assert res["range"] == expect_range, (r_true, res["range"])
            err = abs(res["ohms"] - r_true) / r_true
            assert err < tol, "R=%s read %s (err %.2f%%)" % (r_true, res["ohms"], err * 100)


def test_meter_open_and_short():
    with tempfile.TemporaryDirectory() as d:
        _, m = make_meter(None, d)
        r = run(m.measure("auto"))
        assert r["status"] == "open" and r["ohms"] is None and r["range"] == "10k", r
        _, m = make_meter(0.2, d)
        assert run(m.measure("auto"))["status"] == "short"
        _, m = make_meter(5e6, d)
        assert run(m.measure("auto"))["status"] in ("open", "over_range")


def test_ranges_released_after_measure():
    with tempfile.TemporaryDirectory() as d:
        c, m = make_meter(150, d)
        run(m.measure("auto"))
        for rng, (pin, _, _) in R2_RANGES.items():
            assert c.pins[pin] == ("in", None), (rng, c.pins[pin])


def test_released_pins_get_their_input_buffer_off():
    # RP2350 erratum E9: every high-Z drive pin must have its input buffer turned off, at start and after each range.
    with tempfile.TemporaryDirectory() as d:
        c = Circuit(10000)
        offs = []
        m = resistance.ResistanceMeter(c.ads(), c.pin_cls(), os.path.join(d, "cal.json"), input_off=offs.append)
        assert sorted(offs) == [14, 15], offs
        offs.clear()
        run(m.measure("1k"))
        assert offs == [14] and c.pins[14] == ("in", None), offs
        run(m.measure("10k"))
        assert offs == [14, 15] and c.pins[15] == ("in", None), offs


def test_self_test_passes_with_open_clips():
    with tempfile.TemporaryDirectory() as d:
        c, m = make_meter(None, d)
        res = run(m.self_test())
        assert res["ok"], res
        assert abs(res["results"]["cal1"]["error_pct"]) < 1.0, res
        assert abs(res["results"]["cal2"]["error_pct"]) < 1.0, res
        assert c.cal_on == {}                       # both relays open again
        for rng, (pin, _, _) in R2_RANGES.items():
            assert c.pins[pin] == ("in", None)


def test_self_test_fails_with_something_connected():
    with tempfile.TemporaryDirectory() as d:
        c, m = make_meter(1000.0, d)               # a 1 kohm resistor on the clips
        res = run(m.self_test())
        assert not res["ok"], res
        assert not res["results"]["cal1"]["pass"]  # 510 || 1000 = 338 ohm
        assert c.cal_on == {}


def test_zero_calibration_persists():
    with tempfile.TemporaryDirectory() as d:
        c, m = make_meter(1.0, d)              # leads shorted, 1 ohm of lead resistance
        lead = run(m.calibrate_zero())
        assert 0.5 < lead < 1.5, lead
        with open(os.path.join(d, "cal.json")) as f:
            assert abs(json.load(f)["lead_ohms"] - lead) < 1e-9
        c.r_dut = 151.0                        # 150 ohm coil + 1 ohm leads
        _, m2 = make_meter(151.0, d)           # new instance loads the calibration
        assert abs(run(m2.measure("1k"))["ohms"] - 150) < 3


def test_zero_calibration_rejects_open_leads():
    with tempfile.TemporaryDirectory() as d:
        _, m = make_meter(220.0, d)
        try:
            run(m.calibrate_zero())
        except ValueError:
            pass
        else:
            raise AssertionError("expected ValueError")
        assert m.lead_ohms == 0.0


def test_api_routes():
    with tempfile.TemporaryDirectory() as d:
        _, m = make_meter(150, d)
        srv = app.build(m, {"mode": "ap", "ip": "192.168.4.1"})

        st, ct, body = run(srv.dispatch("GET", "/api/v1/info"))
        info = json.loads(body)
        assert st == 200 and info["ip"] == "192.168.4.1" and info["fw_version"] == app.FW_VERSION

        st, _, body = run(srv.dispatch("GET", "/api/v1/resistance?range=1k"))
        r = json.loads(body)
        assert st == 200 and r["ok"] and abs(r["ohms"] - 150) < 3

        st, _, body = run(srv.dispatch("GET", "/api/v1/resistance?range=bogus"))
        assert st == 400 and not json.loads(body)["ok"]

        assert run(srv.dispatch("GET", "/nope"))[0] == 404
        assert run(srv.dispatch("POST", "/api/v1/info"))[0] == 405
        assert run(srv.dispatch("OPTIONS", "/api/v1/resistance"))[0] == 204
        st, ct, body = run(srv.dispatch("GET", "/"))
        assert st == 200 and ct.startswith("text/html")


def test_http_over_tcp_with_cors():
    async def go(d):
        _, m = make_meter(1000, d)
        srv = app.build(m, {"mode": "ap", "ip": "127.0.0.1"})
        server = await srv.serve("127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"GET /api/v1/resistance?range=auto HTTP/1.1\r\nHost: x\r\nOrigin: http://localhost\r\n\r\n")
        await writer.drain()
        raw = await reader.read()
        writer.close()
        server.close()
        await server.wait_closed()
        return raw

    with tempfile.TemporaryDirectory() as d:
        raw = run(go(d))
    head, _, body = raw.partition(b"\r\n\r\n")
    assert head.startswith(b"HTTP/1.1 200 OK"), head
    assert b"Access-Control-Allow-Origin: *" in head
    r = json.loads(body)
    assert r["status"] == "ok" and abs(r["ohms"] - 1000) < 20


# ---------------------------------------------------------------- CH-PU simulation
class PUSim:
    """Divider, V_BIAS, PU_TEST drive, two comparators and an optional pickup signal."""
    VB = 1.65

    def __init__(self):
        self.lines = {}        # (expander, port, bit) -> 1, 0 or "rel"
        self.log = []          # every expander write, in order
        self.reads = 0
        self.dac = [0.0, 0.0]
        self.signal = None     # function(read_index) -> volts at the J7 terminals
        self.k_error = {}      # range -> error factor on the injection step

    def state(self, spec):
        return self.lines.get((spec[0], spec[1], spec[2]), "rel")

    def active_range(self):
        on = [n for n, spec in PU_RANGES.items() if self.state(spec) == 1]
        assert len(on) <= 1, "two ranges on at once: %s" % on
        if on:
            return on[0]
        return "100" if self.state(PU_RANGES["100"]) == "rel" else None   # pull-up default

    def node(self):
        rng = self.active_range()
        if rng is None:
            return self.VB
        rb = PU_RANGES[rng][3]
        v = self.VB
        d = self.state(PU_TEST)
        if d != "rel":
            k = rb / (pumath.R_INJ + pumath.R_TOP + rb) * self.k_error.get(rng, 1.0)
            v += ((3.3 if d == 1 else 0.0) - self.VB) * k
        if self.signal:                # the pickup is connected: node = V_BIAS + ratio * (Vin - V_BIAS)
            v += (self.signal(self.reads) - self.VB) * pumath.ratio(rb)
        return max(0.02, min(3.28, v))

    def adc(self):
        sim = self

        class FakeADC:
            def read_u16(self):
                sim.reads += 1
                return int(sim.node() / 3.3 * 65535)

        return FakeADC()

    def expanders(self):
        sim = self

        class FakeEx:
            def __init__(self, name):
                self.name = name

            def write(self, port, bit, value):
                sim.lines[(self.name, port, bit)] = value
                sim.log.append((self.name, port, bit, value))

            def release(self, port, bit):
                sim.lines[(self.name, port, bit)] = "rel"
                sim.log.append((self.name, port, bit, "rel"))

        return {"EXP1": FakeEx("EXP1"), "EXP2": FakeEx("EXP2")}

    def dac_obj(self):
        sim = self

        class FakeDAC:
            def write_volts(self, ch, v):
                sim.dac[ch] = v

        return FakeDAC()

    def pins(self):
        sim = self

        class P:
            def __init__(self, ch):
                self.ch = ch

            def value(self):
                v = sim.node()
                return int(v > sim.dac[0]) if self.ch == 0 else int(v < sim.dac[1])

        return P(0), P(1)


def make_pu(sim=None):
    sim = sim or PUSim()
    pos, neg = sim.pins()
    pu = pickup.PickupInput(sim.expanders(), sim.adc(), sim.dac_obj(), pos, neg)
    return sim, pu


def fake_clock():
    t = [0]

    def clock():
        t[0] += 10
        return t[0]

    return clock


pickup.SETTLE_MS = 0
pickup._sleep_ms = lambda ms: None


def test_mcp4822_command_and_spi():
    assert mcp4822.code_for_volts(1.65) == 3300 and mcp4822.code_for_volts(9) == 4095
    assert mcp4822.code_for_volts(-1) == 0
    assert mcp4822.command(0, 3300) == 0x3000 + 3300
    assert mcp4822.command(1, 3300) == 0xB000 + 3300

    class Spi:
        def __init__(self):
            self.sent = []

        def write(self, b):
            self.sent.append((cs.v, bytes(b)))

    class Cs:
        v = 1

        def value(self, x):
            self.v = x

    cs = Cs()
    spi = Spi()
    dac = mcp4822.MCP4822(spi, cs)
    dac.write_volts(1, 1.65)
    assert spi.sent == [(0, bytes([0xBC, 0xE4]))], spi.sent      # CS low while sending, 0xB000 + 3300
    assert cs.v == 1


def test_pumath_ratios_and_steps():
    assert abs(pumath.ratio(84500) - 0.2970) < 1e-3
    assert abs(pumath.full_scale(84500) - 5.05) < 0.02
    assert abs(pumath.full_scale(16500) - 19.7) < 0.1
    assert abs(pumath.full_scale(3000) - 101.5) < 0.5
    assert abs(pumath.expected_step(84500) - 0.553) < 0.01
    assert abs(pumath.expected_step(16500) - 0.1247) < 0.003
    assert abs(pumath.expected_step(3000) - 0.0234) < 0.001
    ts = list(range(0, 100, 10))
    r = pumath.analyze(ts, [0, 0, 5, 10, 2, -3, -8, -2, 0, 0])
    assert r["status"] == "ok" and r["first"] == "pos" and r["pos_peak"] == 10 and r["neg_peak"] == -8
    assert r["peak_gap_us"] == 30 and r["width_us"] > 0
    assert pumath.analyze(ts, [0] * 10)["status"] == "no_signal"
    assert pumath.analyze([], [])["status"] == "no_data"


def test_pickup_range_break_before_make():
    sim, pu = make_pu()
    pu.set_range("20")
    writes = [w for w in sim.log]
    assert writes[-1] == ("EXP1", "A", 1, 1), writes          # the new range goes on last
    assert set(w[3] for w in writes[:-1]) == {0}              # everything else was switched off first
    assert sim.active_range() == "20" and pu.range == "20"
    try:
        pu.set_range("50")
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")


def test_pickup_safe_state_and_loads():
    sim, pu = make_pu()
    pu.set_range("5")
    pu.set_load("1k", True)
    pu.drive_test(1)
    pu.safe()
    for spec in list(PU_RANGES.values()) + list(PU_LOADS.values()) + [PU_TEST]:
        assert sim.state(spec) == "rel", spec                  # released = the hardware default
    assert sim.active_range() == "100" and pu.range == "100"


def test_pickup_self_test_passes():
    sim, pu = make_pu()
    res = pu.self_test()
    assert res["ok"], res
    assert abs(res["v_bias"] - 1.65) < 0.01
    assert not res["results"]["100"]["comparators_judged"]      # 23 mV step: states reported only
    assert res["results"]["20"]["comparators_judged"] and res["results"]["5"]["comparators_judged"]
    for name in ("100", "20", "5"):
        assert abs(res["results"][name]["error_pct"]) < 2.0, res["results"][name]
        assert abs(pu.gain[name] - 1.0) < 0.02
    assert sim.active_range() == "100"                         # left in the safe state


def test_pickup_self_test_detects_a_wrong_divider():
    sim, pu = make_pu()
    sim.k_error["20"] = 0.7                                   # the 20 V range gives 30 % too little
    res = pu.self_test()
    assert not res["ok"] and not res["results"]["20"]["pass"], res
    assert res["results"]["100"]["pass"] and res["results"]["5"]["pass"]
    assert pu.gain == {"100": 1.0, "20": 1.0, "5": 1.0}, pu.gain   # a failed test keeps the old gains


def test_pickup_capture_pulse():
    pickup._ticks_us = fake_clock()

    def pulse(amp):
        def sig(i):                                           # biphasic pulse starting at read 300
            k = i - 300
            if 0 <= k < 15:
                return amp
            if 15 <= k < 30:
                return -0.8 * amp
            return 0.0
        return sig

    sim, pu = make_pu()
    pu.set_range("100")
    sim.signal = pulse(40.0)
    r = pu.capture_pulse(n=200)
    assert r["status"] == "ok" and r["first"] == "pos", r
    assert abs(r["pos_peak"] - 40.0) < 1.5 and abs(r["neg_peak"] + 32.0) < 1.5, r
    assert r["area_pos_vms"] > 0 and r["area_neg_vms"] > 0 and "complete" in r, r
    assert not r["clipped"] and r["advice"] is None, r
    sim, pu = make_pu()
    sim.signal = pulse(10.0)                                  # 10 V on a 100 V range: too small
    r = pu.capture_pulse(n=200)
    assert r["status"] == "ok" and "small" in r["advice"], r
    sim, pu = make_pu()
    r = pu.capture_pulse(n=50, timeout_ms=1)                  # no pulse: times out
    assert r["status"] == "no_signal", r


def test_lobe_areas_do_not_depend_on_swipe_speed():
    import math

    def swipe(amp, n=4000, dt=20):
        """A half-sine + lobe and a wider - lobe with the same area (the flux goes back), width ~ 1/amp."""
        w = int(6000 / amp)
        t = [i * dt for i in range(n)]
        v = []
        for x in t:
            x -= 2000
            if 0 <= x < w:
                v.append(amp * math.sin(math.pi * x / w))
            elif w <= x < 5 * w:
                v.append(-0.25 * amp * math.sin(math.pi * (x - w) / (4 * w)))
            else:
                v.append(0.001)                               # a small offset left in the base level
        return t, v
    areas = []
    for amp in (0.8, 1.5, 2.5):
        t, v = swipe(amp)
        a = pumath.lobe_areas(t, v)
        assert a["complete"], a
        areas.append((a["area_pos_vms"], a["area_neg_vms"]))
    expect = 6.0 * 2 / math.pi                                # amp x width x 2/pi = 3.82 V ms whatever the speed
    for p, n in areas:
        assert abs(p - expect) / expect < 0.04 and abs(n - expect) / expect < 0.04, areas
    t, v = swipe(0.8, n=500)                                   # window too short: the - lobe is cut off
    assert not pumath.lobe_areas(t, v)["complete"]


def test_lobe_tracker_and_j7_log():
    tr = pumath.LobeTracker(10, 5)
    for t, d in enumerate([0, 3, 12, 30, 20, 4, 0, -11, -25, -2, 0, 15]):
        tr.feed(t, d)
    lobes = tr.finish(20)
    assert lobes == [(2, 3, 30, 3), (7, 2, -25, 8), (11, 9, 15, 11)], lobes
    pickup._ticks_us = fake_clock()                           # 10 us per sample

    def rig(i):                                               # one pulse every 2000 samples (20 ms): +5 V, gap, -4 V
        k = i % 2000
        if 100 <= k < 200:
            return 5.0
        if 250 <= k < 350:
            return -4.0
        return 0.0
    sim, pu = make_pu()
    pu.set_range("20")
    sim.signal = rig
    r = pu.log_lobes(seconds=1, thr_v=0.5)
    lines = r["csv"].split("\n")
    assert lines[0] == "t_ms,dur_us,peak_v,t_peak_ms" and r["count"] == len(lines) - 1, lines[:2]
    lobes = [[float(x) for x in ln.split(",")] for ln in lines[1:]]
    assert r["status"] == "ok" and not r["clipped"] and 95 <= len(lobes) <= 101, (len(lobes), r["clipped"])
    pos = [x for x in lobes if x[2] > 0]
    neg = [x for x in lobes if x[2] < 0]
    assert all(abs(x[2] - 5.0) < 0.3 for x in pos) and all(abs(x[2] + 4.0) < 0.3 for x in neg), lobes[:4]
    assert all(900 <= x[1] <= 1100 for x in lobes), lobes[:4]
    assert 19.5 <= pos[1][0] - pos[0][0] <= 20.5, pos[:2]      # period in ms


def test_decimate_minmax_keeps_peaks():
    t = list(range(0, 20000, 10))
    v = [0.0] * len(t)
    v[777], v[1500] = 5.0, -3.0
    to, vo = pumath.decimate_minmax(t, v, 100)
    assert len(vo) <= 100 and max(vo) == 5.0 and min(vo) == -3.0
    assert to == sorted(to) and to[vo.index(5.0)] == 7770
    assert pumath.decimate_minmax([1, 2], [0.5, 0.6], 100) == ([1, 2], [0.5, 0.6])


def test_api_pickup_selftest_capture_and_flex():
    pickup._ticks_us = fake_clock()
    with tempfile.TemporaryDirectory() as d:
        _, m = make_meter(500, d)
        sim, pu = make_pu()
        srv = app.build(m, {"mode": "ap", "ip": "192.168.4.1"}, pu)
        info = json.loads(run(srv.dispatch("GET", "/api/v1/info"))[2])
        assert "pickup" in info["features"] and "flex" in info["features"], info
        assert info["pickup_ready"] is None, info                     # no self-test yet
        srv_boot = app.build(m, {"mode": "ap", "ip": "192.168.4.1"}, pu, pickup_selftest_at_boot=True)
        assert json.loads(run(srv_boot.dispatch("GET", "/api/v1/info"))[2])["pickup_ready"] is True

        st, _, body = run(srv.dispatch("POST", "/api/v1/pickup/selftest"))
        r = json.loads(body)
        assert st == 200 and r["ok"] and r["pass"] and "100" in r["results"], r

        start = sim.reads                                       # the self-test used up ADC reads

        def sig(i):
            k = i - start - 300
            return 40.0 if 0 <= k < 15 else (-32.0 if 15 <= k < 30 else 0.0)
        sim.signal = sig
        st, _, body = run(srv.dispatch("POST", "/api/v1/pickup/capture?range=100&load=10k&timeout_s=2"))
        r = json.loads(body)
        assert st == 200 and r["ok"] and r["status"] == "ok" and r["first"] == "pos", r
        assert abs(r["pos_peak"] - 40.0) < 1.5 and r["self_tested"] is True and r["load"] == "10k", r
        assert 0 < len(r["wave"]["v"]) <= app.WAVE_POINTS and len(r["wave"]["t_us"]) == len(r["wave"]["v"])
        assert max(r["wave"]["v"]) == r["pos_peak"]
        for spec in PU_LOADS.values():
            assert sim.state(spec) != 1, spec                  # the load is off again after the capture

        st, _, body = run(srv.dispatch("POST", "/api/v1/pickup/capture?load=5k"))
        assert st == 400, body
        st, _, body = run(srv.dispatch("POST", "/api/v1/pickup/capture?range=50"))
        assert st == 400, body

        st, _, body = run(srv.dispatch("POST", "/api/v1/resistance/flex?seconds=1"))
        r = json.loads(body)
        assert st == 200 and r["ok"] and r["verdict"] == "pass" and r["events"] == [], r
        assert r["count"] >= 3 and r["good"] == r["count"] and abs(r["baseline_ohms"] - 500) < 10, r
        st, _, _ = run(srv.dispatch("POST", "/api/v1/resistance/flex?seconds=500"))
        assert st == 400


def test_api_busy_guard():
    with tempfile.TemporaryDirectory() as d:
        _, m = make_meter(150, d)
        srv = app.build(m, {"mode": "ap", "ip": "x"})

        async def both():
            flex = asyncio.ensure_future(srv.dispatch("POST", "/api/v1/resistance/flex?seconds=1"))
            await asyncio.sleep(0.05)
            second = await srv.dispatch("GET", "/api/v1/resistance")
            return await flex, second
        (st1, _, _), (st2, _, body2) = run(both())
        assert st1 == 200 and st2 == 409 and b"busy" in body2, body2


# ---------------------------------------------------------------- CH-TG trigger generator and arm stage
import arm  # noqa: E402
import tgmath  # noqa: E402
import trigger  # noqa: E402
from hw_pins import TG_DAC_N_ADDR, TG_DAC_P_ADDR, TG_EN, TG_IMP  # noqa: E402

arm._sleep_ms = lambda ms: None


def test_tgmath_codes_and_limits():
    assert tgmath.dac_code(0.0) == 0
    assert tgmath.dac_code(1.0) == 1241
    assert tgmath.amplitude_codes(3.0, 1.0) == (1241, 1241)       # V_AMP+ = 3 x DAC_P, V_AMP- = -DAC_N
    cp, cn = tgmath.amplitude_codes(8.0, 3.3)
    assert cp == 3310 and cn == 4095, (cp, cn)
    for bad in ((8.1, 0), (-0.1, 0), (0, 3.4), (0, -1)):
        try:
            tgmath.amplitude_codes(*bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    assert abs(tgmath.source_ohms("100") - 227.0) < 1e-6
    assert abs(tgmath.source_ohms("2k2") - 2327.0) < 1e-6


def test_tgmath_readback_dividers():
    near = lambda a, b: abs(a - b) < 0.01
    # idle (disarmed, DACs 0): OUT 0 V -> 1.013 V at AIN0, V_AMP- 0 V -> 1.98 V at AIN2
    r = tgmath.readback(3.3 * (100 * 33 / 133) / (56 + 100 * 33 / 133), 0.0, 1.98, 0.0)
    assert near(r["v_out"], 0.0) and near(r["v_amp_pos"], 0.0) and near(r["v_amp_neg"], 0.0) and near(r["v_armed"], 0.0), r
    # forward: OUT +3 V, V_AMP+ 3 V, V_AMP- -1 V, 12V_ARMED 12 V
    g = 1 / 100 + 1 / 33 + 1 / 56
    r = tgmath.readback((3.0 / 100 + 3.3 / 56) / g, 3.0 * 30 / 98, (-1.0 / 150 + 3.3 / 100) / (1 / 150 + 1 / 100), 12.0 * 27 / 127)
    assert near(r["v_out"], 3.0) and near(r["v_amp_pos"], 3.0) and near(r["v_amp_neg"], -1.0) and near(r["v_armed"], 12.0), r


def test_tgmath_pattern_and_trigger_replay():
    segs = tgmath.parse_pattern("p3500,g500 n3500  g500,p3500 g13000 n3500")
    assert segs == [("p", 3500), ("g", 500), ("n", 3500), ("g", 500), ("p", 3500), ("g", 13000), ("n", 3500)], segs
    assert tgmath.check_pattern(460, segs) > 0
    for bad in ("", "g500", "x100", "p20", "p", "p500 " * 17):
        try:
            tgmath.parse_pattern(bad)
            raise AssertionError("accepted %r" % bad)
        except ValueError:
            pass
    try:
        tgmath.check_pattern(6000, segs)                     # 28 ms in a 10 ms period
        raise AssertionError("too long accepted")
    except ValueError:
        pass
    sim, tg = make_tg()
    tg.set_source("470")
    tg.enable()
    sim.pin_log["a"].clear()
    sim.pin_log["b"].clear()
    res = asyncio.run(tg.run(600, 0, count=2, pattern=tgmath.parse_pattern("p1000 n1000 g2000 n500")))
    assert res["shape"] == "pattern" and res["events"] == 2, res
    ra = [t for t, v in sim.pin_log["a"] if v == 1]
    rb = [t for t, v in sim.pin_log["b"] if v == 1]
    assert len(ra) == 2 and len(rb) == 4, (ra, rb)
    assert 950 <= rb[0] - ra[0] <= 1100 and 2950 <= rb[1] - rb[0] <= 3100, (ra, rb)
    for name in ("a", "b"):
        assert sim.pin_log[name][-1][1] == 0
    both = [t for t, v in sim.pin_log["a"] if v == 1 for t2, v2 in sim.pin_log["b"] if v2 == 1 and t2 == t]
    assert not both, both


def test_tgmath_profile_checks():
    assert tgmath.period_us(1000) == 60000
    assert tgmath.period_us(1000, 2) == 30000
    assert tgmath.check_profile(6000, 500, 200, 300) == 10000
    for bad in ((6000, 40, 0, 0), (6000, 0, 0, 0), (6000, 500, -1, 300), (6000, 8000, 0, 1000), (0, 500, 0, 0),
                (30000, 500, 0, 0)):
        try:
            tgmath.check_profile(*bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    assert tgmath.shape(500, 300) == "biphasic" and tgmath.shape(500, 0) == "positive"
    assert tgmath.shape(0, 300) == "negative"


class ArmSim:
    """12V_MID follows PWR_EN, 12V_ARMED needs K1 (RLY_EN) and Q2. welded: K1 stuck closed.
    residual: ARM_SENSE reads live this many more times (a charged CDI on J3). slow_rise: once both switches are on,
    ARM_SENSE reads dead this many times first (CDI capacitors charging)."""
    def __init__(self, welded=False, dead_mid=False, residual=0, slow_rise=0):
        self.residual = residual
        self.slow_rise = slow_rise
        self.pwr_v = 0
        self.rly_v = 0
        self.welded = welded
        self.dead_mid = dead_mid
        self.log = []
        sim = self

        class Out:
            def __init__(self, name):
                self.name = name

            def value(self, v):
                if self.name == "pwr":
                    sim.pwr_v = v
                else:
                    sim.rly_v = v
                sim.log.append((self.name, v))

        class Sense:
            def value(self):
                if sim.residual > 0:
                    sim.residual -= 1
                    return 0
                live = sim.pwr_v and (sim.rly_v or sim.welded)
                if live and sim.rly_v and sim.slow_rise > 0:
                    sim.slow_rise -= 1
                    return 1
                return 0 if live else 1

        self.pwr = Out("pwr")
        self.rly = Out("rly")
        self.sense_pin = Sense()

    def mid_read(self):
        return 0 if (self.pwr_v and not self.dead_mid) else 1


def make_arm(**kw):
    sim = ArmSim(**kw)
    return sim, arm.Arm(sim.pwr, sim.rly, sim.sense_pin, sim.mid_read)


def test_arm_sequence_order_and_disarm():
    sim, a = make_arm()
    s = a.arm()
    assert s["mid_live"] and s["armed_live"] and a.is_armed()
    arm_part = sim.log[sim.log.index(("rly", 1)):]
    assert arm_part[:2] == [("rly", 1), ("pwr", 1)], sim.log           # K1 first, then Q2
    s = a.disarm()
    assert not s["mid_live"] and not s["armed_live"]
    assert sim.log[-2:] == [("pwr", 0), ("rly", 0)], sim.log            # Q2 first, then K1


def test_arm_waits_for_a_charged_cdi_and_a_slow_rail():
    fed = []
    sim = ArmSim(residual=20, slow_rise=20)
    a = arm.Arm(sim.pwr, sim.rly, sim.sense_pin, sim.mid_read, lambda: fed.append(1))
    s = a.arm()                                         # waits out both instead of failing
    assert s["armed_live"] and s["mid_live"] and fed, (s, len(fed))
    a.disarm()
    sim = ArmSim(residual=10 ** 6)                      # never drains: clear message, nothing switched on
    a = arm.Arm(sim.pwr, sim.rly, sim.sense_pin, sim.mid_read)
    arm.RESIDUAL_MS, saved = 200, arm.RESIDUAL_MS
    try:
        a.arm()
        raise AssertionError("charged rail accepted")
    except arm.ArmError as e:
        assert "still charged" in str(e), e
    finally:
        arm.RESIDUAL_MS = saved
    assert ("rly", 1) not in sim.log and ("pwr", 1) not in sim.log, sim.log


def test_arm_switches_off_after_an_i2c_error():
    sim = ArmSim()

    def mid():
        if sim.rly_v and sim.pwr_v:                     # the expander fails once both switches are on
            raise OSError(5)
        return sim.mid_read()
    a = arm.Arm(sim.pwr, sim.rly, sim.sense_pin, mid)
    try:
        a.arm()
        raise AssertionError("I2C error ignored")
    except arm.ArmError as e:
        assert "I2C" in str(e), e
    assert sim.pwr_v == 0 and sim.rly_v == 0, sim.log
    flaky = [2]                                         # two glitches, then fine: the retry rides through

    def mid2():
        if flaky[0] and sim2.pwr_v:
            flaky[0] -= 1
            raise OSError(5)
        return sim2.mid_read()
    sim2 = ArmSim()
    a = arm.Arm(sim2.pwr, sim2.rly, sim2.sense_pin, mid2)
    assert a.arm()["armed_live"]


def test_arm_detects_a_welded_relay_and_a_dead_q2():
    sim, a = make_arm(welded=True)
    try:
        a.arm()
    except arm.ArmError as e:
        assert "weld" in str(e).lower() or "live" in str(e).lower(), e
    else:
        raise AssertionError("welded relay not detected")
    assert sim.pwr_v == 0 and sim.rly_v == 0
    sim, a = make_arm(dead_mid=True)
    try:
        a.arm()
    except arm.ArmError as e:
        assert "MID_SENSE" in str(e), e
    else:
        raise AssertionError("dead MID_SENSE not detected")
    assert sim.pwr_v == 0 and sim.rly_v == 0


class TGSim:
    def __init__(self):
        self.t = [0]
        self.i2c_writes = []
        self.exp_writes = []
        self.pin_log = {"a": [], "b": []}
        self.armed = True
        self.drop_after_rises = None
        sim = self

        class I2C:
            def writeto(self, addr, data):
                sim.i2c_writes.append((addr, bytes(data)))

        class Pin:
            def __init__(self, name):
                self.name = name

            def value(self, v):
                sim.pin_log[self.name].append((sim.t[0], v))
                if (self.name == "a" and v == 1 and sim.drop_after_rises is not None):
                    n = sum(1 for _, x in sim.pin_log["a"] if x == 1)
                    if n >= sim.drop_after_rises:
                        sim.armed = False

        class Exp:
            def __init__(self, name):
                self.name = name

            def write(self, port, bit, value):
                sim.exp_writes.append((self.name, port, bit, value))

        class FakeArm:
            def is_armed(self):
                return sim.armed

        self.i2c = I2C()
        self.pa = Pin("a")
        self.pb = Pin("b")
        self.exps = {"EXP1": Exp("EXP1"), "EXP2": Exp("EXP2")}
        self.arm = FakeArm()

        def clock():
            sim.t[0] += 10
            return sim.t[0]

        async def sleep(ms):
            sim.t[0] += int(ms) * 1000
            await asyncio.sleep(0)                # really yield, so stop() from another task can run

        trigger._ticks_us = clock
        trigger._sleep_ms = sleep


def make_tg():
    sim = TGSim()
    return sim, trigger.TriggerGenerator(sim.i2c, sim.exps, sim.pa, sim.pb, sim.arm)


def test_trigger_starts_safe_and_sets_amplitude():
    sim, tg = make_tg()
    assert (TG_DAC_P_ADDR, bytes([0, 0])) in sim.i2c_writes and (TG_DAC_N_ADDR, bytes([0, 0])) in sim.i2c_writes
    assert ("EXP1", "B", 7, 0) in sim.exp_writes                      # output disabled
    sim.i2c_writes.clear()
    tg.set_amplitude(3.0, 1.0)
    assert sim.i2c_writes == [(TG_DAC_P_ADDR, bytes([0x04, 0xD9])), (TG_DAC_N_ADDR, bytes([0x04, 0xD9]))], sim.i2c_writes
    try:
        tg.set_amplitude(9.0, 0)
    except ValueError:
        pass
    else:
        raise AssertionError("amplitude limit")


def test_trigger_source_break_before_make_and_enable_rules():
    sim, tg = make_tg()
    try:
        tg.enable()
    except trigger.TriggerError:
        pass
    else:
        raise AssertionError("enable without a source")
    tg.set_source("100")
    sim.exp_writes.clear()
    tg.set_source("470")
    on = [w for w in sim.exp_writes if w[3] == 1]
    assert len(on) == 1 and on[0][:3] == ("EXP1", "B", 5), sim.exp_writes
    assert sim.exp_writes.index(("EXP1", "B", 4, 0)) < sim.exp_writes.index(on[0])     # old one off first
    sim.armed = False
    try:
        tg.enable()
    except trigger.TriggerError:
        pass
    else:
        raise AssertionError("enable while not armed")
    sim.armed = True
    tg.enable()
    assert tg.enabled and ("EXP1", "B", 7, 1) in sim.exp_writes


def test_trigger_run_timing_biphasic():
    sim, tg = make_tg()
    tg.set_source("100")
    tg.enable()
    res = asyncio.run(tg.run(6000, 500, 200, 300, count=3))
    assert res["status"] == "done" and res["events"] == 3 and res["period_us"] == 10000, res
    assert res["shape"] == "biphasic"
    def edges(log):
        """(rise, next fall) for every rising edge in the log."""
        out = []
        for i, (t, v) in enumerate(log):
            if v == 1:
                fall = next(t2 for t2, v2 in log[i + 1:] if v2 == 0)
                out.append((t, fall))
        return out

    ea = edges(sim.pin_log["a"])
    eb = edges(sim.pin_log["b"])
    assert len(ea) == len(eb) == 3, (ea, eb)
    ra = [r for r, _ in ea]
    for i in range(3):
        assert 470 <= ea[i][1] - ea[i][0] <= 560, ea                 # 500 us positive pulse
        assert 270 <= eb[i][1] - eb[i][0] <= 360, eb                 # 300 us negative pulse
        assert 680 <= eb[i][0] - ea[i][0] <= 780, (ea, eb)           # 500 + 200 us gap
    assert 9900 <= ra[1] - ra[0] <= 10100 and 9900 <= ra[2] - ra[1] <= 10100, ra
    assert sim.pin_log["a"][-1][1] == 0 and sim.pin_log["b"][-1][1] == 0   # lines low at the end


def test_trigger_run_negative_first():
    sim, tg = make_tg()
    tg.set_source("470")
    tg.enable()
    res = asyncio.run(tg.run(6000, 500, 200, 300, count=2, order="neg"))
    assert res["order"] == "neg" and res["events"] == 2, res
    rb = [t for t, v in sim.pin_log["b"] if v == 1]
    ra = [t for t, v in sim.pin_log["a"] if v == 1]
    for i in range(2):
        assert 480 <= ra[i] - rb[i] <= 580, (ra, rb)              # 300 us negative + 200 us gap, then positive
    try:
        asyncio.run(tg.run(6000, 500, 200, 300, count=1, order="up"))
        assert False, "bad order accepted"
    except ValueError:
        pass


def test_trigger_run_positive_only_and_negative_only():
    sim, tg = make_tg()
    tg.set_source("470")
    tg.enable()
    sim.pin_log["a"].clear()
    sim.pin_log["b"].clear()
    asyncio.run(tg.run(3000, 400, 0, 0, count=2))
    assert sum(1 for _, v in sim.pin_log["a"] if v == 1) == 2 and not any(v for _, v in sim.pin_log["b"])
    sim.pin_log["a"].clear()
    sim.pin_log["b"].clear()
    res = asyncio.run(tg.run(3000, 0, 0, 400, count=2))
    assert res["shape"] == "negative"
    assert sum(1 for _, v in sim.pin_log["b"] if v == 1) == 2 and not any(v for _, v in sim.pin_log["a"])


def test_trigger_stops_when_the_rail_drops():
    sim, tg = make_tg()
    tg.set_source("100")
    tg.enable()
    sim.drop_after_rises = 2
    res = asyncio.run(tg.run(6000, 500, 0, 0, count=50))
    assert res["status"] == "disarmed" and res["events"] == 2, res
    assert sim.pin_log["a"][-1][1] == 0 and sim.pin_log["b"][-1][1] == 0


def test_trigger_run_for_seconds_and_stop():
    sim, tg = make_tg()
    tg.set_source("100")
    tg.enable()
    res = asyncio.run(tg.run(6000, 300, 0, 0, seconds=0.1))
    assert res["status"] in ("done", "late") and 8 <= res["events"] <= 11, res          # 0.1 s at 100 events/s

    async def go():
        task = asyncio.ensure_future(tg.run(600, 300, 0, 0))
        await asyncio.sleep(0)
        await trigger._sleep_ms(250)
        tg.stop()
        return await task

    res = asyncio.run(go())
    assert res["status"] == "stopped", res


def test_trigger_refuses_when_disabled_or_unarmed():
    sim, tg = make_tg()
    try:
        asyncio.run(tg.run(6000, 500, 0, 0, count=1))
    except trigger.TriggerError:
        pass
    else:
        raise AssertionError("run while disabled")
    tg.set_source("100")
    tg.enable()
    tg.safe()
    assert not tg.enabled and tg.source is None


import flexstats  # noqa: E402


def test_flexstats_flex_summary():
    steady = [("ok", 500.0 + 0.3 * (i % 3)) for i in range(40)]
    r = flexstats.flex_summary(steady)
    assert r["verdict"] == "pass" and r["events"] == 0 and r["count"] == 40 and r["spread_pct"] < 0.2, r
    spike = steady[:20] + [("ok", 520.0)] + steady[21:]                      # a 4 % excursion
    r = flexstats.flex_summary(spike)
    assert r["verdict"] == "fail" and r["spread_pct"] > 3.5 and r["max_jump_pct"] > 3.5, r
    dropout = steady[:10] + [("open", None)] + steady[11:]                   # an intermittent open
    r = flexstats.flex_summary(dropout)
    assert r["verdict"] == "fail" and r["events"] == 1 and r["ok"] == 39, r
    assert flexstats.flex_summary([])["verdict"] == "no data"
    assert flexstats.flex_summary([("open", None)] * 3)["verdict"] == "fail"


# ---------------------------------------------------------------- CDI spark-test session (Stage 7) and web app
import cdi  # noqa: E402


def make_cdi():
    asim, a = make_arm()
    tsim = TGSim()
    tg = trigger.TriggerGenerator(tsim.i2c, tsim.exps, tsim.pa, tsim.pb, a)
    now = [0]
    cdi._ticks_ms = lambda: now[0]
    started = []
    s = cdi.CdiSession(a, tg, readback=lambda: {"v_armed": 12.0}, wdt_start=lambda: started.append(1),
                       wdt_feed=lambda: None)
    return asim, s, now, started


def test_cdi_session_arm_run_stop_disarm():
    asim, s, now, started = make_cdi()

    async def go():
        st = s.arm()
        assert st["armed"] and started and st["readback"]["v_armed"] == 12.0, st
        s.start_run(6000, 500, 200, 300, 2.0, 1.0, "470", 1)
        st = s.status()
        assert st["running"] and "readback" not in st and st["run_params"]["rpm"] == 6000, st
        await s.task
        assert s.last_run["status"] in ("done", "late") and s.last_run["events"] >= 90, s.last_run
        assert not s._tg.enabled                                  # output disabled after each run
        s.start_run(600, 500, 0, 0, 2.0, 0.0, "470", 30)
        await asyncio.sleep(0)
        await s.stop()
        assert s.last_run["status"] == "stopped", s.last_run
        st = await s.disarm()
        assert not st["armed"] and st["last_disarm"] == "user" and not asim.pwr_v and not asim.rly_v, st

    asyncio.run(go())


def test_cdi_session_refuses_bad_runs():
    asim, s, now, started = make_cdi()
    for args in [(600, 500, 200, 300, 2.0, 1.0)]:
        try:
            s.start_run(*args)
        except cdi.CdiError:
            pass
        else:
            raise AssertionError("run while not armed")
    s.arm()
    for bad in [dict(v_pos=9.0), dict(seconds=60), dict(rpm=0)]:
        kw = dict(rpm=600, pos_us=500, gap_us=200, neg_us=300, v_pos=2.0, v_neg=1.0)
        kw.update(bad)
        try:
            s.start_run(**kw)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted %s" % bad)
    assert not s.running
    asyncio.run(s.disarm())


def test_cdi_dead_man_rail_drop_and_idle_disarm():
    asim, s, now, started = make_cdi()

    async def go():
        s.arm()
        now[0] += (cdi.DEADMAN_S + 1) * 1000                      # no status poll from the app
        await s.supervise_once()
        assert not s.armed and "app lost" in s.last_disarm, s.last_disarm

        s.arm()
        asim.pwr_v = 0                                            # ARM switch off / E-STOP: the rail drops
        await s.supervise_once()
        assert not s.armed and "rail dropped" in s.last_disarm, s.last_disarm

        s.arm()
        for _ in range(cdi.IDLE_S + 2):                           # polled every second, but nothing run
            now[0] += 1000
            s.touch()
            await s.supervise_once()
        assert not s.armed and "idle" in s.last_disarm, s.last_disarm

    asyncio.run(go())


def test_api_cdi_routes_and_guard():
    asim, s, now, started = make_cdi()
    with tempfile.TemporaryDirectory() as d:
        _, m = make_meter(150, d)
        srv = app.build(m, {"mode": "ap", "ip": "x"}, None, s)

        async def go():
            info = json.loads((await srv.dispatch("GET", "/api/v1/info"))[2])
            assert "cdi" in info["features"], info
            st, _, b = await srv.dispatch("POST", "/api/v1/cdi/run")
            assert st == 409, b
            st, _, b = await srv.dispatch("POST", "/api/v1/cdi/arm")
            r = json.loads(b)
            assert st == 200 and r["ok"] and r["armed"], r
            st, _, b = await srv.dispatch("GET", "/api/v1/resistance")
            assert st == 409 and "disarm" in json.loads(b)["error"], b    # no other test while armed
            st, _, b = await srv.dispatch("POST", "/api/v1/cdi/run?rpm=600&v_pos=9")
            assert st == 400, b
            st, _, b = await srv.dispatch("POST", "/api/v1/cdi/run?rpm=3000&seconds=1")
            r = json.loads(b)
            assert st == 200 and r["running"], r
            st, _, b = await srv.dispatch("POST", "/api/v1/cdi/run")
            assert st == 409, b
            await s.task
            r = json.loads((await srv.dispatch("GET", "/api/v1/cdi/status"))[2])
            assert r["ok"] and r["last_run"]["events"] >= 45 and r["armed"], r
            st, _, b = await srv.dispatch("POST", "/api/v1/cdi/run?rpm=460&seconds=1&pattern=p3500,g500,n3500,g500,p3500,g13000,n3500")
            r = json.loads(b)
            assert st == 200 and r["run_params"]["pattern"].startswith("p3500"), r
            await s.task
            assert s.last_run["shape"] == "pattern" and s.last_run["events"] >= 7, s.last_run
            st, _, b = await srv.dispatch("POST", "/api/v1/cdi/run?rpm=600&pattern=q100")
            assert st == 400, b
            r = json.loads((await srv.dispatch("POST", "/api/v1/cdi/disarm"))[2])
            assert r["ok"] and not r["armed"], r
            assert (await srv.dispatch("GET", "/api/v1/resistance"))[0] == 200

        asyncio.run(go())


def test_static_web_app_files():
    with tempfile.TemporaryDirectory() as d:
        www = os.path.join(d, "www")
        os.mkdir(www)
        os.mkdir(os.path.join(www, "sub"))
        page = b"<!doctype html><h1>SPARKBENCH</h1>"
        js = ("// " + "x" * 3000 + "\n").encode()                  # more than one CHUNK
        with open(os.path.join(www, "index.html"), "wb") as f:
            f.write(page)
        with open(os.path.join(www, "app.js"), "wb") as f:
            f.write(js)
        _, m = make_meter(150, d)
        srv = app.build(m, {"mode": "ap", "ip": "127.0.0.1"}, static_dir=www)

        st, ct, p = run(srv.dispatch("GET", "/"))
        assert st == 200 and ct.startswith("text/html") and p[0] == "file" and p[2] == len(page), (st, ct, p)
        assert run(srv.dispatch("GET", "/app.js"))[1] == "application/javascript"
        for bad in ("/missing.js", "/../run_tests.py", "/sub"):
            assert run(srv.dispatch("GET", bad))[0] == 404, bad
        assert run(srv.dispatch("GET", "/api/v1/info"))[0] == 200           # routes still win

        async def fetch(path):
            server = await srv.serve("127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(("GET %s HTTP/1.1\r\nHost: x\r\n\r\n" % path).encode())
            await writer.drain()
            raw = await reader.read()
            writer.close()
            server.close()
            await server.wait_closed()
            return raw

        head, _, body = run(fetch("/app.js")).partition(b"\r\n\r\n")
        assert head.startswith(b"HTTP/1.1 200 OK") and body == js, head


def test_web_app_files_exist():
    """firmware/src/www: every script and stylesheet the page loads is there."""
    import re
    www = os.path.join(HERE, "..", "src", "www")
    with open(os.path.join(www, "index.html")) as f:
        html = f.read()
    refs = re.findall(r'(?:src|href)="([^"#:]+)"', html)
    assert refs, "index.html loads nothing"
    for ref in refs:
        assert os.path.isfile(os.path.join(www, ref)), ref



def main():
    tests = [(n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print("PASS", name)
        except Exception:
            failed += 1
            print("FAIL", name)
            traceback.print_exc()
    print("\n%d passed, %d failed" % (len(tests) - failed, failed))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
