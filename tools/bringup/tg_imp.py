# Stage 6: source impedances PR5 / PR6 / PR7. Put a 1 kohm resistor across J5.1 (OUT) and J5.3 (GND_P).
# Pulse A on, DAC_P 1.0 V (V_AMP+ about 3.0 V). The meter on J5.1 / J5.3 reads about 3.0 x 1000 / (1000 + Rsrc + mux Ron):
#   100 ohm: about 2.6 to 2.7 V  |  470 ohm: about 2.0 V  |  2.2 kohm: about 0.9 V (a little lower: mux Ron, about 100 ohm)
#   mpremote connect /dev/ttyACM0 run tools/bringup/tg_imp.py
import time
from machine import I2C, Pin

from hw_pins import (EXP1_ADDR, EXP2_ADDR, EXP_RESET, I2C_ID, I2C_SCL, I2C_SDA, TG_ARM_PWR_EN, TG_ARM_RLY_EN,
                     TG_DAC_N_ADDR, TG_DAC_P_ADDR, TG_DAC_VDD, TG_EN, TG_IMP, TG_PULSE_A)
from mcp23017 import MCP23017

HOLD_S = 20
pwr = Pin(TG_ARM_PWR_EN, Pin.OUT, value=0)
rly = Pin(TG_ARM_RLY_EN, Pin.OUT, value=0)
pa = Pin(TG_PULSE_A, Pin.OUT, value=0)
Pin(EXP_RESET, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
exps = {"EXP1": MCP23017(i2c, EXP1_ADDR), "EXP2": MCP23017(i2c, EXP2_ADDR)}


def dac(addr, volts):
    code = max(0, min(4095, int(volts / TG_DAC_VDD * 4095 + 0.5)))
    i2c.writeto(addr, bytes([(code >> 8) & 0x0F, code & 0xFF]))


def exp_write(pin, value):
    name, port, bit = pin
    exps[name].write(port, bit, value)


try:
    dac(TG_DAC_P_ADDR, 1.0)
    dac(TG_DAC_N_ADDR, 1.0)
    rly.value(1)
    time.sleep(1)
    pwr.value(1)
    time.sleep(1)
    exp_write(TG_EN, 1)
    pa.value(1)
    for name in ("100", "470", "2k2"):
        for other in TG_IMP:
            exp_write(TG_IMP[other], 1 if other == name else 0)
        print("source impedance", name, "ohm selected: read J5.1 now,", HOLD_S, "s")
        time.sleep(HOLD_S)
finally:
    pa.value(0)
    for pin in list(TG_IMP.values()) + [TG_EN]:
        exp_write(pin, 0)
    try:
        dac(TG_DAC_P_ADDR, 0)
        dac(TG_DAC_N_ADDR, 0)
    except OSError:
        pass
    pwr.value(0)
    time.sleep(0.2)
    rly.value(0)
    print("disarmed, all outputs off")
