# P2: open / short / intermittent. Golden (or any) pickup coil on J6 (DUT + -), the lead and connector are flexed by hand
# for DURATION_S seconds while CH-R2 reads the resistance over and over. Prints every reading that is not ok or that
# moves more than 1 % from the first readings, and a summary (pass: no events, spread below 2 %).
#   mpremote connect /dev/ttyACM0 run tools/bringup/p2_flex.py
import asyncio
import time
from machine import I2C, Pin

from ads1115 import ADS1115
from hw_pins import ADS_R2_ADDR, EXP_RESET, I2C_ID, I2C_SCL, I2C_SDA
from flexstats import flex_summary
from resistance import ResistanceMeter

DURATION_S = 40
LEAD_IN_S = 5          # time to get ready before the logging starts

Pin(EXP_RESET, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
meter = ResistanceMeter(ADS1115(i2c, ADS_R2_ADDR), Pin)


async def main():
    print("logging starts in", LEAD_IN_S, "s; then flex the lead and the connector for", DURATION_S, "s")
    await asyncio.sleep(LEAD_IN_S)
    readings = []
    baseline = None
    t_end = time.ticks_add(time.ticks_ms(), DURATION_S * 1000)
    while time.ticks_diff(t_end, time.ticks_ms()) > 0:
        r = await meter.measure("auto")
        readings.append((r["status"], r["ohms"]))
        if baseline is None and len(readings) == 3 and all(s == "ok" for s, _ in readings):
            baseline = sorted(o for _, o in readings)[1]
            print("baseline", baseline, "ohm, range", r["range"])
        odd = r["status"] != "ok" or (baseline and abs(r["ohms"] - baseline) / baseline > 0.01)
        if odd:
            print("  t=%d s" % (len(readings) // 7), r["status"], r["ohms"])
    print("summary:", flex_summary(readings))


asyncio.run(main())
