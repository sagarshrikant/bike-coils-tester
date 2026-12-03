# Stage 4 / P4: flick test with the golden pickup on J7 (pickup coils ONLY, never a CDI or an ignition coil).
#   mpremote connect /dev/ttyACM0 fs cp -r firmware/src/. :       (after a firmware change)
#   mpremote connect /dev/ttyACM0 run tools/bringup/pu_flick.py
# Starts on the +-100 V range. After "FLICK NOW" you have 15 s: pass a steel tab (a screwdriver tip) quickly
# past the pickup tip (a small magnet moved quickly past the coil gives a much bigger pulse). If nothing triggers or the pulse is small, the script steps to a more sensitive range
# and asks for another flick. Needs the self-test result (per-range gain), so J7 is read after the self-test.
from machine import ADC, I2C, Pin, SPI

from hw_pins import (EXP1_ADDR, EXP2_ADDR, EXP_RESET, I2C_ID, I2C_SCL, I2C_SDA, PU_ADC, PU_DAC_CS,
                     PU_NEG, PU_POS, SPI_ID, SPI_MOSI, SPI_SCK)
from mcp23017 import MCP23017
from mcp4822 import MCP4822
from pickup import AUTO_ORDER, PickupInput

Pin(EXP_RESET, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
expanders = {"EXP1": MCP23017(i2c, EXP1_ADDR), "EXP2": MCP23017(i2c, EXP2_ADDR)}
spi = SPI(SPI_ID, baudrate=1000000, polarity=0, phase=0, sck=Pin(SPI_SCK), mosi=Pin(SPI_MOSI))
dac = MCP4822(spi, Pin(PU_DAC_CS, Pin.OUT, value=1))
pu = PickupInput(expanders, ADC(PU_ADC), dac, Pin(PU_POS, Pin.IN), Pin(PU_NEG, Pin.IN))

# The gains come from the self-test with the pickup DISCONNECTED. Connect it afterwards.
print("Self-test with J7 open ...")
st = pu.self_test()
print("self-test ok:", st["ok"])
if not st["ok"]:
    raise SystemExit("self-test failed: leave J7 open and check the board")
input_ready = "Now connect the pickup to J7, then flick it within 15 s of the next message."
print(input_ready)
import time
time.sleep(20)

result = None
for rng in AUTO_ORDER:
    pu.set_range(rng)
    print("FLICK NOW (range +-%s V, 15 s)" % rng)
    result = pu.capture_pulse(n=2000, trigger_v=0.015, timeout_ms=15000, keep_samples=True)
    r = dict(result)
    times, v = r.pop("times_us", []), r.pop("v_in", [])
    print(r)
    if result.get("status") == "ok" and not result.get("advice"):
        break
    if result.get("advice") and "clipped" in result["advice"]:
        break
if result and "times_us" in result:
    n = len(result["times_us"])
    step = max(1, n // 60)
    print("t_us, volts at the terminals relative to rest (every %d samples):" % step)
    for i in range(0, n, step):
        print(result["times_us"][i], round(result["v_in"][i], 3))
pu.safe()
print("done, safe state")
