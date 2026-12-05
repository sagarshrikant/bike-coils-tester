# P2 (open / short / intermittent): statistics of repeated resistance readings while the lead is flexed. Pure.

SPREAD_LIMIT_PCT = 2.0     # test-plan.md P2: variation < 2 %


def flex_summary(readings, limit_pct=SPREAD_LIMIT_PCT):
    """readings: list of (status, ohms). Returns count, ok count, event count (any status but ok), min, max, mean,
    spread in percent of the mean, the largest jump between neighbouring readings, and a verdict."""
    n = len(readings)
    good = [r for s, r in readings if s == "ok" and r is not None]
    events = n - len(good)
    out = {"count": n, "ok": len(good), "events": events, "min": None, "max": None, "mean": None,
           "spread_pct": None, "max_jump_pct": None, "verdict": "no data" if n == 0 else "fail"}
    if not good:
        return out
    lo, hi = min(good), max(good)
    mean = sum(good) / len(good)
    jump = 0.0
    for i in range(1, len(good)):
        jump = max(jump, abs(good[i] - good[i - 1]))
    out.update({"min": lo, "max": hi, "mean": mean, "spread_pct": (hi - lo) / mean * 100.0,
                "max_jump_pct": jump / mean * 100.0})
    out["verdict"] = "pass" if events == 0 and out["spread_pct"] < limit_pct else "fail"
    return out
