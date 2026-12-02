# ADS1115 16-bit ADC driver (I2C, single-ended, single-shot). The I2C object is injected, so the
# host tests can use a fake. Works on MicroPython (machine.I2C) and CPython.
import time

REG_CONV = 0x00
REG_CONFIG = 0x01

# full-scale range (volts) -> PGA bits
PGA_BITS = {6.144: 0, 4.096: 1, 2.048: 2, 1.024: 3, 0.512: 4, 0.256: 5}
# samples per second -> DR bits
DR_BITS = {8: 0, 16: 1, 32: 2, 64: 3, 128: 4, 250: 5, 475: 6, 860: 7}

_sleep_us = getattr(time, "sleep_us", None) or (lambda us: time.sleep(us / 1e6))
_ticks_ms = getattr(time, "ticks_ms", None) or (lambda: int(time.monotonic() * 1000))
_ticks_diff = getattr(time, "ticks_diff", None) or (lambda a, b: a - b)


def config_word(channel, full_scale, sps):
    """Config register for one single-shot, single-ended conversion (comparator off)."""
    if channel not in (0, 1, 2, 3):
        raise ValueError("channel must be 0..3")
    if full_scale not in PGA_BITS:
        raise ValueError("full scale must be one of %s" % sorted(PGA_BITS))
    if sps not in DR_BITS:
        raise ValueError("sps must be one of %s" % sorted(DR_BITS))
    return (0x8000                       # OS = 1: start a conversion
            | ((0b100 + channel) << 12)  # MUX: AINx against GND
            | (PGA_BITS[full_scale] << 9)
            | 0x0100                     # MODE = 1: single-shot
            | (DR_BITS[sps] << 5)
            | 0x0003)                    # comparator disabled


class ADS1115:
    def __init__(self, i2c, addr=0x48, sps=860):
        self._i2c = i2c
        self.addr = addr
        self.sps = sps
        # conversion time plus margin, in ms
        self._timeout_ms = int(1000 / sps) + 20

    def read_raw(self, channel, full_scale=4.096):
        cfg = config_word(channel, full_scale, self.sps)
        self._i2c.writeto_mem(self.addr, REG_CONFIG, bytes([cfg >> 8, cfg & 0xFF]))
        t0 = _ticks_ms()
        while True:
            b = self._i2c.readfrom_mem(self.addr, REG_CONFIG, 2)
            if b[0] & 0x80:              # OS = 1: conversion finished
                break
            if _ticks_diff(_ticks_ms(), t0) > self._timeout_ms:
                raise OSError("ADS1115 conversion timeout")
            _sleep_us(200)
        b = self._i2c.readfrom_mem(self.addr, REG_CONV, 2)
        v = (b[0] << 8) | b[1]
        return v - 65536 if v & 0x8000 else v

    def read_volts(self, channel, full_scale=4.096):
        return self.read_raw(channel, full_scale) * full_scale / 32768.0
