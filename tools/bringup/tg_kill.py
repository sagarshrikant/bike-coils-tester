# Stage 6: SHUT DOWN kill relays PR8 / PR9 on J5.2. Nothing connected to J5 except the meter.
# Meter (DC volts) red on J5.2 (SHUT), black on J5.3 (GND_P).
#   KILL_GND (PR8, to GND_P through 100 ohm): expect 0 V
#   KILL_HI  (PR9, to 12V_ARMED through 1 kohm): expect about 12 V (the meter's input is 10 Mohm)
#   both off: floating, a random small voltage or 0 V
#   mpremote connect /dev/ttyACM0 run tools/bringup/tg_kill.py
import time
from machine import I2C, Pin

from hw_pins import EXP1_ADDR, EXP2_ADDR, EXP_RESET, I2C_ID, I2C_SCL, I2C_SDA, TG_ARM_PWR_EN, TG_ARM_RLY_EN, TG_KILL_GND, TG_KILL_HI
from mcp23017 import MCP23017

HOLD_S = 15
pwr = Pin(TG_ARM_PWR_EN, Pin.OUT, value=0)
rly = Pin(TG_ARM_RLY_EN, Pin.OUT, value=0)
Pin(EXP_RESET, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
exps = {"EXP1": MCP23017(i2c, EXP1_ADDR), "EXP2": MCP23017(i2c, EXP2_ADDR)}


def exp_write(pin, value):
    name, port, bit = pin
    exps[name].write(port, bit, value)


try:
    rly.value(1)
    time.sleep(1)
    pwr.value(1)
    time.sleep(1)
    print("both kill relays off: J5.2 floating,", HOLD_S, "s")
    time.sleep(HOLD_S)
    exp_write(TG_KILL_GND, 1)
    print("KILL_GND on (PR8): expect 0 V,", HOLD_S, "s")
    time.sleep(HOLD_S)
    exp_write(TG_KILL_GND, 0)
    time.sleep(0.5)
    exp_write(TG_KILL_HI, 1)
    print("KILL_HI on (PR9): expect about 12 V,", HOLD_S, "s")
    time.sleep(HOLD_S)
finally:
    exp_write(TG_KILL_GND, 0)
    exp_write(TG_KILL_HI, 0)
    pwr.value(0)
    time.sleep(0.2)
    rly.value(0)
    print("disarmed, all outputs off")
