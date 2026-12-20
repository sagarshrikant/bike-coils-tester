# CDI spark-test session for the web app: arm, run trigger profiles, stop, disarm (Stage 7, D33).
# Wraps Arm and TriggerGenerator. Safety on top of the hardware interlocks:
#  - dead-man: the app polls status; no poll for DEADMAN_S while armed -> disarm (phone lost, screen locked)
#  - idle limit: armed without a run for IDLE_S -> disarm
#  - the rail dropping (ARM switch off, E-STOP) -> disarm and report it
#  - the hardware watchdog is started on the first arming and fed by supervise()
import asyncio
import time

import tgmath

DEADMAN_S = 5
IDLE_S = 120
RUN_MAX_S = 30
SUPERVISE_MS = 500
DEFAULT_SOURCE = "470"        # close to a pickup coil's own resistance

_sleep_ms = getattr(asyncio, "sleep_ms", None) or (lambda ms: asyncio.sleep(ms / 1000))
_ticks_ms = getattr(time, "ticks_ms", None) or (lambda: int(time.monotonic() * 1000))
_ticks_diff = getattr(time, "ticks_diff", None) or (lambda a, b: a - b)


class CdiError(Exception):
    pass


class CdiSession:
    def __init__(self, arm, tg, readback=None, wdt_start=None, wdt_feed=None):
        """arm: Arm, tg: TriggerGenerator, readback(): dict of the JM2 readbacks or raises,
        wdt_start()/wdt_feed(): hardware watchdog hooks (None on the host)."""
        self._arm = arm
        self._tg = tg
        self._readback = readback
        self._wdt_start = wdt_start
        self._wdt_feed = wdt_feed
        self.armed = False
        self.last_seen = _ticks_ms()
        self.last_activity = _ticks_ms()
        self.task = None
        self.last_run = None
        self.last_disarm = None          # why the last disarm happened
        self.run_params = None
        self.run_id = 0                  # lets the app tell this run's result from an older one

    @property
    def running(self):
        return self.task is not None and not self.task.done()

    def touch(self):
        self.last_seen = _ticks_ms()

    def arm(self):
        if self.armed:
            return self.status()
        if self._wdt_start:
            self._wdt_start()
        self._tg.safe()
        self._arm.arm()                  # weld check, K1, Q2; raises ArmError
        self.armed = True
        self.last_disarm = None
        self.last_run = None
        self.touch()
        self.last_activity = _ticks_ms()
        return self.status()

    def start_run(self, rpm, pos_us, gap_us, neg_us, v_pos, v_neg, source=DEFAULT_SOURCE, seconds=10, order="pos",
                  pattern=None):
        """pattern: text like "p3500 g500 n3500" (tgmath.parse_pattern); when given it replaces pos/gap/neg/order."""
        if not self.armed:
            raise CdiError("not armed")
        if self.running:
            raise CdiError("a run is already going")
        if not 1 <= seconds <= RUN_MAX_S:
            raise ValueError("seconds must be 1 to %d" % RUN_MAX_S)
        segs = tgmath.parse_pattern(pattern) if pattern else None
        if segs:
            tgmath.check_pattern(rpm, segs)
        else:
            tgmath.check_profile(rpm, pos_us, gap_us, neg_us)
            tgmath.check_order(order)
        self._tg.set_amplitude(v_pos, v_neg)       # validates the amplitudes
        self._tg.set_source(source)
        self._tg.enable()
        self.run_params = {"rpm": rpm, "pos_us": pos_us, "gap_us": gap_us, "neg_us": neg_us,
                           "v_pos": v_pos, "v_neg": v_neg, "source": source, "seconds": seconds, "order": order, "pattern": pattern or None}
        self.last_run = None
        self.last_activity = _ticks_ms()
        self.run_id += 1
        self.task = asyncio.create_task(self._run(self.run_id, rpm, pos_us, gap_us, neg_us, seconds, order, segs))
        return self.status()

    async def _run(self, run_id, rpm, pos_us, gap_us, neg_us, seconds, order="pos", segs=None):
        try:
            res = await self._tg.run(rpm, pos_us, gap_us, neg_us, seconds=seconds, order=order, pattern=segs)
        except Exception as e:
            res = {"status": "error", "error": str(e)}
        finally:
            self._tg.disable()
            self.last_activity = _ticks_ms()
        res["id"] = run_id
        self.last_run = res

    async def stop(self):
        if self.running:
            self._tg.stop()
            await self.task
        return self.status()

    async def disarm(self, reason="user"):
        if self.running:
            self._tg.stop()
            await self.task
        self._tg.safe()
        self._arm.disarm()
        was = self.armed
        self.armed = False
        if was:
            self.last_disarm = reason
        return self.status()

    async def supervise_once(self):
        """One supervision step: feed the watchdog, apply the dead-man, idle and rail rules."""
        if self._wdt_feed:
            self._wdt_feed()
        if not self.armed:
            return
        now = _ticks_ms()
        if not self._arm.is_armed():
            await self.disarm("rail dropped: ARM switch off or E-STOP")
        elif _ticks_diff(now, self.last_seen) > DEADMAN_S * 1000:
            await self.disarm("app lost: no contact for %d s" % DEADMAN_S)
        elif not self.running and _ticks_diff(now, self.last_activity) > IDLE_S * 1000:
            await self.disarm("idle for %d s" % IDLE_S)

    async def supervise(self):
        while True:
            try:
                await self.supervise_once()
            except Exception as e:
                print("cdi supervise:", e)
            await _sleep_ms(SUPERVISE_MS)

    def status(self):
        s = {"armed": self.armed, "running": self.running, "run_id": self.run_id, "last_run": self.last_run,
             "last_disarm": self.last_disarm, "run_params": self.run_params if self.running else None,
             "sense": self._arm.sense()}
        if self.armed and not self.running and self._readback:
            try:                             # JM2 readbacks; skipped during a run (I2C would delay the pulses)
                s["readback"] = self._readback()
            except Exception as e:
                s["readback"] = {"error": str(e)}
        return s
