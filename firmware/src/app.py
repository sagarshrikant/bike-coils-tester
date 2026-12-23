# HTTP API routes (/api/v1). Kept free of machine/network imports so it runs on the host in tests.
import time

import flexstats
import pumath
from httpd import Server

FW_VERSION = "0.3.9"

INDEX_HTML = """<!doctype html><meta name=viewport content="width=device-width">
<title>Coil Tester</title><body style="font-family:sans-serif;max-width:30em;margin:1em auto;padding:0 1em">
<h2>Coil Tester</h2><p id=i></p>
<button onclick="m('auto')">Measure resistance</button> <button onclick="z()">Zero leads</button>
<pre id=o style="font-size:1.4em"></pre>
<script>
const o=document.getElementById('o');
fetch('/api/v1/info').then(r=>r.json()).then(j=>i.textContent='fw '+j.fw_version+' · '+j.ip);
function m(r){o.textContent='...';fetch('/api/v1/resistance?range='+r).then(r=>r.json())
 .then(j=>o.textContent=j.ok?(j.status.toUpperCase()+'  '+(j.ohms??'')+' \\u03a9  ['+j.range+']'):j.error)}
function z(){fetch('/api/v1/calibrate/zero',{method:'POST'}).then(r=>r.json())
 .then(j=>o.textContent=j.ok?'lead '+j.lead_ohms+' \\u03a9 stored':j.error)}
</script>"""


def _ticks_ms():
    return time.ticks_ms() if hasattr(time, "ticks_ms") else int(time.time() * 1000)


FLEX_MAX_S = 120
FLEX_STEP_PCT = 1.0        # a reading more than this far from the baseline is reported as an event
FLEX_MAX_EVENTS = 50
CAPTURE_MAX_S = 30
LOG_MAX_S = 60
WAVE_POINTS = 400          # points sent to the app per capture (min / max per bucket, peaks kept)


async def run_flex(meter, seconds):
    """P2: repeated CH-R2 readings for 'seconds' while the lead is flexed. Returns the summary, the baseline
    and every reading that is not ok or moves more than FLEX_STEP_PCT from the baseline (time in ms)."""
    readings, events = [], []
    baseline = None
    t0 = _ticks_ms()
    while _ticks_ms() - t0 < seconds * 1000:
        r = await meter.measure("auto")
        readings.append((r["status"], r["ohms"]))
        if baseline is None and len(readings) == 3 and all(st == "ok" for st, _ in readings):
            baseline = sorted(o for _, o in readings)[1]
        odd = r["status"] != "ok" or (baseline and abs(r["ohms"] - baseline) / baseline * 100 > FLEX_STEP_PCT)
        if odd and len(events) < FLEX_MAX_EVENTS:
            events.append({"t_ms": _ticks_ms() - t0, "status": r["status"], "ohms": r["ohms"]})
    out = flexstats.flex_summary(readings)
    out["good"] = out.pop("ok")                 # number of ok readings; "ok" is the HTTP success flag
    for k in ("min", "max", "mean"):
        if out[k] is not None:
            out[k] = round(out[k], 2)
    for k in ("spread_pct", "max_jump_pct"):
        if out[k] is not None:
            out[k] = round(out[k], 3)
    out.update({"ok": True, "seconds": seconds, "baseline_ohms": baseline, "events": events})
    return out


def _r(x, nd):
    return None if x is None else round(x, nd)


def build(meter, net_info, pickup=None, cdi=None, static_dir=None, pickup_selftest_at_boot=False):
    """meter: ResistanceMeter; net_info: dict with 'mode' and 'ip'; pickup: PickupInput (CH-PU) or None;
    cdi: CdiSession (Stage 7 spark test) or None; static_dir: folder of the web app (www), None = small page.
    pickup_selftest_at_boot: run the CH-PU self-test now (J7 is normally empty at power-up), so the app need not ask."""
    srv = Server(static_dir)
    boot_ms = _ticks_ms()
    state = {"busy": None, "pickup_self_test": None}

    def busy_error():
        if cdi and cdi.armed:
            return 409, {"ok": False, "error": "busy: the CDI test is armed, disarm first"}
        return 409, {"ok": False, "error": "busy: %s is running" % state["busy"]}

    def blocked():
        return state["busy"] or (cdi and cdi.armed)

    if not static_dir:
        @srv.route("GET", "/")
        async def index(q, body):
            return 200, INDEX_HTML

    @srv.route("GET", "/api/v1/info")
    async def info(q, body):
        return 200, {
            "ok": True,
            "device": "bike-coils-tester",
            "fw_version": FW_VERSION,
            "ip": net_info.get("ip"),
            "mode": net_info.get("mode"),
            "uptime_s": (_ticks_ms() - boot_ms) // 1000,
            "lead_ohms": round(meter.lead_ohms, 3),
            "features": ["resistance", "flex"] + (["pickup"] if pickup else []) + (["cdi"] if cdi else []),
            "pickup_ready": state["pickup_self_test"],
        }

    @srv.route("GET", "/api/v1/resistance")
    async def resistance(q, body):
        if blocked():
            return busy_error()
        return 200, await meter.measure(q.get("range", "auto"))

    @srv.route("POST", "/api/v1/resistance/flex")
    async def flex(q, body):
        seconds = int(q.get("seconds", "40"))
        if not 1 <= seconds <= FLEX_MAX_S:
            raise ValueError("seconds must be 1 to %d" % FLEX_MAX_S)
        if blocked():
            return busy_error()
        state["busy"] = "flex test"
        try:
            return 200, await run_flex(meter, seconds)
        finally:
            state["busy"] = None

    if pickup:
        @srv.route("POST", "/api/v1/pickup/selftest")
        async def pu_selftest(q, body):
            if blocked():
                return busy_error()
            state["busy"] = "pickup self-test"
            try:
                res = pickup.self_test()
            finally:
                state["busy"] = None
            state["pickup_self_test"] = res["ok"]
            res["pass"] = res.pop("ok")
            res["ok"] = True
            return 200, res

        @srv.route("POST", "/api/v1/pickup/capture")
        async def pu_capture(q, body):
            rng = q.get("range", "100")
            load = q.get("load", "none")
            timeout_s = int(q.get("timeout_s", "15"))
            if load not in ("none", "1k", "10k"):
                raise ValueError("load must be none, 1k or 10k")
            if not 1 <= timeout_s <= CAPTURE_MAX_S:
                raise ValueError("timeout_s must be 1 to %d" % CAPTURE_MAX_S)
            if blocked():
                return busy_error()
            state["busy"] = "pickup capture"
            try:
                pickup.set_range(rng)
                if load != "none":
                    pickup.set_load(load, True)
                res = pickup.capture_pulse(n=2000, trigger_v=0.015, timeout_ms=timeout_s * 1000, keep_samples=True)
            finally:
                for name in ("1k", "10k"):
                    pickup.set_load(name, False)
                state["busy"] = None
            times, v = res.pop("times_us", []), res.pop("v_in", [])
            t_out, v_out = pumath.decimate_minmax(times, v, WAVE_POINTS)
            for k in ("pos_peak", "neg_peak"):
                if k in res:
                    res[k] = _r(res[k], 3)
            res.update({"ok": True, "load": load, "self_tested": state["pickup_self_test"],
                        "wave": {"t_us": list(t_out), "v": [round(x, 3) for x in v_out]}})
            return 200, res

        @srv.route("POST", "/api/v1/pickup/log")
        async def pu_log(q, body):
            rng = q.get("range", "20")
            seconds = int(q.get("seconds", "30"))
            thr_v = float(q.get("thr_v", "0.3"))
            if not 1 <= seconds <= LOG_MAX_S:
                raise ValueError("seconds must be 1 to %d" % LOG_MAX_S)
            if not 0.05 <= thr_v <= 20:
                raise ValueError("thr_v must be 0.05 to 20")
            if blocked():
                return busy_error()
            state["busy"] = "pickup log"
            try:
                pickup.set_range(rng)
                res = pickup.log_lobes(seconds, thr_v)
            finally:
                state["busy"] = None
            res["ok"] = True
            return 200, res

    @srv.route("POST", "/api/v1/calibrate/zero")
    async def zero(q, body):
        if blocked():
            return busy_error()
        lead = await meter.calibrate_zero()
        return 200, {"ok": True, "lead_ohms": round(lead, 3)}

    if cdi:
        def cdi_reply(s):
            s["ok"] = True
            return 200, s

        @srv.route("GET", "/api/v1/cdi/status")
        async def cdi_status(q, body):
            cdi.touch()                     # the app's poll is the dead-man signal
            return cdi_reply(cdi.status())

        @srv.route("POST", "/api/v1/cdi/arm")
        async def cdi_arm(q, body):
            if state["busy"]:
                return busy_error()
            try:
                return cdi_reply(cdi.arm())
            except Exception as e:      # ArmError: weld check or sense lines
                return 409, {"ok": False, "error": "arm failed: %s" % e}

        @srv.route("POST", "/api/v1/cdi/run")
        async def cdi_run(q, body):
            if not cdi.armed:
                return 409, {"ok": False, "error": "not armed"}
            if cdi.running:
                return 409, {"ok": False, "error": "a run is already going"}
            return cdi_reply(cdi.start_run(
                int(q.get("rpm", "600")), int(q.get("pos_us", "500")), int(q.get("gap_us", "200")),
                int(q.get("neg_us", "300")), float(q.get("v_pos", "2")), float(q.get("v_neg", "1")),
                q.get("source", "470"), int(q.get("seconds", "10")), q.get("order", "pos"),
                q.get("pattern") or None))

        @srv.route("POST", "/api/v1/cdi/stop")
        async def cdi_stop(q, body):
            return cdi_reply(await cdi.stop())

        @srv.route("POST", "/api/v1/cdi/disarm")
        async def cdi_disarm(q, body):
            return cdi_reply(await cdi.disarm())

    if pickup and pickup_selftest_at_boot:
        try:
            state["pickup_self_test"] = pickup.self_test()["ok"]
        except Exception as e:          # never stop the boot for it; the app runs it again
            print("pickup self-test at boot:", e)
    return srv
