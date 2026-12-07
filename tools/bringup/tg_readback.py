# Stage 6: readbacks on the 12 V side ADS1115 (JM2, 0x49, behind the ADuM1250). 12 V supply on (limit 100 mA is enough),
# JP1 jumper on 2-3, NOTHING connected to J5. Pico on USB.
# Steps: I2C scan (expect 0x49 0x60 0x61 as well) | disarmed | armed, output enabled, idle | pulse A held | pulse B held.
# Each step prints the four ADS1115 inputs and what they mean (tgmath.readback). Meter on J5.1-J5.3 optional, to compare.
#   mpremote connect auto run tools/bringup/tg_readback.py
import time
from machine import I2C, Pin

from ads1115 import ADS1115
from arm import Arm, ArmError
from hw_pins import (ADS_TG_ADDR, ARM_PWR_EN, ARM_RLY_EN, ARM_SENSE, EXP1_ADDR, EXP2_ADDR, EXP_RESET, I2C_ID, I2C_SCL,
                     I2C_SDA, MID_SENSE, TG_ADS, TG_PULSE_A, TG_PULSE_B)
from mcp23017 import MCP23017
import tgmath
from trigger import TriggerGenerator

V_POS, V_NEG = 3.0, 1.0   # same levels as the meter check on 2026-12-05 (+2.98 V / -0.98 V at J5)
HOLD_S = 1.0

Pin(EXP_RESET, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
print("I2C scan:", [hex(a) for a in i2c.scan()], "(expect 0x20 0x21 0x48 0x49 0x60 0x61)")
exps = {"EXP1": MCP23017(i2c, EXP1_ADDR), "EXP2": MCP23017(i2c, EXP2_ADDR)}
ads = ADS1115(i2c, ADS_TG_ADDR)
pa = Pin(TG_PULSE_A, Pin.OUT, value=0)
pb = Pin(TG_PULSE_B, Pin.OUT, value=0)
a = Arm(Pin(ARM_PWR_EN, Pin.OUT, value=0), Pin(ARM_RLY_EN, Pin.OUT, value=0), Pin(ARM_SENSE, Pin.IN),
        lambda: exps[MID_SENSE[0]].read(MID_SENSE[1], MID_SENSE[2]))
tg = TriggerGenerator(i2c, exps, pa, pb, a)


def show(label, expect):
    raw = {k: ads.read_volts(ch) for k, ch in TG_ADS.items()}
    sig = tgmath.readback(raw["v_out"], raw["v_amp_pos"], raw["v_amp_neg"], raw["v_armed"])
    print(label)
    print("   AIN [V]:", " ".join("%s %.4f" % (k, v) for k, v in raw.items()))
    print("   signal :", " ".join("%s %+.2f V" % (k, v) for k, v in sig.items()), "  expect:", expect)


try:
    show("1) disarmed", "out about +1.2 (J5 open, OUT floats), amp_pos 0, amp_neg 0, armed 0")
    print("arming (weld check first) ...")
    print("armed:", a.arm())
    tg.set_amplitude(V_POS, V_NEG)
    tg.set_source("100")
    tg.enable()
    time.sleep(0.3)
    show("2) armed, enabled, no pulse", "out 0, amp_pos +%.1f, amp_neg -%.1f, armed about 12" % (V_POS, V_NEG))
    pa.value(1)
    time.sleep(HOLD_S)
    show("3) pulse A held", "out +%.1f" % V_POS)
    pa.value(0)
    time.sleep(0.1)
    pb.value(1)
    time.sleep(HOLD_S)
    show("4) pulse B held", "out -%.1f" % V_NEG)
    pb.value(0)
except ArmError as e:
    print("ARM FAILED:", e)
finally:
    pa.value(0)
    pb.value(0)
    tg.safe()
    print("disarmed, sense:", a.disarm())
