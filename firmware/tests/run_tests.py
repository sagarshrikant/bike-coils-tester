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
import resistance  # noqa: E402
import app  # noqa: E402
from hw_pins import R2_ADS_NODE, R2_CAL, R2_RANGES  # noqa: E402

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
