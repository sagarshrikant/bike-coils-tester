# Stage 2: EXP_RESET (GP20) test. Run with:
#   mpremote connect /dev/ttyACM0 run tools/bringup/exp_reset_test.py
# Expected print: 0x1 0xff 0x4  (A0 driven high, then all inputs again, then the pulled default)
from machine import I2C, Pin
import time

i = I2C(0, sda=Pin(4), scl=Pin(5))
r = Pin(20, Pin.OUT, value=1)

i.writeto_mem(0x20, 0x00, bytes([0x00]))  # IODIRA: port A all outputs
i.writeto_mem(0x20, 0x14, bytes([0x01]))  # OLATA: A0 high
a = i.readfrom_mem(0x20, 0x12, 1)[0]      # GPIOA

r.value(0)                                # pulse EXP_RESET low
time.sleep_ms(1)
r.value(1)
time.sleep_ms(1)

b = i.readfrom_mem(0x20, 0x00, 1)[0]      # IODIRA after reset
c = i.readfrom_mem(0x20, 0x12, 1)[0]      # GPIOA after reset
print(hex(a), hex(b), hex(c))
