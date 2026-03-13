"""VOTOL EM-100 serial decoder.

Polls the VOTOL controller over USB serial (PL2303 adapter, 9600 baud).
Sends a 24-byte request frame, parses the 24-byte response.

Can be tested standalone:
    python -m voltronlcd.decoders.votol
"""

import logging
from dataclasses import dataclass, field

import serial
from PyQt5.QtCore import QThread, pyqtSignal, QTimer

from voltronlcd.config import (
    VOTOL_SERIAL_PORT,
    VOTOL_BAUD_RATE,
    VOTOL_POLL_INTERVAL_MS,
    VOTOL_REQUEST_FRAME,
    VOTOL_RESPONSE_LENGTH,
    VOTOL_HEADER,
    VOTOL_FAULTS,
    VOTOL_STATES,
    estimate_soc,
)

log = logging.getLogger(__name__)


@dataclass
class VotolData:
    """Parsed data from a single VOTOL response frame."""
    voltage: float = 0.0       # battery voltage (V)
    current: float = 0.0       # battery current (A)
    power: float = 0.0         # voltage * current (W)
    rpm: int = 0               # motor RPM
    controller_temp: int = 0   # controller temperature (C)
    external_temp: int = 0     # external/motor temperature (C)
    fault_codes: list = field(default_factory=list)  # list of active fault strings
    fault_bits: int = 0        # raw 32-bit fault bitmap
    gear: str = "N"            # F / N / R
    brake_active: bool = False
    regen_active: bool = False
    antitheft: bool = False
    state: str = "IDLE"        # IDLE/INIT/START/RUN/STOP/BRAKE/WAIT/FAULT
    soc: int = 0               # estimated state-of-charge %


def parse_status_byte(b: int) -> dict:
    """Parse VOTOL status byte B20."""
    # Bit layout (from VOTOL protocol docs):
    #   bit 0-1: gear (0=N, 1=F, 2=R)
    #   bit 2: brake active
    #   bit 3: regen active
    #   bit 4: anti-theft
    gear_bits = b & 0x03
    gear_map = {0: "N", 1: "F", 2: "R"}
    return {
        "gear": gear_map.get(gear_bits, "N"),
        "brake_active": bool(b & 0x04),
        "regen_active": bool(b & 0x08),
        "antitheft": bool(b & 0x10),
    }


def parse_fault_codes(b10: int, b11: int, b12: int, b13: int) -> tuple:
    """Parse 32-bit fault bitmap from bytes B10-B13, return (bits, [fault_strings])."""
    fault_bits = (b10 << 24) | (b11 << 16) | (b12 << 8) | b13
    faults = []
    for bit in range(16):
        if fault_bits & (1 << bit):
            faults.append(VOTOL_FAULTS.get(bit, f"Unknown fault bit {bit}"))
    return fault_bits, faults


def validate_checksum(data: bytes) -> bool:
    """Validate XOR checksum: XOR of bytes 0-21 should equal byte 22."""
    xor = 0
    for b in data[:22]:
        xor ^= b
    return xor == data[22]


def parse_frame(data: bytes) -> VotolData:
    """Parse a 24-byte VOTOL response frame into VotolData.

    Raises ValueError if header or checksum is invalid.
    """
    if len(data) != VOTOL_RESPONSE_LENGTH:
        raise ValueError(f"Expected {VOTOL_RESPONSE_LENGTH} bytes, got {len(data)}")

    if data[0:2] != VOTOL_HEADER:
        raise ValueError(f"Invalid header: {data[0]:02X} {data[1]:02X}")

    if not validate_checksum(data):
        raise ValueError(f"Checksum mismatch: computed {data[22]:02X}")

    voltage = (data[5] * 256 + data[6]) / 10.0
    raw_current = data[7] * 256 + data[8]
    if raw_current > 32767:
        raw_current -= 65536
    current = raw_current / 10.0
    rpm = data[14] * 256 + data[15]
    controller_temp = data[16] - 50
    external_temp = data[17] - 50
    fault_bits, fault_codes = parse_fault_codes(data[10], data[11], data[12], data[13])
    status = parse_status_byte(data[20])
    state_code = data[21]
    state = VOTOL_STATES.get(state_code, f"UNKNOWN({state_code})")
    soc = estimate_soc(voltage)

    return VotolData(
        voltage=voltage,
        current=current,
        power=round(voltage * current, 1),
        rpm=rpm,
        controller_temp=controller_temp,
        external_temp=external_temp,
        fault_codes=fault_codes,
        fault_bits=fault_bits,
        gear=status["gear"],
        brake_active=status["brake_active"],
        regen_active=status["regen_active"],
        antitheft=status["antitheft"],
        state=state,
        soc=soc,
    )


class VotolDecoder(QThread):
    """QThread worker that polls the VOTOL controller over serial.

    Emits `data_received` signal with a VotolData instance on each
    successful read. Reconnects automatically on serial errors.
    """

    data_received = pyqtSignal(object)  # VotolData
    connection_status = pyqtSignal(str)  # "connected" / "disconnected" / error msg

    def __init__(self, port=VOTOL_SERIAL_PORT, baud=VOTOL_BAUD_RATE,
                 poll_ms=VOTOL_POLL_INTERVAL_MS, parent=None):
        super().__init__(parent)
        self.port = port
        self.baud = baud
        self.poll_ms = poll_ms
        self._running = False
        self._ser = None

    def run(self):
        """Thread main loop: connect → poll → parse → emit."""
        self._running = True
        while self._running:
            try:
                self._connect()
                self._poll_loop()
            except Exception as e:
                log.error("VOTOL decoder error: %s", e)
                self.connection_status.emit(f"error: {e}")
                self._close()
                if self._running:
                    self.msleep(2000)  # wait before reconnect

    def stop(self):
        """Signal the thread to stop."""
        self._running = False
        self._close()

    def _connect(self):
        """Open the serial port."""
        log.info("Connecting to VOTOL on %s @ %d baud", self.port, self.baud)
        self._ser = serial.Serial(
            port=self.port,
            baudrate=self.baud,
            timeout=1.0,
            write_timeout=1.0,
        )
        self._ser.reset_input_buffer()
        self.connection_status.emit("connected")
        log.info("VOTOL connected")

    def _close(self):
        """Close serial port if open."""
        if self._ser and self._ser.is_open:
            try:
                self._ser.close()
            except Exception:
                pass
        self._ser = None

    def _poll_loop(self):
        """Continuously poll the controller."""
        while self._running:
            try:
                self._ser.write(VOTOL_REQUEST_FRAME)
                response = self._ser.read(VOTOL_RESPONSE_LENGTH)
                if len(response) == VOTOL_RESPONSE_LENGTH:
                    data = parse_frame(response)
                    self.data_received.emit(data)
                else:
                    log.warning("VOTOL short read: %d bytes", len(response))
            except serial.SerialException as e:
                log.error("VOTOL serial error: %s", e)
                self.connection_status.emit("disconnected")
                raise  # triggers reconnect in run()
            self.msleep(self.poll_ms)


# --- Standalone test ---
if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.DEBUG, format="%(levelname)s: %(message)s")

    from PyQt5.QtCore import QCoreApplication

    app = QCoreApplication(sys.argv)
    decoder = VotolDecoder()

    def on_data(data: VotolData):
        print(f"V={data.voltage:.1f}V  I={data.current:.1f}A  P={data.power:.0f}W  "
              f"RPM={data.rpm}  Ctrl={data.controller_temp}C  Ext={data.external_temp}C  "
              f"Gear={data.gear}  State={data.state}  SOC={data.soc}%  "
              f"Faults={data.fault_codes or 'None'}")

    def on_status(status: str):
        print(f"VOTOL status: {status}")

    decoder.data_received.connect(on_data)
    decoder.connection_status.connect(on_status)
    decoder.start()

    sys.exit(app.exec_())
