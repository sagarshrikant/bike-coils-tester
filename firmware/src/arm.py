# Arm stage driver (docs/power-arm.md): arm and disarm in the documented order, weld check, sense lines.
# Pins are injected so the host tests can use fakes. Sense lines read low = live.
import time

SETTLE_MS = 100            # K1 operate time plus margin
RISE_MS = 2000             # a CDI on J3 has input capacitors: 12V_ARMED can take this long to come up (supply limit)
RESIDUAL_MS = 6000         # after a disarm those capacitors keep 12V_ARMED up until R_BL (4.7 kOhm) drains them
POLL_MS = 20
WELD_MS = 300              # longest wait for MID_SENSE in the weld check
WELD_HOLD_MS = 50          # then Q2 stays on this long before ARM_SENSE is judged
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

    def _mid_read(self):
        for i in range(3):                 # MID_SENSE is on the I2C expander: retry a glitch (relay switching)
            try:
                return self._mid()
            except OSError:
                if i == 2:
                    raise
                _sleep_ms(2)

    def sense(self):
        return {"mid_live": self._mid_read() == 0, "armed_live": self._arm.value() == 0}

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
        """K1 commanded open, Q2 on until MID_SENSE reads live (at most WELD_MS): ARM_SENSE must stay dead."""
        self._rly.value(0)
        self._pwr.value(1)
        try:
            s, _ = self._wait(lambda s: s["mid_live"] or s["armed_live"], WELD_MS)
            if s["mid_live"] and not s["armed_live"]:
                _sleep_ms(WELD_HOLD_MS)       # a welded K1 into a CDI rail rises slower than MID: look again
                s = self.sense()
        finally:
            self._pwr.value(0)
        _sleep_ms(DISCHARGE_MS if s["armed_live"] else 5)
        if s["armed_live"]:
            raise ArmError("weld check: ARM_SENSE live with K1 open (K1 welded?)")
        if not s["mid_live"]:
            raise ArmError("weld check: MID_SENSE stayed dead with Q2 on (Q2, U103 or R114?)")
        return s

    def arm(self):
        """Weld check, then K1 and Q2. On any failure, including an I2C error, both are switched off again."""
        try:
            return self._arm_steps()
        except Exception as e:
            self._pwr.value(0)
            _sleep_ms(20)
            self._rly.value(0)
            if isinstance(e, OSError):
                raise ArmError("I2C error while arming (MID_SENSE): %s" % e)
            raise

    def _arm_steps(self):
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
            raise ArmError("armed but the sense lines do not read live: %s" % s)
        return s

    def disarm(self):
        """Q2 first, then K1; returns the sense lines after the bleed time."""
        self._pwr.value(0)
        _sleep_ms(20)
        self._rly.value(0)
        _sleep_ms(DISCHARGE_MS)
        return self.sense()
