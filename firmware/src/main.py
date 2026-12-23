# Boot entry point (runs automatically on the Pico W).
import asyncio
from machine import ADC, I2C, Pin, SPI

import app
import net
import tgmath
import wdog
from ads1115 import ADS1115
from arm import Arm
from cdi import CdiSession
from hw_pins import (ADS_R2_ADDR, ADS_TG_ADDR, ARM_PWR_EN, ARM_RLY_EN, ARM_SENSE, EXP1_ADDR, EXP2_ADDR, EXP_RESET,
                     I2C_ID, I2C_SCL, I2C_SDA, MID_SENSE, PU_ADC, PU_DAC_CS, PU_NEG, PU_POS, SPI_ID, SPI_MOSI, SPI_SCK,
                     STATUS_LED, TG_ADS, TG_PULSE_A, TG_PULSE_B)
from mcp23017 import MCP23017
from mcp4822 import MCP4822
from pickup import PickupInput
from resistance import ResistanceMeter
from trigger import TriggerGenerator

WEB_DIR = "www"             # the web app (firmware/src/www), served at /


async def main():
    led = Pin(STATUS_LED, Pin.OUT)
    # arm stage outputs low before anything else (the pull-downs hold them off too)
    pwr = Pin(ARM_PWR_EN, Pin.OUT, value=0)
    rly = Pin(ARM_RLY_EN, Pin.OUT, value=0)
    Pin(EXP_RESET, Pin.OUT, value=1)            # expanders out of reset (R303 pulls it up as well)
    i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
    expanders = {"EXP1": MCP23017(i2c, EXP1_ADDR), "EXP2": MCP23017(i2c, EXP2_ADDR)}
    meter = ResistanceMeter(ADS1115(i2c, ADS_R2_ADDR), Pin, expanders=expanders)
    spi = SPI(SPI_ID, baudrate=1000000, polarity=0, phase=0, sck=Pin(SPI_SCK), mosi=Pin(SPI_MOSI))
    pickup = PickupInput(expanders, ADC(PU_ADC), MCP4822(spi, Pin(PU_DAC_CS, Pin.OUT, value=1)),
                         Pin(PU_POS, Pin.IN), Pin(PU_NEG, Pin.IN))
    pickup.safe()                               # highest range, loads off, test drive high-Z

    arm = Arm(pwr, rly, Pin(ARM_SENSE, Pin.IN), lambda: expanders[MID_SENSE[0]].read(MID_SENSE[1], MID_SENSE[2]),
              wdog.feed)
    tg = TriggerGenerator(i2c, expanders, Pin(TG_PULSE_A, Pin.OUT, value=0), Pin(TG_PULSE_B, Pin.OUT, value=0), arm)
    ads_tg = ADS1115(i2c, ADS_TG_ADDR)

    def readback():                             # JM2 on the 12 V side: only powered while 12 V is present
        raw = {k: ads_tg.read_volts(ch) for k, ch in TG_ADS.items()}
        sig = tgmath.readback(raw["v_out"], raw["v_amp_pos"], raw["v_amp_neg"], raw["v_armed"])
        return {k: round(v, 2) for k, v in sig.items()}

    cdi = CdiSession(arm, tg, readback, wdog.start, wdog.feed)

    mode, ip = await net.connect(led)
    srv = app.build(meter, {"mode": mode, "ip": ip}, pickup, cdi, WEB_DIR, pickup_selftest_at_boot=True)
    await srv.serve(port=80)
    asyncio.create_task(cdi.supervise())
    led.on()
    print("Coil Tester fw %s ready: http://%s/" % (app.FW_VERSION, ip))
    while True:
        await asyncio.sleep(3600)


try:
    asyncio.run(main())
finally:
    asyncio.new_event_loop()
