# MCP23017 16-bit I2C I/O expander driver. The I2C object is injected (machine.I2C or a fake).
# Port A = 0, port B = 1. After reset every line is an input; the board's pull resistors set the
# safe defaults. write() makes the line an output, release() makes it an input again.
IODIR = 0x00   # port B = +1
GPIO = 0x12
OLAT = 0x14

_PORT = {"A": 0, "B": 1, 0: 0, 1: 1}


class MCP23017:
    def __init__(self, i2c, addr):
        self._i2c = i2c
        self.addr = addr
        # Shadow registers, synced from the chip so a running chip is not disturbed.
        self._iodir = [self._rd(IODIR), self._rd(IODIR + 1)]
        self._olat = [self._rd(OLAT), self._rd(OLAT + 1)]

    def _rd(self, reg):
        return self._i2c.readfrom_mem(self.addr, reg, 1)[0]

    def _wr(self, reg, val):
        self._i2c.writeto_mem(self.addr, reg, bytes([val]))

    def write(self, port, bit, value):
        """Drive one line. The latch is set first, then the pin becomes an output (no glitch)."""
        p = _PORT[port]
        mask = 1 << bit
        self._olat[p] = (self._olat[p] | mask) if value else (self._olat[p] & ~mask & 0xFF)
        self._wr(OLAT + p, self._olat[p])
        if self._iodir[p] & mask:
            self._iodir[p] &= ~mask & 0xFF
            self._wr(IODIR + p, self._iodir[p])

    def release(self, port, bit):
        """Back to an input (high-Z, the board's pull resistor decides the level)."""
        p = _PORT[port]
        self._iodir[p] |= 1 << bit
        self._wr(IODIR + p, self._iodir[p])

    def read(self, port, bit):
        p = _PORT[port]
        return (self._rd(GPIO + p) >> bit) & 1
