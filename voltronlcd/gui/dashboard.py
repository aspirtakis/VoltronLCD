"""Main dashboard window.

Full-screen QWidget with blue theme, designed for 800x480 HDMI touchscreen
in a kiosk environment (linuxfb).

Layout (800x480):
┌────────┬────────────────────────────────────────┐
│        │ Ctrl: 45°C              Motor: 32°C    │  <- header 34px
├────────┼────────────────────────────────────────┤
│        │                                        │
│ 64.2 V │   [km/h Gauge]     [RPM Gauge]        │  <- gauges (main area)
│        │                                        │
│ 12.3 A │                                        │
│        ├────────────────────────────────────────┤
│  789 W │ ▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░░░░  72%   64.2V    │  <- battery 50px
│        ├────────────────────────────────────────┤
│ [F|N|R]│ [ 1 ]  [ 2 ]  [ 3 ]  [ 4 ]   Status  │  <- bottom 52px
└────────┴────────────────────────────────────────┘
"""

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPalette, QFont
from PyQt5.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel,
)

from voltronlcd.gui.widgets import (
    ArcGauge, BatteryBar, TempIndicator, GearIndicator,
    FaultDisplay, ValueDisplay, ModeSelector,
    BG_DARK, TEXT_PRIMARY, TEXT_DIM,
    ACCENT_BLUE, ACCENT_GREEN, ACCENT_YELLOW, ACCENT_RED, ACCENT_ORANGE,
)
from voltronlcd.config import (
    SCREEN_WIDTH, SCREEN_HEIGHT, FARDRIVER_MAX_SPEED_KMH,
)


class Dashboard(QWidget):
    """Main dashboard window combining all widgets."""

    mode_requested = pyqtSignal(int)  # forwarded from ModeSelector

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("VoltronLCD")
        self.setMinimumSize(SCREEN_WIDTH, SCREEN_HEIGHT)
        self.setWindowFlags(Qt.FramelessWindowHint)

        # Blue theme background
        palette = self.palette()
        palette.setColor(QPalette.Window, BG_DARK)
        palette.setColor(QPalette.WindowText, TEXT_PRIMARY)
        self.setPalette(palette)
        self.setAutoFillBackground(True)

        self._build_ui()

    def _build_ui(self):
        """Construct the dashboard layout.

        Outer: HBox → left sidebar (fixed 100px) | right main area (stretch)
        """
        outer = QHBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(4)

        # ── Left sidebar (fixed 100px): V / A / W + Gear ──
        sidebar = QVBoxLayout()
        sidebar.setSpacing(4)

        # Brand label at top of sidebar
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

        self.gear_indicator = GearIndicator()
        sidebar.addWidget(self.gear_indicator, alignment=Qt.AlignHCenter)

        sidebar_widget = QWidget()
        sidebar_widget.setLayout(sidebar)
        sidebar_widget.setFixedWidth(100)
        outer.addWidget(sidebar_widget)

        # ── Right main area (stretch) ──
        right = QVBoxLayout()
        right.setSpacing(4)

        # Header row (34px): temps + fault display
        header = QHBoxLayout()
        header.setSpacing(6)

        self.ctrl_temp = TempIndicator(label="Controller")
        self.ctrl_temp.setFixedHeight(34)
        self.ext_temp = TempIndicator(label="Motor")
        self.ext_temp.setFixedHeight(34)

        self.fault_display = FaultDisplay()
        self.fault_display.setFixedHeight(34)

        header.addWidget(self.ctrl_temp)
        header.addWidget(self.ext_temp)
        header.addWidget(self.fault_display, stretch=1)

        right.addLayout(header)

        # Gauges (stretch — main area)
        gauges_row = QHBoxLayout()
        gauges_row.setSpacing(4)

        self.speed_gauge = ArcGauge(
            max_value=FARDRIVER_MAX_SPEED_KMH, unit="km/h", num_ticks=9
        )
        self.rpm_gauge = ArcGauge(max_value=6000, unit="RPM", num_ticks=7)

        gauges_row.addWidget(self.speed_gauge, stretch=1)
        gauges_row.addWidget(self.rpm_gauge, stretch=1)
        right.addLayout(gauges_row, stretch=3)

        # Battery bar (50px)
        self.battery_bar = BatteryBar()
        right.addWidget(self.battery_bar)

        # Bottom row (56px): mode selector + status
        bottom = QHBoxLayout()
        bottom.setSpacing(8)

        self.mode_selector = ModeSelector()
        self.mode_selector.mode_requested.connect(self.mode_requested.emit)
        bottom.addWidget(self.mode_selector, stretch=1)

        self.status_label = QLabel("FarDriver: scanning...")
        self.status_label.setFont(QFont("Monospace", 8))
        self.status_label.setStyleSheet("color: #7888aa;")
        self.status_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.status_label.setFixedWidth(160)
        bottom.addWidget(self.status_label)

        right.addLayout(bottom)

        outer.addLayout(right, stretch=1)

    def update_votol(self, data):
        """Update all widgets from a VotolData instance."""
        self.rpm_gauge.set_value(data.rpm)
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
        self.ext_temp.set_temp(data.external_temp)

        self.gear_indicator.set_gear(data.gear)
        self.fault_display.set_faults(data.fault_codes)
        self.fault_display.set_state(data.state)

    def update_fardriver(self, data):
        """Update all widgets from a FarDriverData instance."""
        self.speed_gauge.set_value(int(data.speed_kmh))
        self.rpm_gauge.set_value(data.rpm)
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
        self.ext_temp.set_temp(data.motor_temp)

        self.gear_indicator.set_gear(data.gear)
        self.mode_selector.set_active_mode(data.gear_num)
        self.fault_display.set_faults(data.fault_codes)
        self.fault_display.set_state(data.state)

    def update_votol_status(self, status: str):
        """Update the VOTOL connection status text."""
        current = self.status_label.text()
        parts = current.split(" | ")
        parts[0] = f"VOTOL: {status}"
        self.status_label.setText(" | ".join(parts))

    def update_fardriver_status(self, status: str):
        """Update the FarDriver connection status text."""
        current = self.status_label.text()
        parts = current.split(" | ")
        if len(parts) > 1:
            parts[1] = f"FarDriver: {status}"
        else:
            parts.append(f"FarDriver: {status}")
        self.status_label.setText(" | ".join(parts))

    def go_fullscreen(self):
        """Enter fullscreen mode (for kiosk)."""
        self.showFullScreen()

    def keyPressEvent(self, event):
        """Allow Escape to close (useful during development)."""
        if event.key() == Qt.Key_Escape:
            self.close()
        super().keyPressEvent(event)
