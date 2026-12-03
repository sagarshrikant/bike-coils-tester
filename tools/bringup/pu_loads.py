# Stage 4 / P6: switch the CDI-like load relays on one at a time so you can check them with a multimeter.
# DISCONNECT the pickup from J7 first. With the loads on, measure the resistance across J7 (IN+ to IN-):
#   PR1 on: about 1 kohm (R_L1). PR2 on: about 10 kohm (R_L2). Both slightly lower (the 200 kohm divider is in parallel).
#   mpremote connect /dev/ttyACM0 run tools/bringup/pu_loads.py
import time
from machine import I2C, Pin

from hw_pins import EXP1_ADDR, EXP_RESET, I2C_ID, I2C_SCL, I2C_SDA, PU_LOADS
from mcp23017 import MCP23017

HOLD_S = 40

Pin(EXP_RESET, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
ex = MCP23017(i2c, EXP1_ADDR)
for name in ("1k", "10k"):
    _, port, bit = PU_LOADS[name]
    ex.write(port, bit, 1)
    print("load", name, "ON for", HOLD_S, "s: measure across J7 now")
    time.sleep(HOLD_S)
    ex.write(port, bit, 0)
    ex.release(port, bit)
print("loads off")
