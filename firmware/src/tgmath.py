# CH-TG trigger generator math: DAC codes, amplitude limits, pulse timing. Pure, so the host tests can run it.
from hw_pins import TG_DAC_VDD, TG_IMP_OHMS, TG_SRC_EXTRA_OHMS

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


def shape(pos_us, neg_us):
    if pos_us and neg_us:
        return "biphasic"
    return "positive" if pos_us else "negative"
