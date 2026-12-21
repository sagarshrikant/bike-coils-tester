# Fake tester

Runs the **real firmware** (`firmware/src`: app, cdi, arm, trigger, pickup, resistance) on a laptop with simulated
hardware, and serves the garage web app. For checking app and firmware changes without the board, and for showing
service people the app.

```
python3 tools/fake_tester/fake_tester.py          # Python 3.8+, no packages needed
```

- Phone on the same Wi-Fi as the laptop: open `http://<laptop-ip>:8080` (the script prints the address).
- Laptop browser: `http://<laptop-ip>:8080/sim` is the control page. It sets what is "connected":

| Setting | Choices |
|---|---|
| Coil on J6 | good (497.6 Ω), open, short, intermittent (breaks now and then: flex test fails), 120, 2500 |
| Pickup on J7 | none, swipe (positive first, a hand swipe every 1.2 s), swipe_neg, rig (the service rig at 460 RPM) |
| 12 V supply | on, off |
| CDI | pep (fires on the short pulse), digital (fires on a pattern), dead |
| Arming fault | none, i2c_once (one glitch, the retry rides through), i2c_fail, slow_rise (rail takes 1 s) |

It also shows **⚡ SPARKING / no spark** for the run in progress, so you know what to answer in the app.

Differences from the board: pickup captures and the J7 log run on a virtual clock (they return at once instead of
waiting for a swipe); the watchdog is off; nothing is saved on a Pico (clip zero goes to a temp file).
If the laptop firewall asks, allow incoming connections for Python, or the phone cannot connect.
