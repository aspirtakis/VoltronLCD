"""FarDriver BLE decoder (CONTROLDM602).

Connects to the FarDriver controller via BLE and decodes the continuous
data stream. The controller uses service UUID ffe0 with characteristic
ffec, streaming 16-byte frames across 55 register IDs.

Protocol reference:
    https://github.com/jackhumbert/fardriver-controllers
    https://github.com/bobecek79/ESP32-Fardriver-BLE-Reader

Can be tested standalone:
    python -m voltronlcd.decoders.fardriver
"""

import asyncio
import logging
import struct
from dataclasses import dataclass, field

from PyQt5.QtCore import QThread, pyqtSignal

from voltronlcd.config import (
    FARDRIVER_DEVICE_NAME,
    FARDRIVER_WHEEL_CIRCUMFERENCE_M,
    FARDRIVER_CRC_INIT,
    FARDRIVER_CRC_POLY,
    FARDRIVER_WRITE_CHAR_UUID,
    estimate_soc,
)

log = logging.getLogger(__name__)

# BLE UUIDs
SERVICE_UUID = "0000ffe0-0000-1000-8000-00805f9b34fb"
CHAR_UUID = "0000ffec-0000-1000-8000-00805f9b34fb"

# Register address lookup table — maps 6-bit id (0-54) to flash address.
# Addresses 0xE2, 0xE8, 0xEE are high-priority telemetry (repeated every 7 frames).
FLASH_READ_ADDR = [
    0xE2, 0xE8, 0xEE, 0x00, 0x06, 0x0C, 0x12,  # id 0-6
    0xE2, 0xE8, 0xEE, 0x18, 0x1E, 0x24, 0x2A,  # id 7-13
    0xE2, 0xE8, 0xEE, 0x30, 0x5D, 0x63, 0x69,  # id 14-20
    0xE2, 0xE8, 0xEE, 0x7C, 0x82, 0x88, 0x8E,  # id 21-27
    0xE2, 0xE8, 0xEE, 0x94, 0x9A, 0xA0, 0xA6,  # id 28-34
    0xE2, 0xE8, 0xEE, 0xAC, 0xB2, 0xB8, 0xBE,  # id 35-41
    0xE2, 0xE8, 0xEE, 0xC4, 0xCA, 0xD0,        # id 42-47
    0xE2, 0xE8, 0xEE, 0xD6, 0xDC, 0xF4, 0xFA,  # id 48-54
]


@dataclass
class FarDriverData:
    """Parsed data from FarDriver controller."""
    voltage: float = 0.0         # battery voltage (V)
    current: float = 0.0         # line current (A), negative = regen
    power: float = 0.0           # voltage * current (W)
    rpm: int = 0                 # motor RPM
    speed_kmh: float = 0.0       # calculated speed (km/h)
    speed_raw: int = 0           # raw MeasureSpeed value
    controller_temp: int = 0     # MOSFET/controller temp (C)
    motor_temp: int = 0          # motor temp (C)
    soc: int = 0                 # battery SOC %
    gear: str = "N"              # F / N / R
    gear_num: int = 1            # gear 1-4
    brake_active: bool = False
    in_motion: bool = False
    # Fault flags
    motor_hall_error: bool = False
    throttle_error: bool = False
    overcurrent_protect: bool = False
    voltage_protect: bool = False
    motor_temp_protect: bool = False
    ctrl_temp_protect: bool = False
    phase_short_protect: bool = False
    fault_codes: list = field(default_factory=list)
    state: str = "IDLE"
    # Wheel config (from register 0xD0)
    wheel_ratio: int = 0
    wheel_radius: int = 0
    wheel_width: int = 0
    rate_ratio: int = 1
    # Speed mode config (from register 0xCA)
    sp_mode_config: int = 0      # lower 4 bits of offset 4


def compute_crc(data: bytes, length: int) -> int:
    """Compute CRC-16 checksum (init=0x7F3C, poly=0xA001, reflected)."""
    crc = FARDRIVER_CRC_INIT
    for i in range(length):
        crc ^= data[i]
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ FARDRIVER_CRC_POLY
            else:
                crc >>= 1
    return crc & 0xFFFF


def verify_crc(data: bytes) -> bool:
    """Verify CRC-16 checksum on a 16-byte read frame."""
    if len(data) != 16:
        return False
    crc = compute_crc(data, 14)
    return crc == (data[15] << 8 | data[14])


def build_write_frame(addr: int, data_lo: int, data_hi: int) -> bytes:
    """Build an 8-byte BLE write frame for FarDriver.

    Format: [0x55, addr, data_lo, data_hi, 0x00, 0x00, crc_lo, crc_hi]
    """
    frame = bytearray(8)
    frame[0] = 0x55
    frame[1] = addr & 0xFF
    frame[2] = data_lo & 0xFF
    frame[3] = data_hi & 0xFF
    frame[4] = 0x00
    frame[5] = 0x00
    crc = compute_crc(bytes(frame), 6)
    frame[6] = crc & 0xFF
    frame[7] = (crc >> 8) & 0xFF
    return bytes(frame)


def calc_speed_kmh(state: FarDriverData) -> float:
    """Calculate speed in km/h from RPM and wheel config.

    If wheel config is available from register 0xD0, uses the FarDriver formula:
        speed = MeasureSpeed * 0.00376991136 * (WheelRadius*1270 + WheelWidth*WheelRatio) / RateRatio
    Otherwise falls back to RPM-based calculation with wheel circumference.
    """
    if state.rate_ratio > 0 and state.wheel_radius > 0:
        raw = abs(state.speed_raw)
        tire_size = state.wheel_radius * 1270 + state.wheel_width * state.wheel_ratio
        speed = raw * 0.00376991136 * tire_size / state.rate_ratio
        return round(speed, 1)
    # Fallback: RPM * circumference * 60 / 1000
    return round(state.rpm * FARDRIVER_WHEEL_CIRCUMFERENCE_M * 60 / 1000, 1)


def parse_register(addr: int, payload: bytes, state: FarDriverData) -> bool:
    """Parse a 12-byte register payload into the FarDriverData state.

    Returns True if this was a telemetry register (data changed).
    """
    if addr == 0xE2:
        # Motor status, gear, faults, RPM
        b0 = payload[0]
        dnr = b0 & 0x03  # 0=N, 1=F(Drive), 2=R
        state.gear = {0: "N", 1: "F", 2: "R"}.get(dnr, "N")
        state.gear_num = ((b0 >> 2) & 0x03) + 1
        state.in_motion = bool(b0 & 0x20)

        # Fault flags (bytes 2-3)
        b2, b3 = payload[2], payload[3]
        state.motor_hall_error = bool(b2 & 0x01)
        state.throttle_error = bool(b2 & 0x02)
        state.overcurrent_protect = bool(b2 & 0x04)
        state.voltage_protect = bool(b2 & 0x10)
        state.motor_temp_protect = bool(b2 & 0x40)
        state.ctrl_temp_protect = bool(b2 & 0x80)
        state.phase_short_protect = bool(b3 & 0x04)
        state.brake_active = bool(b3 & 0x80)

        # Build fault list
        faults = []
        if state.motor_hall_error: faults.append("Hall sensor")
        if state.throttle_error: faults.append("Throttle")
        if state.overcurrent_protect: faults.append("Overcurrent")
        if state.voltage_protect: faults.append("Voltage")
        if state.motor_temp_protect: faults.append("Motor overtemp")
        if state.ctrl_temp_protect: faults.append("Ctrl overtemp")
        if state.phase_short_protect: faults.append("Phase short")
        state.fault_codes = faults

        # RPM — MeasureSpeed at offset 6-7 (little-endian int16)
        raw_speed = struct.unpack_from('<h', payload, 6)[0]
        state.speed_raw = raw_speed
        # Default 20 pole pairs; RPM = raw * 4 / pole_pairs
        pole_pairs = getattr(state, '_pole_pairs', 20)
        state.rpm = abs(raw_speed * 4 // pole_pairs)
        state.speed_kmh = calc_speed_kmh(state)

        # State
        if state.fault_codes:
            state.state = "FAULT"
        elif state.in_motion:
            state.state = "RUN"
        elif state.brake_active:
            state.state = "BRAKE"
        else:
            state.state = "IDLE"

        return True

    elif addr == 0xE8:
        # Voltage, current
        deci_volts = struct.unpack_from('<h', payload, 0)[0]
        state.voltage = deci_volts / 10.0

        line_current = struct.unpack_from('<h', payload, 4)[0]
        state.current = line_current / 4.0

        state.power = round(state.voltage * state.current, 1)
        state.soc = estimate_soc(state.voltage)
        return True

    elif addr == 0xD6:
        # Controller/MOSFET temperature at offset 10-11
        state.controller_temp = struct.unpack_from('<h', payload, 10)[0]
        return True

    elif addr == 0xF4:
        # Motor temperature at offset 0-1
        state.motor_temp = struct.unpack_from('<h', payload, 0)[0]
        return True

    elif addr == 0x12:
        # Configuration: pole pairs at offset 4 (uint8)
        pole_pairs = payload[4]
        if pole_pairs > 0:
            state._pole_pairs = pole_pairs
            log.info("FarDriver config: PolePairs=%d", pole_pairs)
        return False

    elif addr == 0xD0:
        # Wheel configuration (individual uint8 fields + uint16 RateRatio)
        state.wheel_ratio = payload[4]       # tire aspect ratio (e.g. 70)
        state.wheel_radius = payload[5]      # rim size in inches (e.g. 12)
        state.wheel_width = payload[7]       # tire width in mm (e.g. 120)
        state.rate_ratio = struct.unpack_from('<H', payload, 8)[0]
        if state.rate_ratio == 0:
            state.rate_ratio = 1
        log.info("FarDriver wheel: Ratio=%d Radius=%d Width=%d RateRatio=%d",
                 state.wheel_ratio, state.wheel_radius, state.wheel_width, state.rate_ratio)
        return False

    elif addr == 0xCA:
        # SPModeConfig at offset 4, lower 4 bits
        state.sp_mode_config = payload[4] & 0x0F
        return False

    return False


class FarDriverDecoder(QThread):
    """QThread worker that connects to FarDriver via BLE.

    Subscribes to BLE notifications on characteristic ffec and parses
    the continuous data stream. Emits data_received signal with
    FarDriverData on each telemetry update.
    """

    data_received = pyqtSignal(object)  # FarDriverData
    connection_status = pyqtSignal(str)
    mode_changed = pyqtSignal(int)  # emits new mode after successful write

    def __init__(self, device_name=FARDRIVER_DEVICE_NAME, parent=None):
        super().__init__(parent)
        self.device_name = device_name
        self._running = False
        self._state = FarDriverData()
        self._state._pole_pairs = 20  # default, updated from config register
        self._client = None
        self._write_queue = asyncio.Queue()
        self._loop = None

    def run(self):
        """Thread main loop — runs asyncio event loop for BLE."""
        self._running = True
        while self._running:
            try:
                self._loop = asyncio.new_event_loop()
                asyncio.set_event_loop(self._loop)
                self._write_queue = asyncio.Queue()
                self._loop.run_until_complete(self._ble_loop())
            except Exception as e:
                log.error("FarDriver decoder error: %s", e)
                self.connection_status.emit(f"error: {e}")
            finally:
                self._loop.close()
                self._loop = None
                self._client = None
            if self._running:
                log.info("FarDriver: reconnecting in 3s...")
                self.msleep(3000)

    def stop(self):
        """Signal the thread to stop."""
        self._running = False

    async def _ble_loop(self):
        """Scan, connect, and receive BLE notifications."""
        from bleak import BleakClient, BleakScanner

        log.info("FarDriver: scanning for %s...", self.device_name)
        self.connection_status.emit("scanning...")

        device = await BleakScanner.find_device_by_name(
            self.device_name, timeout=15
        )
        if not device:
            log.warning("FarDriver: device %s not found", self.device_name)
            self.connection_status.emit("not found")
            return

        log.info("FarDriver: found %s @ %s", device.name, device.address)

        async with BleakClient(device) as client:
            self._client = client
            log.info("FarDriver: connected")
            self.connection_status.emit("connected")

            frame_count = 0

            def on_notify(sender, data: bytearray):
                nonlocal frame_count
                if len(data) != 16 or data[0] != 0xAA:
                    return

                if not verify_crc(bytes(data)):
                    return

                reg_id = data[1] & 0x3F
                if reg_id >= len(FLASH_READ_ADDR):
                    return

                addr = FLASH_READ_ADDR[reg_id]
                payload = bytes(data[2:14])

                changed = parse_register(addr, payload, self._state)
                frame_count += 1

                if changed and addr == 0xE8:
                    self.data_received.emit(FarDriverData(
                        voltage=self._state.voltage,
                        current=self._state.current,
                        power=self._state.power,
                        rpm=self._state.rpm,
                        speed_kmh=self._state.speed_kmh,
                        speed_raw=self._state.speed_raw,
                        controller_temp=self._state.controller_temp,
                        motor_temp=self._state.motor_temp,
                        soc=self._state.soc,
                        gear=self._state.gear,
                        gear_num=self._state.gear_num,
                        brake_active=self._state.brake_active,
                        in_motion=self._state.in_motion,
                        fault_codes=list(self._state.fault_codes),
                        state=self._state.state,
                        wheel_ratio=self._state.wheel_ratio,
                        wheel_radius=self._state.wheel_radius,
                        wheel_width=self._state.wheel_width,
                        rate_ratio=self._state.rate_ratio,
                        sp_mode_config=self._state.sp_mode_config,
                    ))

            await client.start_notify(CHAR_UUID, on_notify)

            # Stay connected; also process pending BLE writes
            while self._running and client.is_connected:
                try:
                    frame = self._write_queue.get_nowait()
                    await client.write_gatt_char(
                        FARDRIVER_WRITE_CHAR_UUID, frame, response=False
                    )
                    log.info("FarDriver: wrote %s", frame.hex())
                except asyncio.QueueEmpty:
                    pass
                await asyncio.sleep(0.1)

            await client.stop_notify(CHAR_UUID)

        self._client = None
        self.connection_status.emit("disconnected")
        log.info("FarDriver: disconnected")

    def write_mode(self, mode: int):
        """Queue a BLE write to switch speed mode (1-4).

        Sends a gear command frame. The controller interprets this
        based on SPModeConfig (CommGear mode).
        """
        if mode < 1 or mode > 4:
            log.warning("FarDriver: invalid mode %d", mode)
            return
        if self._client is None or self._loop is None:
            log.warning("FarDriver: not connected, can't write mode")
            return

        # Gear command: write gear number (0-based) to address 0xE2
        # data_lo = gear_index (0-3), data_hi = 0
        frame = build_write_frame(0xE2, mode - 1, 0)
        try:
            self._loop.call_soon_threadsafe(self._write_queue.put_nowait, frame)
            log.info("FarDriver: queued mode %d write", mode)
            self.mode_changed.emit(mode)
        except Exception as e:
            log.error("FarDriver: failed to queue write: %s", e)


# --- Standalone test ---
if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.DEBUG, format="%(levelname)s: %(message)s")

    from PyQt5.QtCore import QCoreApplication

    app = QCoreApplication(sys.argv)
    decoder = FarDriverDecoder()

    def on_data(data: FarDriverData):
        print(f"V={data.voltage:.1f}V  I={data.current:.1f}A  P={data.power:.0f}W  "
              f"RPM={data.rpm}  {data.speed_kmh:.1f}km/h  "
              f"Ctrl={data.controller_temp}C  Motor={data.motor_temp}C  "
              f"SOC={data.soc}%  Gear={data.gear}{data.gear_num}  State={data.state}  "
              f"Faults={data.fault_codes or 'None'}")

    decoder.data_received.connect(on_data)
    decoder.connection_status.connect(lambda s: print(f"FarDriver: {s}"))
    decoder.start()

    sys.exit(app.exec_())
