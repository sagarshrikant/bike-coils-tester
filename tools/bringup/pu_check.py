# Stage 4: CH-PU first checks. J7 must be OPEN (nothing connected). Run with:
#   mpremote connect /dev/ttyACM0 fs cp -r firmware/src/. :       (after a firmware change)
#   mpremote connect /dev/ttyACM0 run tools/bringup/pu_check.py
# Expected: every range passes (step within +-10 %), both comparators toggle, v_bias about 1.65 V.
from machine import ADC, I2C, Pin, SPI

from hw_pins import (EXP1_ADDR, EXP2_ADDR, EXP_RESET, I2C_ID, I2C_SCL, I2C_SDA, PU_ADC, PU_DAC_CS,
                     PU_NEG, PU_POS, SPI_ID, SPI_MOSI, SPI_SCK)
from mcp23017 import MCP23017
from mcp4822 import MCP4822
from pickup import PickupInput

Pin(EXP_RESET, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
expanders = {"EXP1": MCP23017(i2c, EXP1_ADDR), "EXP2": MCP23017(i2c, EXP2_ADDR)}
spi = SPI(SPI_ID, baudrate=1000000, polarity=0, phase=0, sck=Pin(SPI_SCK), mosi=Pin(SPI_MOSI))
dac = MCP4822(spi, Pin(PU_DAC_CS, Pin.OUT, value=1))
pu = PickupInput(expanders, ADC(PU_ADC), dac, Pin(PU_POS, Pin.IN), Pin(PU_NEG, Pin.IN))

print("V_BIAS measured at the ADC:", round(pu.calibrate_bias(), 4))
res = pu.self_test()
print("ok:", res["ok"], "v_bias:", res["v_bias"])
for name, r in res["results"].items():
    print(" range", name, r)
