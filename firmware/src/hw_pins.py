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

# --- CH-PU: pickup input (Mainboard Rev A) ---
PU_ADC = 26             # GP26 / ADC0: PU_SIG, the buffered pickup waveform
PU_POS = 2              # GP2: comparator output, positive threshold (VTHP)
PU_NEG = 3              # GP3: comparator output, negative threshold (VTHN)
PU_DAC_CS = 17          # GP17: MCP4822 chip select (U404)
SPI_ID = 0
SPI_SCK = 18            # GP18
SPI_MOSI = 19           # GP19
PU_VBIAS = 1.65         # nominal; the firmware measures the real value
PU_RANGES = {
    # name: (expander, port, bit, bottom leg ohms)  only one is on at a time; default after reset is "100"
    "5": ("EXP1", "A", 0, 84500.0),     # PU_RANGE5, R_B5, full scale about +-5 V
    "20": ("EXP1", "A", 1, 16500.0),    # PU_RANGE20, R_B20, about +-20 V
    "100": ("EXP1", "A", 2, 3000.0),    # PU_RANGE100, R_B100, about +-100 V
}
PU_LOADS = {
    "1k": ("EXP1", "A", 3),             # PU_LOAD1, PR1 + R_L1 1 kohm
    "10k": ("EXP1", "A", 4),            # PU_LOAD2, PR2 + R_L2 10 kohm
}
PU_TEST = ("EXP1", "A", 5)              # PU_TEST: self-test drive through R_INJ 220 kohm (hi-Z when idle)

STATUS_LED = "LED"      # Pico W on-board LED (driven by the CYW43 chip)

# --- CH-TG trigger generator (power side, behind the arm stage; docs/pin-budget.md) ---
TG_PULSE_A = 6               # GP6: positive pulse (PC817 U511 -> 4052 select), mux X2 = V_AMP+
TG_PULSE_B = 7               # GP7: negative pulse (PC817 U512), mux X1 = V_AMP-
TG_EN = ("EXP1", "B", 7)     # mux INH released (output enabled). Off = disabled
TG_IMP = {"100": ("EXP1", "B", 4), "470": ("EXP1", "B", 5), "2k2": ("EXP1", "B", 6)}   # PR5/PR6/PR7, select one
TG_KILL_GND = ("EXP2", "B", 0)   # PR8: SHUT DOWN to GND_P
TG_KILL_HI = ("EXP2", "B", 1)    # PR9: SHUT DOWN to 12V_ARMED
TG_DAC_P_ADDR = 0x60         # U507 MCP4725: DAC_P, V_AMP+ = 3 x DAC_P
TG_DAC_N_ADDR = 0x61         # U508 MCP4725: DAC_N, V_AMP- = -1 x DAC_N
TG_DAC_VDD = 3.3             # DAC reference (3V3_P)
TG_IMP_OHMS = {"100": 100.0, "470": 470.0, "2k2": 2200.0}   # nominal; the mux and photo-relay add about 127 ohm (measured)
TG_SRC_EXTRA_OHMS = 127.0
ADS_TG_ADDR = 0x49           # ADS1115 on the 12 V side (JM2, ADDR = 3V3_P), reached through the ADuM1250 (needs 3V3_P)
TG_ADS = {"v_out": 0, "v_amp_pos": 1, "v_amp_neg": 2, "v_armed": 3}   # AIN0..3: V_OUT_M, V_AMPP_M, V_AMPN_M, V_ARM_M
TG_V3P = 3.3                 # 3V3_P, the top of the V_OUT_M and V_AMPN_M offset dividers

# --- arm stage (docs/power-arm.md) ---
ARM_PWR_EN = 22              # GP22: PWR_EN, U101 -> Q2 (12V_MID)
ARM_RLY_EN = 0               # GP0: RLY_EN, U102 -> K1 coil
ARM_SENSE = 13               # GP13: U104, low = 12V_ARMED live
MID_SENSE = ("EXP2", "A", 5)  # U103 via EXP2.A5, low = 12V_MID live (needs R114)
TG_ARM_PWR_EN = ARM_PWR_EN   # old names, still used by the first bring-up scripts
TG_ARM_RLY_EN = ARM_RLY_EN
