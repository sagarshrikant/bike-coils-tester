# Stage 3: first look at CH-R2 on the PCB. The firmware must be on the Pico first:
#   mpremote connect /dev/ttyACM0 fs cp -r firmware/src/. :
#   mpremote connect /dev/ttyACM0 run tools/bringup/r2_check.py
# J6 open: expect status "open" (auto-range ends on 10k). With a known resistor on J6, ohms within a few %.
import asyncio
from machine import I2C, Pin

from ads1115 import ADS1115
from hw_pins import ADS_R2_ADDR, EXP_RESET, I2C_ID, I2C_SCL, I2C_SDA
from resistance import ResistanceMeter

Pin(EXP_RESET, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
ads = ADS1115(i2c, ADS_R2_ADDR)
print("ADS1115 AIN0..AIN3 at rest [V]:", [round(ads.read_volts(c), 4) for c in range(4)])

meter = ResistanceMeter(ads, Pin)
for rng in ("1k", "10k", "auto"):
    print(rng, asyncio.run(meter.measure(rng)))
