# Stage 6: CH-TG trigger generator, first output test. NOTHING connected to J5. JP1 jumper on pins 2-3.
# Meter (DC volts) red on J5.1 (OUT), black on J5.3 (GND_P). The script arms the board, then steps through:
#   idle (output enabled, no pulse): 0 V  |  pulse A on: +V_AMP+  |  pulse B on: -V_AMP-  |  disabled again: 0 V
#   mpremote connect /dev/ttyACM0 run tools/bringup/tg_check.py
import time
from machine import I2C, Pin

from hw_pins import (EXP1_ADDR, EXP2_ADDR, EXP_RESET, I2C_ID, I2C_SCL, I2C_SDA, TG_ARM_PWR_EN, TG_ARM_RLY_EN,
                     TG_DAC_N_ADDR, TG_DAC_P_ADDR, TG_DAC_VDD, TG_EN, TG_IMP, TG_PULSE_A, TG_PULSE_B)
from mcp23017 import MCP23017

V_AMP_POS = 3.0     # volts at OUT for pulse A (DAC_P = V_AMP+ / 3)
V_AMP_NEG = -1.0    # volts at OUT for pulse B (DAC_N = -V_AMP-)
IMPEDANCE = "100"   # source impedance, ohms (100, 470 or 2k2)
HOLD_S = 12

pwr = Pin(TG_ARM_PWR_EN, Pin.OUT, value=0)
rly = Pin(TG_ARM_RLY_EN, Pin.OUT, value=0)
pa = Pin(TG_PULSE_A, Pin.OUT, value=0)
pb = Pin(TG_PULSE_B, Pin.OUT, value=0)
Pin(EXP_RESET, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(I2C_SDA), scl=Pin(I2C_SCL), freq=400000)
exps = {"EXP1": MCP23017(i2c, EXP1_ADDR), "EXP2": MCP23017(i2c, EXP2_ADDR)}


def dac(addr, volts):
    code = max(0, min(4095, int(volts / TG_DAC_VDD * 4095 + 0.5)))
    i2c.writeto(addr, bytes([(code >> 8) & 0x0F, code & 0xFF]))      # MCP4725 fast mode, normal power
    return code


def exp_write(pin, value):
    name, port, bit = pin
    exps[name].write(port, bit, value)


try:
    print("DAC_P code", dac(TG_DAC_P_ADDR, V_AMP_POS / 3), "DAC_N code", dac(TG_DAC_N_ADDR, -V_AMP_NEG))
    rly.value(1)
    time.sleep(1)
    pwr.value(1)
    time.sleep(1)
    print("armed. select %s ohm source impedance, output enabled" % IMPEDANCE)
    exp_write(TG_IMP[IMPEDANCE], 1)
    exp_write(TG_EN, 1)
    print("A: idle (enabled, no pulse): expect 0 V,", HOLD_S, "s")
    time.sleep(HOLD_S)
    pa.value(1)
    print("B: pulse A on: expect about +%.1f V," % V_AMP_POS, HOLD_S, "s")
    time.sleep(HOLD_S)
    pa.value(0)
    time.sleep(0.5)
    pb.value(1)
    print("C: pulse B on: expect about %.1f V," % V_AMP_NEG, HOLD_S, "s")
    time.sleep(HOLD_S)
    pb.value(0)
    time.sleep(0.5)
    exp_write(TG_EN, 0)
    pa.value(1)
    print("D: output disabled, pulse A still on: expect 0 V (INH holds the mux open),", HOLD_S, "s")
    time.sleep(HOLD_S)
finally:
    pa.value(0)
    pb.value(0)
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
