# Boot entry point (runs automatically on the Pico W).
import asyncio
from machine import ADC, I2C, Pin, SPI

import app
import net
from ads1115 import ADS1115
from hw_pins import (ADS_R2_ADDR, EXP1_ADDR, EXP2_ADDR, EXP_RESET, I2C_ID, I2C_SCL, I2C_SDA, PU_ADC, PU_DAC_CS,
                     PU_NEG, PU_POS, SPI_ID, SPI_MOSI, SPI_SCK, STATUS_LED)
from mcp23017 import MCP23017
from mcp4822 import MCP4822
from pickup import PickupInput
from resistance import ResistanceMeter


async def main():
    led = Pin(STATUS_LED, Pin.OUT)
    Pin(EXP_RESET, Pin.OUT, value=1)            # expanders out of reset (R303 pulls it up as well)
    i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
    expanders = {"EXP1": MCP23017(i2c, EXP1_ADDR), "EXP2": MCP23017(i2c, EXP2_ADDR)}
    meter = ResistanceMeter(ADS1115(i2c, ADS_R2_ADDR), Pin, expanders=expanders)
    spi = SPI(SPI_ID, baudrate=1000000, polarity=0, phase=0, sck=Pin(SPI_SCK), mosi=Pin(SPI_MOSI))
    pickup = PickupInput(expanders, ADC(PU_ADC), MCP4822(spi, Pin(PU_DAC_CS, Pin.OUT, value=1)),
                         Pin(PU_POS, Pin.IN), Pin(PU_NEG, Pin.IN))
    pickup.safe()                               # highest range, loads off, test drive high-Z
    mode, ip = await net.connect(led)
    srv = app.build(meter, {"mode": mode, "ip": ip}, pickup)
    await srv.serve(port=80)
    led.on()
    print("Coil Tester fw %s ready: http://%s/" % (app.FW_VERSION, ip))
    while True:
        await asyncio.sleep(3600)


try:
    asyncio.run(main())
finally:
    asyncio.new_event_loop()
