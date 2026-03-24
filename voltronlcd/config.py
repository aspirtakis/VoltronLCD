"""Configuration constants for VoltronLCD."""

# --- VOTOL EM-150 Serial ---
VOTOL_SERIAL_PORT = "/dev/ttyUSB0"
VOTOL_BAUD_RATE = 9600
VOTOL_POLL_INTERVAL_MS = 200  # milliseconds between polls

# 24-byte request frame (host → VOTOL controller)
VOTOL_REQUEST_FRAME = bytes([
    0xC9, 0x14, 0x02, 0x53, 0x48, 0x4F, 0x57, 0x00,
    0x00, 0x00, 0x00, 0x00, 0xAA, 0x00, 0x00, 0x00,
    0x1E, 0xAA, 0x04, 0x67, 0x00, 0xF3, 0x52, 0x0D,
])
VOTOL_RESPONSE_LENGTH = 24
VOTOL_HEADER = bytes([0xC0, 0x14])

# --- FarDriver Bluetooth ---
# FarDriver changes its BLE MAC address, so we scan by device name
FARDRIVER_DEVICE_NAME = "CONTROLDM602"
FARDRIVER_POLE_PAIRS = 20  # motor pole pairs (updated from controller config)

# --- FarDriver Wheel / Speed ---
# Defaults used until register 0xD0 config is received from controller
FARDRIVER_WHEEL_RADIUS = 13    # wheel radius index (13" wheels)
FARDRIVER_WHEEL_WIDTH = 0      # tire width index
FARDRIVER_WHEEL_RATIO = 0      # tire aspect ratio index
FARDRIVER_RATE_RATIO = 1       # gear/drive ratio
FARDRIVER_MAX_SPEED_KMH = 80   # gauge max for speedometer

# Fallback speed calc: 13" wheel ≈ 33cm radius → circumference ~2.074m
# RPM-based: speed_kmh = RPM * circumference * 60 / (1000 * gear_ratio)
FARDRIVER_WHEEL_CIRCUMFERENCE_M = 2.074  # metres, for 13" wheel + tire

# --- FarDriver BLE Write Protocol ---
FARDRIVER_WRITE_CHAR_UUID = "0000ffe3-0000-1000-8000-00805f9b34fb"
FARDRIVER_CRC_INIT = 0x7F3C
FARDRIVER_CRC_POLY = 0xA001

# --- Battery / SOC ---
# Voltage-based SOC lookup (simple linear interpolation between points)
# 18S Li-ion pack, 75.6V fully charged, ~54V empty
# Realistic Li-ion discharge curve (flat in middle, steep at ends)
SOC_VOLTAGE_TABLE = [
    (54.0, 0),    # empty (3.00V/cell)
    (59.4, 5),    # 3.30V/cell
    (63.0, 10),   # 3.50V/cell
    (64.8, 20),   # 3.60V/cell
    (66.6, 30),   # 3.70V/cell
    (68.4, 50),   # 3.80V/cell
    (70.2, 65),   # 3.90V/cell
    (72.0, 80),   # 4.00V/cell
    (73.8, 90),   # 4.10V/cell
    (75.6, 100),  # full (4.20V/cell)
]


def estimate_soc(voltage: float) -> int:
    """Estimate SOC% from voltage using linear interpolation."""
    table = SOC_VOLTAGE_TABLE
    if voltage <= table[0][0]:
        return table[0][1]
    if voltage >= table[-1][0]:
        return table[-1][1]
    for i in range(len(table) - 1):
        v_lo, soc_lo = table[i]
        v_hi, soc_hi = table[i + 1]
        if v_lo <= voltage <= v_hi:
            ratio = (voltage - v_lo) / (v_hi - v_lo)
            return int(soc_lo + ratio * (soc_hi - soc_lo))
    return 0

# --- Battery Capacity (for range estimation) ---
BATTERY_CAPACITY_AH = 120       # amp-hours
BATTERY_NOMINAL_VOLTAGE = 66.6  # volts (18S × 3.70V nominal)
BATTERY_TOTAL_WH = BATTERY_CAPACITY_AH * BATTERY_NOMINAL_VOLTAGE  # ~7992 Wh

# --- Thresholds / Warnings ---
BATTERY_LOW_VOLTAGE = 66.0      # volts (3.67V/cell × 18S)
BATTERY_CRITICAL_VOLTAGE = 63.0 # volts (3.50V/cell × 18S)
TEMP_WARNING = 70               # celsius
TEMP_CRITICAL = 85

# --- Display ---
SCREEN_WIDTH = 480
SCREEN_HEIGHT = 320
REFRESH_RATE_MS = 200

# --- Camera ---
CAMERA_DEVICE = "/dev/video0"
CAMERA_FPS = 15

# --- VOTOL Fault Code Definitions ---
VOTOL_FAULTS = {
    0:  "Identification error",
    1:  "Over voltage",
    2:  "Under voltage (low battery)",
    3:  "Stall",
    4:  "Controller over-temp",
    5:  "Throttle error (high at startup)",
    6:  "Controller over-current",
    7:  "Motor wire error (phase loss)",
    8:  "Motor Hall error",
    9:  "Motor over-temp (external sensor)",
    10: "Motor over-current",
    11: "Reserved",
    12: "Reserved",
    13: "Reserved",
    14: "Reserved",
    15: "Reserved",
}

# --- VOTOL State Definitions ---
VOTOL_STATES = {
    0: "IDLE",
    1: "INIT",
    2: "START",
    3: "RUN",
    4: "STOP",
    5: "BRAKE",
    6: "WAIT",
    7: "FAULT",
}

# --- Odometer ---
ODOMETER_FILE = "/opt/voltronlcd/odometer.json"  # persisted total km
ODOMETER_SAVE_INTERVAL_S = 30  # save every 30 seconds

# --- Deploy ---
PI_HOST = "root@192.168.1.68"
PI_DEPLOY_PATH = "/opt/voltronlcd"
