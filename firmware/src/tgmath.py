# CH-TG trigger generator math: DAC codes, amplitude limits, pulse timing. Pure, so the host tests can run it.
from hw_pins import TG_DAC_VDD, TG_IMP_OHMS, TG_SRC_EXTRA_OHMS, TG_V3P

GAIN_POS = 3.0               # V_AMP+ = 3 x DAC_P (TL072 stage A, R513 20k / R512 10k)
GAIN_NEG = 1.0               # V_AMP- = -1 x DAC_N (stage B, R515 = R514)
V_POS_MAX = 8.0              # mux supply is +9 V: keep the amplitude below it (ch-tg-trigger.md)
V_NEG_MAX = 3.3              # DAC_N full scale
MIN_WIDTH_US = 50            # shortest pulse: the edges take 10 to 20 us (scope, 2026-12-05)
MAX_DUTY = 0.8               # pulse train (positive + gap + negative) at most this part of the period
RPM_MIN = 1
RPM_MAX = 20000


def dac_code(volts, vdd=TG_DAC_VDD):
    """12-bit MCP4725 code for an output voltage (0 .. vdd)."""
    if volts < 0 or volts > vdd + 1e-9:
        raise ValueError("DAC voltage out of range")
    return min(4095, int(volts / vdd * 4096 + 0.5))


def amplitude_codes(v_pos, v_neg):
    """v_pos: volts of the positive pulse at OUT (0 .. 8), v_neg: size of the negative pulse (0 .. 3.3).
    Returns (code_p, code_n) for U507 and U508."""
    if v_pos < 0 or v_pos > V_POS_MAX:
        raise ValueError("positive amplitude must be 0 to %.1f V" % V_POS_MAX)
    if v_neg < 0 or v_neg > V_NEG_MAX:
        raise ValueError("negative amplitude must be 0 to %.1f V" % V_NEG_MAX)
    return dac_code(v_pos / GAIN_POS), dac_code(v_neg / GAIN_NEG)


def source_ohms(name):
    """Effective source impedance at OUT for a selected relay (nominal + mux and relay on-resistance)."""
    return TG_IMP_OHMS[name] + TG_SRC_EXTRA_OHMS


def period_us(rpm, pulses_per_rev=1):
    if rpm < RPM_MIN or rpm > RPM_MAX:
        raise ValueError("rpm must be %d to %d" % (RPM_MIN, RPM_MAX))
    if pulses_per_rev < 1:
        raise ValueError("pulses_per_rev must be 1 or more")
    return int(60000000 / (rpm * pulses_per_rev))


def check_profile(rpm, pos_us, gap_us, neg_us, pulses_per_rev=1):
    """Validate a pulse profile and return the period in microseconds.
    pos_us / neg_us = 0 leave that pulse out; at least one must be on. gap_us is only used when both are on."""
    for name, w in (("pos_us", pos_us), ("neg_us", neg_us)):
        if w != 0 and w < MIN_WIDTH_US:
            raise ValueError("%s must be 0 or at least %d us" % (name, MIN_WIDTH_US))
    if pos_us == 0 and neg_us == 0:
        raise ValueError("pos_us and neg_us cannot both be 0")
    if gap_us < 0:
        raise ValueError("gap_us must not be negative")
    period = period_us(rpm, pulses_per_rev)
    total = pos_us + neg_us + (gap_us if (pos_us and neg_us) else 0)
    if total > MAX_DUTY * period:
        raise ValueError("pulse train %d us is more than %d %% of the %d us period" % (total, int(MAX_DUTY * 100), period))
    return period


ORDERS = ("pos", "neg")       # which pulse comes first in a biphasic event


def check_order(order):
    if order not in ORDERS:
        raise ValueError("order must be pos or neg")


PATTERN_MAX = 16             # segments in one event


def parse_pattern(text):
    """A free pulse shape for one event, e.g. "p3500 g500 n3500 g500 p3500 g13000 n3500": p = positive pulse,
    n = negative pulse, g = 0 V, each followed by microseconds (comma or space separated). Returns [(kind, us)]."""
    segs = []
    for tok in text.replace(",", " ").split():
        kind, num = tok[0].lower(), tok[1:]
        if kind not in "png" or not num.isdigit():
            raise ValueError("pattern step %r: use p, n or g followed by microseconds" % tok)
        us = int(num)
        if us < (1 if kind == "g" else MIN_WIDTH_US):
            raise ValueError("pattern step %r is too short" % tok)
        segs.append((kind, us))
    if not segs or len(segs) > PATTERN_MAX:
        raise ValueError("pattern needs 1 to %d steps" % PATTERN_MAX)
    if all(k == "g" for k, _ in segs):
        raise ValueError("pattern has no pulse")
    return segs


def check_pattern(rpm, segs, pulses_per_rev=1):
    """Validate a parsed pattern against the period; returns the period in microseconds."""
    period = period_us(rpm, pulses_per_rev)
    total = sum(us for _, us in segs)
    if total > MAX_DUTY * period:
        raise ValueError("pattern %d us is more than %d %% of the %d us period" % (total, int(MAX_DUTY * 100), period))
    return period


def shape(pos_us, neg_us):
    if pos_us and neg_us:
        return "biphasic"
    return "positive" if pos_us else "negative"


# Readback dividers on the 12 V side ADS1115 (JM2), values from the PCB (ch-tg-trigger.md):
#   V_OUT_M:  R503 100k from OUT, R504 33k to GND_P, R505 56k to 3V3_P
#   V_AMPP_M: R506 68k from V_AMP+, R507 30k to GND_P
#   V_AMPN_M: R508 150k from V_AMP-, R509 100k to 3V3_P
#   V_ARM_M:  R510 100k from 12V_ARMED, R511 27k to GND_P
def readback(v_out_m, v_ampp_m, v_ampn_m, v_arm_m, v3=TG_V3P):
    """ADS1115 input volts -> the signals they measure, in volts (OUT, V_AMP+, V_AMP- (negative), 12V_ARMED)."""
    return {
        "v_out": v_out_m + 100.0 * (v_out_m / 33.0 + (v_out_m - v3) / 56.0),
        "v_amp_pos": v_ampp_m * (68.0 + 30.0) / 30.0,
        "v_amp_neg": v_ampn_m - 150.0 * (v3 - v_ampn_m) / 100.0,
        "v_armed": v_arm_m * (100.0 + 27.0) / 27.0,
    }
