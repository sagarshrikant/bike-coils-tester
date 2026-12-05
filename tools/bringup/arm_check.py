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
HOLD_S = 20

pwr = Pin(PWR_EN, Pin.OUT, value=0)
rly = Pin(RLY_EN, Pin.OUT, value=0)
arm = Pin(ARM_SENSE, Pin.IN)
Pin(EXP_RESET, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
exp2 = MCP23017(i2c, EXP2_ADDR)


def state(label):
    mid = exp2.read("A", 5)
    print(label, "| MID_SENSE", "LIVE" if mid == 0 else "dead", "| ARM_SENSE", "LIVE" if arm.value() == 0 else "dead")


try:
    time.sleep(0.5)
    state("1 start (both outputs low)")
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
