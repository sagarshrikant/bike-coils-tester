# Stage 5: arm / disarm sequence. Supply 12.0 V, limit 100 mA (raise to 300 mA only if you see it needed).
# The four wires in J21 and J22 are IN (switch on, E-STOP closed). Pico on USB, supply on.
#   mpremote connect /dev/ttyACM0 run tools/bringup/arm_check.py
# Sense lines are low = live, high = dead (optocoupler outputs with pull-ups).
import time
from machine import I2C, Pin

from hw_pins import EXP2_ADDR, EXP_RESET, I2C_ID, I2C_SCL, I2C_SDA
from mcp23017 import MCP23017

PWR_EN = 22     # GP22: U101 -> Q2 (12V_MID)
RLY_EN = 0      # GP0:  U102 -> K1 coil
ARM_SENSE = 13  # GP13: U104, low = 12V_ARMED live
HOLD_S = 40
# MODE "idle": both outputs low, just hold (measure Q2 and K1 at rest)
# MODE "relay": only RLY_EN high (K1 closed, Q2 off), hold
# MODE "mid": only PWR_EN high (Q2 on, K1 open): powers 12V_MID only, ARMED stays dead
# MODE "weld": weld check: K1 open, Q2 on for 50 ms, then read MID_SENSE (must go live) and ARM_SENSE (must stay dead)
# MODE "full": the whole arm / disarm sequence
MODE = "weld"

pwr = Pin(PWR_EN, Pin.OUT, value=0)
rly = Pin(RLY_EN, Pin.OUT, value=0)
arm = Pin(ARM_SENSE, Pin.IN)
Pin(EXP_RESET, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
exp2 = MCP23017(i2c, EXP2_ADDR)

# MCP4725 DACs (U507 0x60 = V_AMP+, U508 0x61 = V_AMP-) power up at mid-scale; set both to 0 V before arming.
DAC_ZERO = False
if DAC_ZERO:
    print("I2C scan:", [hex(a) for a in i2c.scan()])
    for a in (0x60, 0x61):
        try:
            i2c.writeto(a, b"\x00\x00")
            print("DAC", hex(a), "set to 0")
        except OSError as e:
            print("DAC", hex(a), "no answer:", e)


def state(label):
    mid = exp2.read("A", 5)
    print(label, "| MID_SENSE", "LIVE" if mid == 0 else "dead", "| ARM_SENSE", "LIVE" if arm.value() == 0 else "dead")


try:
    time.sleep(0.5)
    state("1 start (both outputs low)")
    if MODE == "idle":
        print("IDLE: both outputs low. Measure for", HOLD_S, "s")
        time.sleep(HOLD_S)
    elif MODE == "weld":
        pwr.value(1)
        time.sleep_ms(50)
        mid = exp2.read("A", 5)
        armed = arm.value()
        pwr.value(0)
        print("WELD CHECK (K1 open, Q2 on 50 ms): MID_SENSE", "LIVE" if mid == 0 else "dead", "(must be LIVE) | ARM_SENSE", "LIVE" if armed == 0 else "dead", "(must be dead)")
        print("PASS" if (mid == 0 and armed == 1) else "FAIL: K1 may be welded or Q2/U103/U104 faulty")
    elif MODE == "mid":
        pwr.value(1)
        time.sleep(1)
        state("2 PWR_EN high only (Q2 on, K1 open)")
        print("MID ONLY: measure for", HOLD_S, "s")
        time.sleep(HOLD_S)
    elif MODE == "relay":
        rly.value(1)
        time.sleep(1)
        state("2 RLY_EN high only (K1 closed, Q2 should be off)")
        print("RELAY ONLY: measure for", HOLD_S, "s")
        time.sleep(HOLD_S)
    else:
        rly.value(1)
        time.sleep(1)
        state("2 RLY_EN high (K1 clicked, rail still dead)")
        print("3 PWR_EN high: MID and ARMED go live, LED102 red on. Measure for", HOLD_S, "s")
        pwr.value(1)
        time.sleep(1)
        state("3 armed")
        time.sleep(HOLD_S)
        pwr.value(0)
        time.sleep(0.2)
        rly.value(0)
        time.sleep(1)
        state("4 disarmed (PWR_EN low first, then RLY_EN)")
finally:
    pwr.value(0)
    rly.value(0)
    print("both outputs low")
