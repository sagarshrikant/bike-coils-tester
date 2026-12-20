# Arm stage driver (docs/power-arm.md): arm and disarm in the documented order, weld check, sense lines.
# Pins are injected so the host tests can use fakes. Sense lines read low = live.
import time

SETTLE_MS = 100            # K1 operate time plus margin
RISE_MS = 2000             # a CDI on J3 has input capacitors: 12V_ARMED can take this long to come up (supply limit)
RESIDUAL_MS = 6000         # after a disarm those capacitors keep 12V_ARMED up until R_BL (4.7 kOhm) drains them
POLL_MS = 20
WELD_MS = 50               # Q2 on time for the weld check
DISCHARGE_MS = 1000        # the bleed resistor empties 12V_ARMED in about this time

_sleep_ms = getattr(time, "sleep_ms", None) or (lambda ms: time.sleep(ms / 1000))


class ArmError(Exception):
    pass


class Arm:
    def __init__(self, pwr_pin, rly_pin, arm_sense_pin, mid_sense_read, feed=None):
        """pwr_pin/rly_pin: output pins (PWR_EN, RLY_EN). arm_sense_pin: input pin (ARM_SENSE, low = live).
        mid_sense_read: function returning the MID_SENSE level (0 = live). feed(): watchdog feed during waits."""
        self._feed = feed or (lambda: None)
        self._pwr = pwr_pin
        self._rly = rly_pin
        self._arm = arm_sense_pin
        self._mid = mid_sense_read
        self._pwr.value(0)
        self._rly.value(0)

    def sense(self):
        return {"mid_live": self._mid() == 0, "armed_live": self._arm.value() == 0}

    def is_armed(self):
        return self._arm.value() == 0

    def _wait(self, cond, ms):
        """Poll the sense lines until cond(sense) holds or ms have passed. Returns (sense, held)."""
        waited = 0
        while True:
            s = self.sense()
            if cond(s):
                return s, True
            if waited >= ms:
                return s, False
            self._feed()
            _sleep_ms(POLL_MS)
            waited += POLL_MS

    def weld_check(self):
        """K1 commanded open, Q2 on for 50 ms: MID_SENSE must go live, ARM_SENSE must stay dead."""
        self._rly.value(0)
        self._pwr.value(1)
        _sleep_ms(WELD_MS)
        s = self.sense()
        self._pwr.value(0)
        _sleep_ms(DISCHARGE_MS if s["armed_live"] else 5)
        if s["armed_live"]:
            raise ArmError("weld check: ARM_SENSE live with K1 open (K1 welded?)")
        if not s["mid_live"]:
            raise ArmError("weld check: MID_SENSE stayed dead with Q2 on (Q2, U103 or R114?)")
        return s

    def arm(self):
        s, dead = self._wait(lambda s: not s["mid_live"] and not s["armed_live"], RESIDUAL_MS)
        if not dead:
            if s["armed_live"] and not s["mid_live"]:
                raise ArmError("12V_ARMED still charged before arming (CDI capacitors): wait 10 s and try again")
            raise ArmError("sense lines are live before arming (Q2 shorted?)")
        self.weld_check()
        self._rly.value(1)                    # K1 first: nothing is live yet because Q2 is open
        _sleep_ms(SETTLE_MS)
        self._pwr.value(1)                    # then Q2
        s, live = self._wait(lambda s: s["mid_live"] and s["armed_live"], RISE_MS)
        if not live:
            self.disarm()
            raise ArmError("armed but the sense lines do not read live: %s" % s)
        return s

    def disarm(self):
        """Q2 first, then K1; returns the sense lines after the bleed time."""
        self._pwr.value(0)
        _sleep_ms(20)
        self._rly.value(0)
        _sleep_ms(DISCHARGE_MS)
        return self.sense()
