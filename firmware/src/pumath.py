# Pure maths for CH-PU (pickup input). No hardware imports: runs on the host (firmware/tests).
from array import array
# Units: volts, ohms, microseconds. "node" = the divider node after the V_BIAS offset
# (what the ADC sees); "input" = the voltage at the J7 terminals.

R_TOP = 200000.0      # R_T1 + R_T2 (2 x 100 kohm)
R_INJ = 220000.0      # self-test injection resistor
NODE_FS = 1.5         # usable swing at the node either side of V_BIAS (full scale of a range)
ADC_VREF = 3.3        # Pico ADC reference (3V3), only a display scale; the ratios cancel it
ADC_FULL = 65535


def adc_to_volts(raw):
    return raw * ADC_VREF / ADC_FULL


def ratio(r_b):
    """Divider ratio input -> node for a bottom leg of r_b ohms."""
    return r_b / (R_TOP + r_b)


def full_scale(r_b):
    """Input voltage at the end of the range (node at V_BIAS +- NODE_FS)."""
    return NODE_FS / ratio(r_b)


def expected_step(r_b, v_drive=3.3):
    """Node swing between PU_TEST driven low and high, J7 open: v_drive * r_b / (R_INJ + R_TOP + r_b)."""
    return v_drive * r_b / (R_INJ + R_TOP + r_b)


def node_to_input(v_node, v_bias, r_b, gain=1.0):
    """Terminal voltage from a node voltage. gain = measured self-test step / expected step (per range)."""
    return (v_node - v_bias) / (ratio(r_b) * gain)


def thresholds(v_bias, offset):
    """(VTHP, VTHN) node voltages for comparator thresholds +- offset around V_BIAS."""
    return v_bias + offset, v_bias - offset


def analyze(times_us, v_in, thr_frac=0.2):
    """Describe one pickup pulse (a flick or a tooth passing).

    times_us, v_in: equal-length sequences (input volts, V_BIAS already removed).
    Returns peaks, which polarity came first, and the time between the two peaks.
    """
    if not v_in:
        return {"status": "no_data"}
    pos_i = max(range(len(v_in)), key=lambda i: v_in[i])
    neg_i = min(range(len(v_in)), key=lambda i: v_in[i])
    pos, neg = v_in[pos_i], v_in[neg_i]
    big = max(abs(pos), abs(neg))
    out = {"status": "ok", "pos_peak": pos, "neg_peak": neg, "samples": len(v_in)}
    if big <= 0:
        out["status"] = "no_signal"
        return out
    thr = thr_frac * big
    first = None
    for i in range(len(v_in)):
        v = v_in[i]
        if v > thr:
            first = "pos"
            break
        if v < -thr:
            first = "neg"
            break
    out["first"] = first
    out["t_pos_us"] = times_us[pos_i]
    out["t_neg_us"] = times_us[neg_i]
    out["peak_gap_us"] = abs(times_us[pos_i] - times_us[neg_i])
    # width of the pulse above the threshold, either polarity (first crossing to last crossing)
    first_i = last_i = None
    for i in range(len(v_in)):
        if abs(v_in[i]) > thr:
            if first_i is None:
                first_i = i
            last_i = i
    out["width_us"] = times_us[last_i] - times_us[first_i] if first_i is not None else 0
    return out


def decimate_minmax(times_us, v, n_out=400):
    """Shrink a capture for the app chart without losing the peaks: the samples are cut into n_out / 2
    buckets and each bucket keeps its minimum and its maximum, in time order. Returns (times_us, v) lists."""
    n = len(v)
    if n <= n_out:
        return list(times_us), list(v)
    buckets = max(1, n_out // 2)
    size = (n + buckets - 1) // buckets
    t_out, v_out = [], []
    for start in range(0, n, size):
        end = min(n, start + size)
        lo = hi = start
        for i in range(start + 1, end):
            if v[i] < v[lo]:
                lo = i
            if v[i] > v[hi]:
                hi = i
        for i in sorted({lo, hi}):
            t_out.append(times_us[i])
            v_out.append(v[i])
    return t_out, v_out


class LobeTracker:
    """Splits a stream of samples into lobes: each excursion beyond +-thr_on until it falls back inside +-thr_off.

    feed(t, d): t in microseconds, d in any unit (ADC counts above the rest level). Each finished lobe is stored as
    (t_start, duration, signed peak, t_peak) in compact int arrays (the Pico heap is small). Used by the 30 s J7 log;
    pairing lobes into pulses is left to the reader."""
    def __init__(self, thr_on, thr_off, max_lobes=2000):
        self.thr_on = thr_on
        self.thr_off = thr_off
        self.max_lobes = max_lobes
        self._cols = [array("i"), array("i"), array("i"), array("i")]
        self.dropped = 0
        self._sign = 0
        self._t0 = 0
        self._peak = 0
        self._tp = 0

    def feed(self, t, d):
        s = self._sign
        if not s:
            if d > self.thr_on:
                s = 1
            elif d < -self.thr_on:
                s = -1
            else:
                return
            self._sign, self._t0, self._peak, self._tp = s, t, s * d, t
            return
        a = s * d
        if a > self._peak:
            self._peak, self._tp = a, t
        elif a < self.thr_off:
            self._close(t)

    def _close(self, t):
        c = self._cols
        if len(c[0]) < self.max_lobes:
            c[0].append(int(self._t0))
            c[1].append(int(t - self._t0))
            c[2].append(int(self._sign * self._peak))
            c[3].append(int(self._tp))
        else:
            self.dropped += 1
        self._sign = 0

    def __len__(self):
        return len(self._cols[0])

    def row(self, i):
        c = self._cols
        return c[0][i], c[1][i], c[2][i], c[3][i]

    def finish(self, t):
        """Close an open lobe; returns all lobes as a list of tuples (for small logs and the host tests)."""
        if self._sign:
            self._close(t)
        return [self.row(i) for i in range(len(self))]


BALANCE_TOL = 0.35           # + and - areas of a whole pulse agree within this (noise, the band left out)


def lobe_areas(times_us, v_in, frac=0.05):
    """Area of the positive and of the negative part of a pickup pulse, in volt-milliseconds.

    By Faraday's law the area of a lobe is N x the flux change, so it does not depend on how fast the steel or
    magnet passes: a hand swipe at any speed gives the same area, only the peak changes. Samples within frac of
    the peak are left out, so noise and a small offset do not add up over the capture window.
    complete = the pulse was not cut off: the signal is back inside that band at the end of the window, and the two
    areas balance (the flux returns to where it started, so a whole pass has equal + and - areas)."""
    n = len(v_in)
    if n < 2:
        return {"area_pos_vms": 0.0, "area_neg_vms": 0.0, "complete": False}
    big = max(max(v_in), -min(v_in))
    thr = frac * big
    pos = neg = 0.0
    for i in range(n - 1):
        v = v_in[i]
        dt = times_us[i + 1] - times_us[i]
        if v > thr:
            pos += v * dt
        elif v < -thr:
            neg -= v * dt
    tail = max(1, n // 20)
    quiet = all(abs(v_in[i]) <= thr for i in range(n - tail, n))
    complete = quiet and max(pos, neg) > 0 and abs(pos - neg) <= BALANCE_TOL * max(pos, neg)
    return {"area_pos_vms": round(pos / 1000, 3), "area_neg_vms": round(neg / 1000, 3), "complete": complete}
