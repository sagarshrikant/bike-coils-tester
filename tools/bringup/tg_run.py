# Stage 6: trigger sequencer test with the real driver (arm.py, trigger.py). NOTHING connected to J5 except:
#   an LED (anode to J5.1 OUT, cathode to J5.3 GND_P) with a 1 kohm resistor in series, and/or a scope on J5.1.
# Steps: arm (weld check included), then run each profile for SECONDS, then disarm.
#   1) slow blink: 60 RPM (1 event per second), positive pulse 300 ms, 5 V  -> the LED blinks once a second
#   2) 6000 RPM (100 events per second), biphasic 500 us / 200 us gap / 300 us, +3 V and -1 V -> scope only
#   mpremote connect /dev/ttyACM0 run tools/bringup/tg_run.py
import asyncio
from machine import I2C, Pin

from arm import Arm, ArmError
from hw_pins import (ARM_PWR_EN, ARM_RLY_EN, ARM_SENSE, EXP1_ADDR, EXP2_ADDR, EXP_RESET, I2C_ID, I2C_SCL, I2C_SDA,
                     MID_SENSE, TG_PULSE_A, TG_PULSE_B)
from mcp23017 import MCP23017
from trigger import TriggerGenerator

SECONDS = 30
# (label, rpm, pos_us, gap_us, neg_us, v_pos, v_neg, source)
PROFILES = [
    # ("slow blink", 60, 300000, 0, 0, 5.0, 0.0, "100"),   # LED test, done 2026-12-05
    ("biphasic, scope", 6000, 500, 1000, 300, 3.0, 1.0, "100"),
]

Pin(EXP_RESET, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
exps = {"EXP1": MCP23017(i2c, EXP1_ADDR), "EXP2": MCP23017(i2c, EXP2_ADDR)}
mid_exp, mid_port, mid_bit = MID_SENSE[0], MID_SENSE[1], MID_SENSE[2]
a = Arm(Pin(ARM_PWR_EN, Pin.OUT, value=0), Pin(ARM_RLY_EN, Pin.OUT, value=0), Pin(ARM_SENSE, Pin.IN),
        lambda: exps[mid_exp].read(mid_port, mid_bit))
tg = TriggerGenerator(i2c, exps, Pin(TG_PULSE_A, Pin.OUT, value=0), Pin(TG_PULSE_B, Pin.OUT, value=0), a)


async def main():
    try:
        print("arming (weld check first) ...")
        print("armed:", a.arm())
        for label, rpm, pos, gap, neg, vp, vn, src in PROFILES:
            tg.set_amplitude(vp, vn)
            tg.set_source(src)
            tg.enable()
            print(label, ": rpm", rpm, "pos", pos, "gap", gap, "neg", neg, "us, +%.1f V / -%.1f V, source" % (vp, vn), src, "ohm,", SECONDS, "s")
            print("  result:", await tg.run(rpm, pos, gap, neg, seconds=SECONDS))
            tg.disable()
    except ArmError as e:
        print("ARM FAILED:", e)
    finally:
        tg.safe()
        print("disarmed, sense:", a.disarm())


asyncio.run(main())
