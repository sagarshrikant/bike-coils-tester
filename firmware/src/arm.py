# Arm stage driver (docs/power-arm.md): arm and disarm in the documented order, weld check, sense lines.
# Pins are injected so the host tests can use fakes. Sense lines read low = live.
import time

SETTLE_MS = 100            # K1 operate time plus margin
WELD_MS = 50               # Q2 on time for the weld check
DISCHARGE_MS = 1000        # the bleed resistor empties 12V_ARMED in about this time

_sleep_ms = getattr(time, "sleep_ms", None) or (lambda ms: time.sleep(ms / 1000))


class ArmError(Exception):
    pass


class Arm:
    def __init__(self, pwr_pin, rly_pin, arm_sense_pin, mid_sense_read):
        """pwr_pin/rly_pin: output pins (PWR_EN, RLY_EN). arm_sense_pin: input pin (ARM_SENSE, low = live).
        mid_sense_read: function returning the MID_SENSE level (0 = live)."""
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
        s = self.sense()
        if s["mid_live"] or s["armed_live"]:
            raise ArmError("sense lines are live before arming (Q2 shorted?)")
        self.weld_check()
        self._rly.value(1)                    # K1 first: nothing is live yet because Q2 is open
        _sleep_ms(SETTLE_MS)
        self._pwr.value(1)                    # then Q2
        _sleep_ms(SETTLE_MS)
        s = self.sense()
        if not (s["mid_live"] and s["armed_live"]):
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
