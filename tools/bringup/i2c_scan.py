# Bring-up: I2C scan on the logic side. Run with:
#   mpremote connect /dev/ttyACM0 run tools/bringup/i2c_scan.py
# Stage 2 expected: ['0x20', '0x21', '0x48']
from machine import I2C, Pin

i = I2C(0, sda=Pin(4), scl=Pin(5))
print([hex(a) for a in i.scan()])
