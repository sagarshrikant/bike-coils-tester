# Boot entry point (runs automatically on the Pico W).
import asyncio
from machine import I2C, Pin

import app
import net
from ads1115 import ADS1115
from hw_pins import ADS_R2_ADDR, EXP1_ADDR, EXP2_ADDR, EXP_RESET, I2C_ID, I2C_SCL, I2C_SDA, STATUS_LED
from mcp23017 import MCP23017
from resistance import ResistanceMeter


async def main():
    led = Pin(STATUS_LED, Pin.OUT)
    Pin(EXP_RESET, Pin.OUT, value=1)            # expanders out of reset (R303 pulls it up as well)
    i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
    expanders = {"EXP1": MCP23017(i2c, EXP1_ADDR), "EXP2": MCP23017(i2c, EXP2_ADDR)}
    meter = ResistanceMeter(ADS1115(i2c, ADS_R2_ADDR), Pin, expanders=expanders)
    mode, ip = await net.connect(led)
    srv = app.build(meter, {"mode": mode, "ip": ip})
    await srv.serve(port=80)
    led.on()
    print("Coil Tester fw %s ready: http://%s/" % (app.FW_VERSION, ip))
    while True:
        await asyncio.sleep(3600)


try:
    asyncio.run(main())
finally:
    asyncio.new_event_loop()
