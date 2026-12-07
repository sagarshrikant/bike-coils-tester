# RP2350 erratum E9: a GPIO left as an input with its input buffer on can float up to about 2.2 V and source tens to
# hundreds of microamps into a weak load (here: R_REF into the CH-R2 node). Turning the input buffer off for a pin
# that only has to be high-Z removes the leakage. Thin hardware wrapper; no-op on other chips.
import sys

import machine

_RP2350 = "RP2350" in sys.implementation._machine
PADS_BANK0 = 0x40038000    # RP2350 pad control, GPIO0 register at +4
IE = 1 << 6                # input enable


def input_off(gpio):
    if _RP2350:
        addr = PADS_BANK0 + 4 + 4 * gpio
        machine.mem32[addr] = machine.mem32[addr] & ~IE
