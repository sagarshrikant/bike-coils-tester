# MCP4822 dual 12-bit DAC (SPI, internal 2.048 V reference). SPI and CS are injected.
# Channel A = VOUTA (pin 8, VTHP on the board), channel B = VOUTB (pin 6, VTHN).
# Gain 1x: 0 to 2.048 V in 0.5 mV steps. LDAC is tied to ground on the board: outputs update at once.
VREF = 2.048
FULL = 4096


def code_for_volts(volts):
    """12-bit code for an output voltage at gain 1x (clipped to 0..4095)."""
    code = int(round(volts / VREF * FULL))
    return max(0, min(FULL - 1, code))


def command(channel, code):
    """16-bit command word: A/B, gain 1x (GA'=1), output active (SHDN'=1), 12-bit data."""
    if channel not in (0, 1):
        raise ValueError("channel must be 0 (A) or 1 (B)")
    return (channel << 15) | (1 << 13) | (1 << 12) | (code & 0x0FFF)


class MCP4822:
    def __init__(self, spi, cs):
        self._spi = spi
        self._cs = cs
        self._cs.value(1)

    def write_code(self, channel, code):
        w = command(channel, code)
        self._cs.value(0)
        try:
            self._spi.write(bytes([w >> 8, w & 0xFF]))
        finally:
            self._cs.value(1)

    def write_volts(self, channel, volts):
        self.write_code(channel, code_for_volts(volts))
