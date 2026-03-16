"""Main dashboard window.

Full-screen QWidget with blue theme, designed for 800x480 HDMI touchscreen
in a kiosk environment (linuxfb).

Layout (800x480):
┌────────┬──────────────────────────────────────────┐
│        │   [Ctrl°C Gauge]    [Motor°C Gauge]      │  <- temp gauges top
│ 64.2 V ├──────────────────────────────────────────┤
│ 12.3 A │      42              [RPM Gauge]         │  <- big speed + RPM
│  789 W │     km/h                                 │
│        ├──────────────────────────────────────────┤
│        │ ▓▓▓▓▓▓▓▓▓▓░░░  72%  64.2V   ~85 km     │  <- battery + range
├────────┼──────────────────────────────────────────┤
│        │ [SPORT]  Total: 1234km  Trip: 12km   OK │  <- bottom
└────────┴──────────────────────────────────────────┘
"""

import json
import logging
import time

from PyQt5.QtCore import Qt, pyqtSignal, QTimer
from PyQt5.QtGui import QColor, QPalette, QFont
from PyQt5.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel,
)

from voltronlcd.gui.widgets import (
    ArcGauge, BatteryBar, TempGauge, GearIndicator,
    FaultDisplay, ValueDisplay, BigSpeedDisplay, RangeDisplay,
    OdometerDisplay, UsageGauge, AmperageBar,
    BG_DARK, TEXT_PRIMARY, TEXT_DIM,
    ACCENT_BLUE, ACCENT_GREEN, ACCENT_YELLOW, ACCENT_RED, ACCENT_ORANGE,
)
from voltronlcd.gui.setup import SetupButton, load_calibration
from voltronlcd.config import (
    SCREEN_WIDTH, SCREEN_HEIGHT, FARDRIVER_MAX_SPEED_KMH,
    BATTERY_TOTAL_WH, ODOMETER_FILE, ODOMETER_SAVE_INTERVAL_S,
)

log = logging.getLogger(__name__)


def _load_odometer() -> dict:
    """Load total km and hours from disk."""
    try:
        with open(ODOMETER_FILE, "r") as f:
            data = json.load(f)
            return {
                "total_km": float(data.get("total_km", 0.0)),
                "total_hours": float(data.get("total_hours", 0.0)),
            }
    except (FileNotFoundError, json.JSONDecodeError, ValueError):
        return {"total_km": 0.0, "total_hours": 0.0}


def _save_odometer(total_km: float, total_hours: float):
    """Persist total km and hours to disk."""
    try:
        with open(ODOMETER_FILE, "w") as f:
            json.dump({
                "total_km": round(total_km, 3),
                "total_hours": round(total_hours, 4),
            }, f)
    except OSError as e:
        log.warning("Failed to save odometer: %s", e)


class Dashboard(QWidget):
    """Main dashboard window combining all widgets."""

    setup_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("VoltronLCD")
        self.setMinimumSize(SCREEN_WIDTH, SCREEN_HEIGHT)
        self.setWindowFlags(Qt.FramelessWindowHint)

        self._speed_factor = load_calibration()
        self._last_update_time = None

        # Odometer / timer state
        odo = _load_odometer()
        self._total_km = odo["total_km"]
        self._total_hours = odo["total_hours"]
        self._session_km = 0.0
        self._session_start = time.monotonic()
        self._last_save_time = time.monotonic()

        # Blue theme background
        palette = self.palette()
        palette.setColor(QPalette.Window, BG_DARK)
        palette.setColor(QPalette.WindowText, TEXT_PRIMARY)
        self.setPalette(palette)
        self.setAutoFillBackground(True)

        self._build_ui()

        log.info("Odometer loaded: %.1f km, %.1f hours total", self._total_km, self._total_hours)

    def set_speed_factor(self, factor: float):
        """Update speed correction factor (from setup page)."""
        self._speed_factor = factor

    def _build_ui(self):
        """Construct the dashboard layout."""
        outer = QHBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(4)

        # ── Left sidebar (fixed 100px): V / A / W ──
        sidebar = QVBoxLayout()
        sidebar.setSpacing(4)

        brand = QLabel("VOLTRON.NL")
        brand.setFont(QFont("Monospace", 8, QFont.Bold))
        brand.setStyleSheet("color: #6488cc;")
        brand.setAlignment(Qt.AlignCenter)
        brand.setFixedHeight(16)
        sidebar.addWidget(brand)

        self.voltage_display = ValueDisplay(label="Voltage", unit="V", vertical=True)
        self.current_display = ValueDisplay(label="Current", unit="A", vertical=True)
        self.power_display = ValueDisplay(label="Power", unit="W", vertical=True)

        sidebar.addWidget(self.voltage_display, stretch=1)
        sidebar.addWidget(self.current_display, stretch=1)
        sidebar.addWidget(self.power_display, stretch=1)

        sidebar_widget = QWidget()
        sidebar_widget.setLayout(sidebar)
        sidebar_widget.setFixedWidth(100)
        outer.addWidget(sidebar_widget)

        # ── Right main area: speed column | gauges column ──
        main_area = QHBoxLayout()
        main_area.setSpacing(4)

        # Speed column (left): amperage bar on top, big km/h below
        speed_col = QVBoxLayout()
        speed_col.setSpacing(2)
        self.amperage_bar = AmperageBar(max_amps=200.0)
        self.speed_display = BigSpeedDisplay()
        speed_col.addWidget(self.amperage_bar)
        speed_col.addWidget(self.speed_display, stretch=1)
        main_area.addLayout(speed_col, stretch=2)

        # Gauges column (right): temp gauges on top, RPM below
        gauges_col = QVBoxLayout()
        gauges_col.setSpacing(4)

        temp_row = QHBoxLayout()
        temp_row.setSpacing(4)
        self.ctrl_temp = TempGauge(label="Ctrl")
        self.usage_gauge = UsageGauge(max_kwh=10.0)
        self.motor_temp = TempGauge(label="Motor")
        temp_row.addWidget(self.ctrl_temp, stretch=1)
        temp_row.addWidget(self.usage_gauge, stretch=1)
        temp_row.addWidget(self.motor_temp, stretch=1)
        gauges_col.addLayout(temp_row, stretch=1)

        self.rpm_gauge = ArcGauge(max_value=6000, unit="RPM", num_ticks=7)
        gauges_col.addWidget(self.rpm_gauge, stretch=2)

        main_area.addLayout(gauges_col, stretch=3)

        right = QVBoxLayout()
        right.setSpacing(4)
        right.addLayout(main_area, stretch=4)

        # Battery row (fatter — 60px)
        battery_row = QHBoxLayout()
        battery_row.setSpacing(6)
        self.battery_bar = BatteryBar(total_kwh=BATTERY_TOTAL_WH / 1000.0)
        self.range_display = RangeDisplay(battery_wh=BATTERY_TOTAL_WH)
        battery_row.addWidget(self.battery_bar, stretch=3)
        battery_row.addWidget(self.range_display, stretch=1)
        right.addLayout(battery_row)

        # Bottom row (48px): gear + odometer + fault/status + setup
        bottom = QHBoxLayout()
        bottom.setSpacing(8)

        self.gear_indicator = GearIndicator()
        bottom.addWidget(self.gear_indicator)

        self.odometer_display = OdometerDisplay()
        bottom.addWidget(self.odometer_display, stretch=2)

        self.status_label = QLabel("FarDriver: scanning...")
        self.status_label.setFont(QFont("Monospace", 8))
        self.status_label.setStyleSheet("color: #7888aa;")
        self.status_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.status_label.setFixedWidth(140)
        bottom.addWidget(self.status_label)

        self.setup_btn = SetupButton()
        self.setup_btn.clicked.connect(self.setup_requested.emit)
        bottom.addWidget(self.setup_btn)

        right.addLayout(bottom)

        outer.addLayout(right, stretch=1)

    def update_fardriver(self, data):
        """Update all widgets from a FarDriverData instance."""
        now = time.monotonic()
        dt = 0.0
        if self._last_update_time is not None:
            dt = now - self._last_update_time
        self._last_update_time = now

        f = self._speed_factor
        speed_kmh = data.speed_kmh * f
        self.speed_display.set_value(int(speed_kmh))
        self.rpm_gauge.set_value(int(data.rpm * f))
        self.battery_bar.set_soc(data.soc)
        self.battery_bar.set_voltage(data.voltage)

        v_color = None
        if data.voltage < 60.0:
            v_color = ACCENT_RED
        elif data.voltage < 62.0:
            v_color = ACCENT_ORANGE
        self.voltage_display.set_value(data.voltage, v_color)

        self.current_display.set_value(data.current)
        self.power_display.set_value(int(data.power))

        self.ctrl_temp.set_temp(data.controller_temp)
        self.motor_temp.set_temp(data.motor_temp)
        self.usage_gauge.add_energy(data.power, dt)

        self.gear_indicator.set_gear(data.gear)
        self.amperage_bar.set_amps(data.current)

        # Accumulate distance (using calibrated speed)
        if dt > 0 and speed_kmh >= 1.0:
            km = speed_kmh * dt / 3600.0
            self._total_km += km
            self._session_km += km

        # Accumulate operating hours
        if dt > 0:
            self._total_hours += dt / 3600.0

        session_secs = int(now - self._session_start)
        self.odometer_display.set_values(
            self._total_km, self._session_km,
            session_secs, self._total_hours,
        )

        # Range estimation
        self.range_display.update_data(
            soc=data.soc,
            speed_kmh=speed_kmh,
            power_w=data.power,
            dt_s=dt,
        )

        # Periodically save odometer
        if now - self._last_save_time >= ODOMETER_SAVE_INTERVAL_S:
            _save_odometer(self._total_km, self._total_hours)
            self._last_save_time = now

    def update_fardriver_status(self, status: str):
        """Update the FarDriver connection status text."""
        self.status_label.setText(f"FarDriver: {status}")

    def go_fullscreen(self):
        """Enter fullscreen mode (for kiosk)."""
        self.showFullScreen()

    def closeEvent(self, event):
        """Save odometer on exit."""
        _save_odometer(self._total_km, self._total_hours)
        log.info("Odometer saved: %.1f km, %.1f hours", self._total_km, self._total_hours)
        super().closeEvent(event)

    def keyPressEvent(self, event):
        """Allow Escape to close (useful during development)."""
        if event.key() == Qt.Key_Escape:
            self.close()
        super().keyPressEvent(event)
