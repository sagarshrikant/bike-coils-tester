# Pin map: single source of truth. Keep docs/architecture.md in sync.
# Mainboard Rev A (PCB). The perfboard Phase 1 map (GP26-28 ADC) is in git history.

# --- I2C bus 0 (ADS1115 module JM1, MCP23017 expanders U2 0x20 and U3 0x21) ---
I2C_ID = 0
I2C_SDA = 4             # GP4
I2C_SCL = 5             # GP5
EXP_RESET = 20          # GP20: both MCP23017 RESET (low = reset), pull-up R303

# --- CH-R2: 2-wire resistance meter ---
ADS_R2_ADDR = 0x48      # ADS1115 on the logic side (JM1), ADDR = GND
R2_ADS_NODE = 0         # ADS1115 AIN0: DUT+ node (via R_S, clamp, 100 nF)
R2_RANGES = {
    # name: (drive GPIO, ADS1115 channel of the top sense, reference ohms)
    "1k": (14, 1, 1000.0),    # AIN1: top of R_REF1 (via 1 k + 100 nF)
    "10k": (15, 2, 10000.0),  # AIN2: top of R_REF2
}

# --- MCP23017 expanders (logic side) ---
EXP1_ADDR = 0x20        # U2
EXP2_ADDR = 0x21        # U3

# CH-R2 self-test photo-relays across the DUT terminals (clips open):
# name: (expander, port, bit, ohms of the reference, range that measures it)
R2_CAL = {
    "cal1": ("EXP2", "A", 6, 510.0, "1k"),      # PR3, R_CAL1 510 ohm 0.1 % (D25)
    "cal2": ("EXP2", "A", 7, 47000.0, "10k"),   # PR4, R_CAL2 47 kohm 0.1 %
}

STATUS_LED = "LED"      # Pico W on-board LED (driven by the CYW43 chip)
