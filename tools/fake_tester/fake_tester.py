#!/usr/bin/env python3
"""SPARKBENCH fake tester: the real firmware (app.py, cdi.py, arm.py, trigger.py, pickup.py, resistance.py) running
on a laptop with simulated hardware underneath, serving the garage web app (firmware/src/www).

    python3 tools/fake_tester/fake_tester.py            # then open http://<laptop-ip>:8080 on the phone
    python3 tools/fake_tester/fake_tester.py --port 9000

The control page http://<laptop-ip>:8080/sim chooses what is "connected" (coil on J6, pickup on J7, the CDI type, the
12 V supply, arming faults) and shows whether the simulated plug would spark for the run in progress.
Nothing here talks to real hardware. Python 3.8+, standard library only.
"""
import argparse
import asyncio
import math
import os
import random
import socket
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "firmware", "src")
sys.path.insert(0, SRC)

import app  # noqa: E402
import arm  # noqa: E402
import cdi  # noqa: E402
import pickup  # noqa: E402
import pumath  # noqa: E402
import trigger  # noqa: E402
from hw_pins import MID_SENSE, PU_LOADS, PU_RANGES, PU_TEST, R2_ADS_NODE, R2_CAL, R2_RANGES  # noqa: E402
from resistance import ResistanceMeter  # noqa: E402

# ------------------------------------------------------------------ scenario (changed from the /sim page)
SCENARIO = {
    "j6": "good",          # good (497.6 ohm) | open | short | intermittent | 120 | 2500
    "j7": "swipe",         # none | swipe (positive first) | swipe_neg | rig (service rig, 460 RPM)
    "supply": "on",        # on | off: the 12 V supply on J1
    "cdi": "pep",          # pep (fires on the short pulse) | digital (fires on a pattern) | dead
    "arm_fault": "none",   # none | i2c_once (one MID_SENSE glitch, the retry rides through) | i2c_fail | slow_rise (1 s)
}
CHOICES = {
    "j6": ["good", "open", "short", "intermittent", "120", "2500"],
    "j7": ["none", "swipe", "swipe_neg", "rig"],
    "supply": ["on", "off"],
    "cdi": ["pep", "digital", "dead"],
    "arm_fault": ["none", "i2c_once", "i2c_fail", "slow_rise"],
}
GOLDEN_OHMS = 497.6


# ------------------------------------------------------------------ shared expander lines (EXP1, EXP2)
class Lines:
    def __init__(self):
        self.state = {}          # (exp, port, bit) -> 1, 0 or "rel"

    def get(self, spec):
        return self.state.get((spec[0], spec[1], spec[2]), "rel")


LINES = Lines()


class FakeExpander:
    def __init__(self, name):
        self.name = name

    def write(self, port, bit, value):
        LINES.state[(self.name, port, bit)] = value

    def release(self, port, bit):
        LINES.state[(self.name, port, bit)] = "rel"

    def read(self, port, bit):
        if (self.name, port, bit) == (MID_SENSE[0], MID_SENSE[1], MID_SENSE[2]):
            return ARM.mid_level()
        return 1


EXPANDERS = {"EXP1": FakeExpander("EXP1"), "EXP2": FakeExpander("EXP2")}


# ------------------------------------------------------------------ CH-R2 (coil on J6)
class FakePin:
    IN, OUT = 0, 1
    pins = {}

    def __init__(self, gpio, mode=0, value=None):
        self.gpio, self.mode, self.v = gpio, mode, value or 0
        FakePin.pins[gpio] = self

    def init(self, mode, value=None):
        self.mode = mode
        if value is not None:
            self.v = value

    def value(self, v=None):
        if v is None:
            return self.v
        self.v = v


def dut_ohms():
    j6 = SCENARIO["j6"]
    if j6 == "open":
        return None
    if j6 == "short":
        return 0.2
    if j6 == "intermittent" and random.random() < 0.08:
        return None                                   # the wire breaks for a moment while flexed
    base = GOLDEN_OHMS if j6 in ("good", "intermittent") else float(j6)
    return base * (1 + random.gauss(0, 0.0005))


class FakeR2Ads:
    def read_volts(self, channel, full_scale):
        for name, (gpio, top_ch, ref) in R2_RANGES.items():
            p = FakePin.pins.get(gpio)
            if p and p.mode == FakePin.OUT and p.v:
                break
        else:
            return 0.0
        r = dut_ohms()
        for exp, port, bit, cal_ohms, _ in R2_CAL.values():           # self-test reference relays
            if LINES.get((exp, port, bit)) == 1:
                r = cal_ohms if r is None else r * cal_ohms / (r + cal_ohms)
        v_top = 3.3
        if channel == top_ch:
            v = v_top
        elif channel == R2_ADS_NODE:
            v = v_top if r is None else v_top * r / (ref + r)
        else:
            return 0.0
        return min(full_scale, v + random.gauss(0, 0.0002))


# ------------------------------------------------------------------ CH-PU (pickup on J7), on a virtual clock
VT = [0]                         # virtual microseconds: the capture loops run much faster than real time


def vclock():
    VT[0] += 33                  # about the Pico's 30 kS/s capture rate
    return VT[0]


def half_sine(t, start, width, amp):
    if start <= t < start + width:
        return amp * math.sin(math.pi * (t - start) / width)
    return 0.0


_AMPS = {}


def _swipe_amp(k):
    if k not in _AMPS:
        _AMPS[k] = random.Random(k).uniform(0.8, 2.5)
    return _AMPS[k]


def j7_volts(t_us):
    j7 = SCENARIO["j7"]
    if j7 in ("swipe", "swipe_neg"):              # one hand swipe every 1.2 s, size varies with the swipe speed
        k, t = divmod(t_us, 1200000)
        amp = _swipe_amp(int(k))
        width = 6000 / amp                        # a faster swipe is bigger and shorter
        sign = 1 if j7 == "swipe" else -1
        # the - lobe is wider and lower with the same area (the flux returns): area = amp x width x 2/pi, speed-free
        return sign * (half_sine(t, 300000, width, amp) - half_sine(t, 300000 + width, width * 4, 0.25 * amp))
    if j7 == "rig":                               # the service rig at about 460 RPM (J7 log, 2026-12-20)
        t = t_us % 130000
        return (half_sine(t, 0, 3500, 3.8) - half_sine(t, 4000, 3500, 3.7) + half_sine(t, 8000, 3500, 3.7)
                - half_sine(t, 26000, 3500, 3.6))
    return 0.0


class FakePU:
    VB = 1.65

    def node(self):
        on = [n for n, spec in PU_RANGES.items() if LINES.get(spec) == 1]
        rng = on[0] if on else ("100" if LINES.get(PU_RANGES["100"]) == "rel" else None)
        if rng is None:
            return self.VB
        rb = PU_RANGES[rng][3]
        v = self.VB
        connected = SCENARIO["j7"] != "none"
        d = LINES.get(PU_TEST)
        if d != "rel":                            # self-test drive; a coil on J7 nearly shorts it
            k = rb / (pumath.R_INJ + pumath.R_TOP + rb) * (0.03 if connected else 1.0)
            v += ((3.3 if d == 1 else 0.0) - self.VB) * k
        loaded = any(LINES.get(spec) == 1 for spec in PU_LOADS.values())
        v += j7_volts(VT[0]) * pumath.ratio(rb) * (0.75 if loaded else 1.0)
        return max(0.02, min(3.28, v + random.gauss(0, 0.0004)))

    def read_u16(self):
        return int(self.node() / 3.3 * 65535)


class FakePUDac:
    def __init__(self):
        self.v = [0.0, 0.0]

    def write_volts(self, ch, v):
        self.v[ch] = v


class FakeCmp:
    def __init__(self, pu, dac, ch):
        self.pu, self.dac, self.ch = pu, dac, ch

    def value(self):
        v = self.pu.node()
        return int(v > self.dac.v[0]) if self.ch == 0 else int(v < self.dac.v[1])


# ------------------------------------------------------------------ arm stage and trigger generator (12 V side)
class FakeArm:
    """PWR_EN (Q2), RLY_EN (K1), ARM_SENSE (low = live) and MID_SENSE (via the expander)."""
    def __init__(self):
        self.pwr = FakePin(22)
        self.rly = FakePin(0)
        self.both_on_at = None
        self.i2c_fault_used = False
        arm_self = self

        class Sense:
            def value(self):
                return 0 if arm_self.armed_live() else 1

        self.sense_pin = Sense()

    def supply(self):
        return SCENARIO["supply"] == "on"

    def armed_live(self):
        if not (self.supply() and self.pwr.v and self.rly.v):
            self.both_on_at = None
            return False
        now = time.monotonic()
        if self.both_on_at is None:
            self.both_on_at = now
        return SCENARIO["arm_fault"] != "slow_rise" or now - self.both_on_at > 1.0

    def mid_level(self):
        fault = SCENARIO["arm_fault"]
        if self.pwr.v and self.rly.v and (fault == "i2c_fail" or (fault == "i2c_once" and not self.i2c_fault_used)):
            self.i2c_fault_used = True
            raise OSError(5)                      # EIO, as a relay glitch on the I2C bus would give
        return 0 if (self.supply() and self.pwr.v) else 1


ARM = FakeArm()


class FakeI2C:
    def writeto(self, addr, data):
        if not ARM.supply():                      # the DACs sit on 3V3_P, unpowered without 12 V
            raise OSError(19)


class PulsePin:
    def __init__(self):
        self.v = 0

    def value(self, v=None):
        if v is None:
            return self.v
        self.v = v


def would_spark(session):
    """Does the simulated CDI fire on the run in progress?"""
    if not (session.armed and session.running and session.run_params):
        return False
    p = session.run_params
    kind = SCENARIO["cdi"]
    if kind == "pep":
        return not p.get("pattern") and p.get("order", "pos") == "pos" and p["pos_us"] and p["v_pos"] >= 2
    if kind == "digital":
        return bool(p.get("pattern"))
    return False


# ------------------------------------------------------------------ control page
SIM_HTML = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Fake tester</title><style>
body{font:16px system-ui,sans-serif;margin:16px;max-width:560px;background:#f6f6f4;color:#222}
h1{font-size:20px} label{display:flex;justify-content:space-between;align-items:center;margin:10px 0;gap:12px}
select{font-size:16px;padding:4px} #st{padding:12px;border-radius:10px;background:#fff;border:1px solid #ccc;margin-top:16px}
.spark{font-size:28px;font-weight:700} .yes{color:#c62828} .no{color:#777} small{color:#666}
</style></head><body><h1>SPARKBENCH fake tester</h1>
<p><small>Simulated hardware. Open the garage app on the phone at <b>http://%(ip)s:%(port)d</b>.</small></p>
%(selects)s
<div id="st">loading…</div>
<script>
function set(k,v){fetch('/sim/set?'+k+'='+v,{method:'POST'});}
async function poll(){try{const s=await (await fetch('/sim/state')).json();
document.getElementById('st').innerHTML=(s.spark?'<div class="spark yes">⚡ SPARKING</div>':'<div class="spark no">no spark</div>')+
'<p>CDI power: <b>'+(s.armed?'ON':'off')+'</b>'+(s.running?' · run: '+JSON.stringify(s.run_params):'')+'</p>'+
(s.last_disarm?'<p>last switch-off: '+s.last_disarm+'</p>':'');}catch(e){}}
setInterval(poll,500);poll();
</script></body></html>"""

LABELS = {"j6": "Coil on J6", "j7": "Pickup on J7", "supply": "12 V supply", "cdi": "CDI on J3/J5", "arm_fault": "Arming fault"}


def sim_page(ip, port):
    rows = []
    for key, opts in CHOICES.items():
        o = "".join('<option%s>%s</option>' % (" selected" if v == SCENARIO[key] else "", v) for v in opts)
        rows.append('<label>%s <select onchange="set(\'%s\',this.value)">%s</select></label>' % (LABELS[key], key, o))
    return SIM_HTML % {"ip": ip, "port": port, "selects": "\n".join(rows)}


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


# ------------------------------------------------------------------ build and run
def build(port):
    pickup._ticks_us = vclock
    pickup.SETTLE_MS = 2
    cal = os.path.join(tempfile.gettempdir(), "sparkbench_fake_cal.json")
    meter = ResistanceMeter(FakeR2Ads(), FakePin, cal_path=cal, expanders=EXPANDERS, input_off=None)
    pu_adc = FakePU()
    dac = FakePUDac()
    pu = pickup.PickupInput(EXPANDERS, pu_adc, dac, FakeCmp(pu_adc, dac, 0), FakeCmp(pu_adc, dac, 1))
    pu.safe()
    a = arm.Arm(ARM.pwr, ARM.rly, ARM.sense_pin, lambda: EXPANDERS[MID_SENSE[0]].read(MID_SENSE[1], MID_SENSE[2]))
    tg = trigger.TriggerGenerator(FakeI2C(), EXPANDERS, PulsePin(), PulsePin(), a)

    def readback():
        return {"v_out": 0.0, "v_amp_pos": round(tg.v_pos, 2), "v_amp_neg": round(-tg.v_neg, 2), "v_armed": 12.1}

    session = cdi.CdiSession(a, tg, readback)
    srv = app.build(meter, {"mode": "fake", "ip": lan_ip()}, pu, session, os.path.join(SRC, "www"), pickup_selftest_at_boot=True)

    @srv.route("GET", "/sim")
    async def sim(q, body):
        return 200, sim_page(lan_ip(), port)

    @srv.route("POST", "/sim/set")
    async def sim_set(q, body):
        for k, v in q.items():
            if k in CHOICES and v in CHOICES[k]:
                SCENARIO[k] = v
                if k == "arm_fault":
                    ARM.i2c_fault_used = False
        return 200, {"ok": True, "scenario": SCENARIO}

    @srv.route("GET", "/sim/state")
    async def sim_state(q, body):
        return 200, {"ok": True, "scenario": SCENARIO, "armed": session.armed, "running": session.running,
                     "run_params": session.run_params if session.running else None,
                     "last_disarm": session.last_disarm, "spark": would_spark(session)}

    return srv, session


async def main(port):
    srv, session = build(port)
    await srv.serve("0.0.0.0", port)
    asyncio.create_task(session.supervise())
    ip = lan_ip()
    print("SPARKBENCH fake tester (fw %s, simulated hardware)" % app.FW_VERSION)
    print("  garage app:    http://%s:%d   (phone on the same Wi-Fi as this laptop)" % (ip, port))
    print("  control page:  http://%s:%d/sim" % (ip, port))
    print("  Ctrl+C to stop")
    while True:
        await asyncio.sleep(3600)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=8080)
    args = ap.parse_args()
    try:
        asyncio.run(main(args.port))
    except KeyboardInterrupt:
        pass
