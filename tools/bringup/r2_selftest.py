# Stage 3: CH-R2 self-test with the photo-relays PR3 (510 ohm) and PR4 (47 kohm). J6 must be OPEN.
#   mpremote connect /dev/ttyACM0 fs cp -r firmware/src/. :       (once, after a firmware change)
#   mpremote connect /dev/ttyACM0 run tools/bringup/r2_selftest.py
# Expected: ok True, error_pct within +-3 for cal1 and cal2.
import asyncio
from machine import I2C, Pin

from ads1115 import ADS1115
from hw_pins import ADS_R2_ADDR, EXP1_ADDR, EXP2_ADDR, EXP_RESET, I2C_ID, I2C_SCL, I2C_SDA
from mcp23017 import MCP23017
from resistance import ResistanceMeter

Pin(EXP_RESET, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
expanders = {"EXP1": MCP23017(i2c, EXP1_ADDR), "EXP2": MCP23017(i2c, EXP2_ADDR)}
meter = ResistanceMeter(ADS1115(i2c, ADS_R2_ADDR), Pin, expanders=expanders)
print(asyncio.run(meter.self_test()))
