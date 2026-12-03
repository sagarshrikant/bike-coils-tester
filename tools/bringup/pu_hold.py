# Stage 4 diagnostic: switch one CH-PU range on and HOLD it for 90 s so you can probe the board.
# Edit RANGE ("5", "20" or "100"), then:
#   mpremote connect /dev/ttyACM0 run tools/bringup/pu_hold.py
# The script ends in the safe state (highest range, loads off). J7 stays open.
import time
from machine import I2C, Pin

from hw_pins import EXP1_ADDR, EXP2_ADDR, EXP_RESET, I2C_ID, I2C_SCL, I2C_SDA, PU_RANGES
from mcp23017 import MCP23017

RANGE = "20"
HOLD_S = 90

Pin(EXP_RESET, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
ex = MCP23017(i2c, EXP1_ADDR)
for name, (_, port, bit, _) in PU_RANGES.items():
    ex.write(port, bit, 1 if name == RANGE else 0)
print("range", RANGE, "is ON for", HOLD_S, "s. Probe now.")
time.sleep(HOLD_S)
for name, (_, port, bit, _) in PU_RANGES.items():
    ex.release(port, bit)
print("released, safe state")
