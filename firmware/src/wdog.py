# Hardware watchdog, started on the first arming (docs/power-arm.md: a hung firmware must drop PWR_EN).
# Once started it cannot be stopped (RP2), so every long blocking loop calls feed(). No-op until started,
# and on the host (no machine module).
TIMEOUT_MS = 5000

_wdt = None


def start(timeout_ms=TIMEOUT_MS):
    global _wdt
    if _wdt is None:
        from machine import WDT
        _wdt = WDT(timeout=timeout_ms)


def feed():
    if _wdt is not None:
        _wdt.feed()


def started():
    return _wdt is not None
