"""Custom QPainter-based dashboard widgets.

All widgets use a dark theme with high-contrast colors for in-car visibility.
"""

import math

from PyQt5.QtCore import Qt, QRectF, QPointF, QTimer
from PyQt5.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QLinearGradient,
    QConicalGradient, QRadialGradient, QPainterPath, QFontMetrics,
)
from PyQt5.QtWidgets import QWidget, QSizePolicy


# --- Color Palette (Blue Theme) ---
BG_DARK = QColor(15, 30, 70)
BG_PANEL = QColor(30, 50, 100)
TEXT_PRIMARY = QColor(230, 235, 245)
TEXT_DIM = QColor(140, 160, 200)
ACCENT_BLUE = QColor(100, 200, 255)
ACCENT_GREEN = QColor(50, 220, 110)
ACCENT_YELLOW = QColor(255, 210, 50)
ACCENT_RED = QColor(255, 70, 70)
ACCENT_ORANGE = QColor(255, 150, 50)
GAUGE_BG = QColor(50, 70, 120)
NEEDLE_COLOR = QColor(255, 90, 70)


class ArcGauge(QWidget):
    """Circular arc gauge with needle — generic for km/h, RPM, etc.

    Set max_value, unit label, and number of tick marks via constructor.
    """

    def __init__(self, max_value=6000, unit="RPM", num_ticks=7, parent=None):
        super().__init__(parent)
        self.max_value = max_value
        self._unit = unit
        self._num_ticks = num_ticks
        self._value = 0
        self.setMinimumSize(160, 160)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_value(self, value):
        self._value = max(0, min(int(value), self.max_value))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        size = min(self.width(), self.height())
        cx = self.width() / 2
        cy = self.height() / 2
        radius = size * 0.42
        arc_width = size * 0.04

        # Background circle
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(BG_PANEL))
        p.drawEllipse(QPointF(cx, cy), radius + arc_width, radius + arc_width)

        # Arc background
        arc_rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
        start_angle = 225
        span_angle = -270

        pen = QPen(GAUGE_BG, arc_width, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(arc_rect, int(start_angle * 16), int(span_angle * 16))

        # Colored arc (value)
        ratio = self._value / self.max_value if self.max_value > 0 else 0
        value_span = span_angle * ratio
        if ratio < 0.6:
            arc_color = ACCENT_GREEN
        elif ratio < 0.8:
            arc_color = ACCENT_YELLOW
        else:
            arc_color = ACCENT_RED

        pen = QPen(arc_color, arc_width, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(arc_rect, int(start_angle * 16), int(value_span * 16))

        # Needle
        needle_angle_deg = start_angle + span_angle * ratio
        needle_angle = math.radians(needle_angle_deg)
        needle_len = radius * 0.75
        nx = cx + needle_len * math.cos(needle_angle)
        ny = cy - needle_len * math.sin(needle_angle)

        pen = QPen(NEEDLE_COLOR, max(2, size * 0.015), Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(cx, cy), QPointF(nx, ny))

        # Center dot
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(NEEDLE_COLOR))
        p.drawEllipse(QPointF(cx, cy), size * 0.03, size * 0.03)

        # Value text (center)
        font_big = QFont("Monospace", max(12, int(size * 0.09)), QFont.Bold)
        font_label = QFont("Monospace", max(8, int(size * 0.04)))

        p.setFont(font_big)
        p.setPen(TEXT_PRIMARY)
        p.drawText(QRectF(cx - radius, cy - size * 0.05, radius * 2, size * 0.15),
                   Qt.AlignCenter, str(self._value))

        p.setFont(font_label)
        p.setPen(TEXT_DIM)
        p.drawText(QRectF(cx - radius, cy + size * 0.08, radius * 2, size * 0.08),
                   Qt.AlignCenter, self._unit)

        # Tick marks
        p.setPen(QPen(TEXT_DIM, 1))
        tick_font = QFont("Monospace", max(6, int(size * 0.03)))
        p.setFont(tick_font)
        for i in range(self._num_ticks):
            frac = i / (self._num_ticks - 1)
            angle_deg = start_angle + span_angle * frac
            angle_rad = math.radians(angle_deg)
            inner = radius + arc_width * 0.8
            outer = radius + arc_width * 1.6
            x1 = cx + inner * math.cos(angle_rad)
            y1 = cy - inner * math.sin(angle_rad)
            x2 = cx + outer * math.cos(angle_rad)
            y2 = cy - outer * math.sin(angle_rad)
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

            label_r = radius + arc_width * 2.5
            lx = cx + label_r * math.cos(angle_rad)
            ly = cy - label_r * math.sin(angle_rad)
            val = int(self.max_value * frac)
            label_rect = QRectF(lx - 20, ly - 8, 40, 16)
            p.drawText(label_rect, Qt.AlignCenter, str(val))

        p.end()


# Backward compat alias
SpeedGauge = ArcGauge


class BatteryBar(QWidget):
    """Battery icon with fill level, SOC% and voltage.

    Uses exponential moving average to smooth SOC display.
    """

    EMA_ALPHA = 0.03  # low alpha = heavy smoothing

    def __init__(self, total_kwh=7.992, parent=None):
        super().__init__(parent)
        self._total_kwh = total_kwh
        self._soc_raw = 0
        self._soc_smooth = 0.0
        self._soc_init = False
        self._voltage = 0.0
        self.setMinimumSize(200, 60)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(70)

    def set_soc(self, soc: int):
        soc = max(0, min(100, soc))
        self._soc_raw = soc
        if not self._soc_init:
            self._soc_smooth = float(soc)
            self._soc_init = True
        else:
            self._soc_smooth += self.EMA_ALPHA * (soc - self._soc_smooth)
        self.update()

    def set_voltage(self, voltage: float):
        self._voltage = voltage
        self.update()

    @property
    def soc_display(self) -> int:
        return int(round(self._soc_smooth))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        soc = self.soc_display

        # Color based on smoothed SOC
        if soc > 50:
            color = ACCENT_GREEN
        elif soc > 25:
            color = ACCENT_YELLOW
        elif soc > 10:
            color = ACCENT_ORANGE
        else:
            color = ACCENT_RED

        # Battery icon dimensions — fat
        info_w = 120
        batt_w = w - info_w - 20
        batt_h = 50
        batt_x = 8
        batt_y = (h - batt_h) / 2
        tip_w = 10
        tip_h = 22
        corner_r = 4
        border = 2.5

        # Battery body outline
        body = QRectF(batt_x, batt_y, batt_w, batt_h)
        p.setPen(QPen(color, border, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(body, corner_r, corner_r)

        # Battery positive terminal (tip on right)
        tip_x = batt_x + batt_w + 1
        tip_y = batt_y + (batt_h - tip_h) / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(color))
        p.drawRoundedRect(QRectF(tip_x, tip_y, tip_w, tip_h), 2, 2)

        # Fill inside the battery body
        inset = border + 2
        fill_max_w = batt_w - inset * 2
        fill_w = fill_max_w * soc / 100.0
        fill_rect = QRectF(batt_x + inset, batt_y + inset,
                           fill_w, batt_h - inset * 2)
        if fill_w > 0:
            p.setPen(Qt.NoPen)
            # Gradient fill: slightly lighter on top
            grad = QLinearGradient(fill_rect.topLeft(), fill_rect.bottomLeft())
            lighter = QColor(color)
            lighter.setAlpha(200)
            grad.setColorAt(0, color)
            grad.setColorAt(0.5, lighter)
            grad.setColorAt(1, color)
            p.setBrush(QBrush(grad))
            p.drawRoundedRect(fill_rect, 2, 2)

        # SOC%, kWh remaining, and voltage text
        text_x = batt_x + batt_w + tip_w + 10
        remaining_kwh = soc / 100.0 * self._total_kwh

        font_pct = QFont("Monospace", 14, QFont.Bold)
        font_v = QFont("Monospace", 10)

        # Top line: "72%  5.8kWh"
        p.setFont(font_pct)
        p.setPen(color)
        p.drawText(QRectF(text_x, 2, info_w, h / 3),
                   Qt.AlignLeft | Qt.AlignVCenter, f"{soc}%")

        p.setFont(font_v)
        p.setPen(ACCENT_BLUE)
        p.drawText(QRectF(text_x + 50, 2, info_w - 50, h / 3),
                   Qt.AlignLeft | Qt.AlignVCenter, f"{remaining_kwh:.1f}kWh")

        # Bottom line: voltage
        p.setFont(font_v)
        p.setPen(TEXT_DIM)
        p.drawText(QRectF(text_x, h / 3 + 4, info_w, h / 3),
                   Qt.AlignLeft | Qt.AlignVCenter, f"{self._voltage:.1f}V")

        p.end()


class TempIndicator(QWidget):
    """Temperature display with warning colors."""

    def __init__(self, label="Temp", parent=None):
        super().__init__(parent)
        self._label = label
        self._temp = 0
        self._warn_threshold = 70
        self._crit_threshold = 85
        self.setMinimumSize(80, 50)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.setFixedHeight(50)

    def set_temp(self, temp: int):
        self._temp = temp
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()

        # Color based on temperature
        if self._temp >= self._crit_threshold:
            color = ACCENT_RED
        elif self._temp >= self._warn_threshold:
            color = ACCENT_ORANGE
        else:
            color = ACCENT_GREEN

        if h <= 38:
            # Compact single-line layout for header use: "Controller: 45°C"
            font = QFont("Monospace", 11, QFont.Bold)
            p.setFont(font)
            p.setPen(TEXT_DIM)
            label_w = w * 0.45
            p.drawText(QRectF(4, 0, label_w, h), Qt.AlignVCenter | Qt.AlignRight,
                       f"{self._label}:")
            p.setPen(color)
            p.drawText(QRectF(label_w + 4, 0, w - label_w - 8, h),
                       Qt.AlignVCenter | Qt.AlignLeft, f"{self._temp}\u00b0C")
        else:
            # Two-line layout (label on top, value below)
            font_label = QFont("Monospace", 9)
            p.setFont(font_label)
            p.setPen(TEXT_DIM)
            p.drawText(QRectF(0, 0, w, 18), Qt.AlignCenter, self._label)

            font_val = QFont("Monospace", 16, QFont.Bold)
            p.setFont(font_val)
            p.setPen(color)
            p.drawText(QRectF(0, 16, w, 30), Qt.AlignCenter, f"{self._temp}\u00b0C")

        p.end()


class GearIndicator(QWidget):
    """Shows current gear as a large label: SPORT / NEUTRAL / REVERSE."""

    GEAR_NAMES = {"F": "SPORT", "N": "NEUTRAL", "R": "REVERSE"}
    GEAR_COLORS = {"F": ACCENT_GREEN, "N": ACCENT_BLUE, "R": ACCENT_RED}

    def __init__(self, parent=None):
        super().__init__(parent)
        self._gear = "N"
        self.setMinimumSize(140, 44)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.setFixedHeight(48)

    def set_gear(self, gear: str):
        self._gear = gear.upper() if gear else "N"
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        rect = QRectF(0, 0, w, h)

        color = self.GEAR_COLORS.get(self._gear, ACCENT_BLUE)
        name = self.GEAR_NAMES.get(self._gear, self._gear)

        # Rounded background
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(color))
        p.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 8, 8)

        # Gear name text
        font = QFont("Monospace", 18, QFont.Bold)
        p.setFont(font)
        p.setPen(QColor(255, 255, 255))
        p.drawText(rect, Qt.AlignCenter, name)

        p.end()


class FaultDisplay(QWidget):
    """Text area showing active fault codes."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._faults = []
        self._state = "IDLE"
        self.setMinimumSize(200, 40)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    def set_faults(self, faults: list):
        self._faults = faults
        self.update()

    def set_state(self, state: str):
        self._state = state
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()

        # Background
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(BG_PANEL))
        p.drawRoundedRect(QRectF(0, 0, w, h), 6, 6)

        font_label = QFont("Monospace", 9)
        font_val = QFont("Monospace", 10, QFont.Bold)

        if h <= 38:
            # Compact single-line: "State: IDLE  |  Faults: None"
            state_color = ACCENT_RED if self._state == "FAULT" else ACCENT_GREEN
            p.setFont(font_val)
            p.setPen(state_color)
            text = self._state
            if self._faults:
                fault_text = ", ".join(self._faults[:2])
                if len(self._faults) > 2:
                    fault_text += "..."
                text += f"  {fault_text}"
            p.drawText(QRectF(8, 0, w - 16, h), Qt.AlignVCenter | Qt.AlignLeft, text)
        else:
            # Two-line layout
            p.setFont(font_label)
            p.setPen(TEXT_DIM)
            p.drawText(QRectF(8, 4, w - 16, 16), Qt.AlignLeft, "State:")

            state_color = ACCENT_RED if self._state == "FAULT" else ACCENT_GREEN
            p.setFont(font_val)
            p.setPen(state_color)
            p.drawText(QRectF(55, 4, w - 60, 16), Qt.AlignLeft, self._state)

            p.setFont(font_label)
            p.setPen(TEXT_DIM)
            p.drawText(QRectF(8, 22, w - 16, 16), Qt.AlignLeft, "Faults:")

            if self._faults:
                p.setFont(font_val)
                p.setPen(ACCENT_RED)
                fault_text = ", ".join(self._faults[:3])
                if len(self._faults) > 3:
                    fault_text += f" (+{len(self._faults) - 3})"
                p.drawText(QRectF(55, 22, w - 60, 16), Qt.AlignLeft, fault_text)
            else:
                p.setFont(font_val)
                p.setPen(ACCENT_GREEN)
                p.drawText(QRectF(55, 22, w - 60, 16), Qt.AlignLeft, "None")

        p.end()


class ValueDisplay(QWidget):
    """Generic large-number display for voltage, current, watts, etc.

    Supports vertical=True for sidebar stacking (taller, centered layout).
    """

    def __init__(self, label="Value", unit="", vertical=False, parent=None):
        super().__init__(parent)
        self._label = label
        self._unit = unit
        self._value = "0"
        self._color = TEXT_PRIMARY
        self._vertical = vertical
        if vertical:
            self.setMinimumSize(80, 70)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        else:
            self.setMinimumSize(90, 55)
            self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            self.setFixedHeight(58)

    def set_value(self, value, color=None):
        if isinstance(value, float):
            self._value = f"{value:.1f}"
        else:
            self._value = str(value)
        if color:
            self._color = color
        else:
            self._color = TEXT_PRIMARY
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()

        # Background
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(BG_PANEL))
        p.drawRoundedRect(QRectF(0, 0, w, h), 6, 6)

        if self._vertical:
            # Vertical sidebar layout: value big + unit below
            font_val = QFont("Monospace", 16, QFont.Bold)
            font_unit = QFont("Monospace", 9)

            p.setFont(font_val)
            p.setPen(self._color)
            p.drawText(QRectF(0, 4, w, h * 0.55), Qt.AlignCenter | Qt.AlignBottom,
                       self._value)

            p.setFont(font_unit)
            p.setPen(TEXT_DIM)
            p.drawText(QRectF(0, h * 0.55, w, h * 0.35), Qt.AlignCenter | Qt.AlignTop,
                       self._unit)
        else:
            # Horizontal layout (original)
            font_label = QFont("Monospace", 9)
            p.setFont(font_label)
            p.setPen(TEXT_DIM)
            p.drawText(QRectF(0, 2, w, 16), Qt.AlignCenter, self._label)

            font_val = QFont("Monospace", 18, QFont.Bold)
            p.setFont(font_val)
            p.setPen(self._color)
            display = f"{self._value}{self._unit}"
            p.drawText(QRectF(0, 18, w, 36), Qt.AlignCenter, display)

        p.end()


class UsageGauge(QWidget):
    """Arc gauge showing cumulative energy usage in kWh."""

    def __init__(self, max_kwh=10.0, parent=None):
        super().__init__(parent)
        self._max_kwh = max_kwh
        self._kwh = 0.0
        self._cumulative_wh = 0.0
        self.setMinimumSize(80, 80)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def add_energy(self, power_w: float, dt_s: float):
        """Accumulate energy from power reading."""
        if dt_s > 0 and power_w > 0:
            self._cumulative_wh += power_w * dt_s / 3600.0
            self._kwh = self._cumulative_wh / 1000.0
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        size = min(self.width(), self.height())
        cx = self.width() / 2
        cy = self.height() / 2
        radius = size * 0.35
        arc_w = size * 0.05

        # Color based on usage level
        ratio = min(self._kwh / self._max_kwh, 1.0) if self._max_kwh > 0 else 0
        if ratio < 0.5:
            color = ACCENT_GREEN
        elif ratio < 0.75:
            color = ACCENT_YELLOW
        else:
            color = ACCENT_ORANGE

        # Arc background
        arc_rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
        start_angle = 225
        span_angle = -270

        pen = QPen(GAUGE_BG, arc_w, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(arc_rect, int(start_angle * 16), int(span_angle * 16))

        # Colored arc
        value_span = span_angle * ratio
        pen = QPen(color, arc_w, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(arc_rect, int(start_angle * 16), int(value_span * 16))

        # kWh value
        font_val = QFont("Monospace", max(10, int(size * 0.12)), QFont.Bold)
        p.setFont(font_val)
        p.setPen(color)
        if self._kwh < 10:
            text = f"{self._kwh:.2f}"
        else:
            text = f"{self._kwh:.1f}"
        p.drawText(QRectF(cx - radius, cy - size * 0.12, radius * 2, size * 0.22),
                   Qt.AlignCenter, text)

        # Label
        font_label = QFont("Monospace", max(6, int(size * 0.07)))
        p.setFont(font_label)
        p.setPen(TEXT_DIM)
        p.drawText(QRectF(cx - radius, cy + size * 0.08, radius * 2, size * 0.14),
                   Qt.AlignCenter, "kWh")

        p.end()


class TempGauge(QWidget):
    """Small arc gauge for temperature (controller / motor)."""

    def __init__(self, label="Temp", max_temp=120, parent=None):
        super().__init__(parent)
        self._label = label
        self._max_temp = max_temp
        self._temp = 0
        self._warn = 70
        self._crit = 85
        self.setMinimumSize(80, 80)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_temp(self, temp: int):
        self._temp = max(0, min(temp, self._max_temp))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        size = min(self.width(), self.height())
        cx = self.width() / 2
        cy = self.height() / 2
        radius = size * 0.35
        arc_w = size * 0.05

        # Color based on temp
        if self._temp >= self._crit:
            color = ACCENT_RED
        elif self._temp >= self._warn:
            color = ACCENT_ORANGE
        else:
            color = ACCENT_GREEN

        # Arc background
        arc_rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
        start_angle = 225
        span_angle = -270

        pen = QPen(GAUGE_BG, arc_w, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(arc_rect, int(start_angle * 16), int(span_angle * 16))

        # Colored arc (value)
        ratio = self._temp / self._max_temp if self._max_temp > 0 else 0
        value_span = span_angle * ratio
        pen = QPen(color, arc_w, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(arc_rect, int(start_angle * 16), int(value_span * 16))

        # Temperature value
        font_val = QFont("Monospace", max(10, int(size * 0.14)), QFont.Bold)
        p.setFont(font_val)
        p.setPen(color)
        p.drawText(QRectF(cx - radius, cy - size * 0.12, radius * 2, size * 0.22),
                   Qt.AlignCenter, f"{self._temp}\u00b0")

        # Label below
        font_label = QFont("Monospace", max(6, int(size * 0.07)))
        p.setFont(font_label)
        p.setPen(TEXT_DIM)
        p.drawText(QRectF(cx - radius, cy + size * 0.08, radius * 2, size * 0.14),
                   Qt.AlignCenter, self._label)

        p.end()


class BigSpeedDisplay(QWidget):
    """Large speed digits with small km/h label below."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._speed = 0
        self.setMinimumSize(120, 120)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_value(self, speed: int):
        self._speed = max(0, min(speed, 999))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        cx = w / 2
        cy = h / 2

        # Big speed number
        font_size = max(28, int(min(w, h) * 0.38))
        font = QFont("Monospace", font_size, QFont.Bold)
        p.setFont(font)
        p.setPen(TEXT_PRIMARY)
        speed_rect = QRectF(0, cy - font_size * 0.7, w, font_size * 1.2)
        p.drawText(speed_rect, Qt.AlignCenter, str(self._speed))

        # "km/h" label
        label_font = QFont("Monospace", max(9, int(min(w, h) * 0.07)))
        p.setFont(label_font)
        p.setPen(TEXT_DIM)
        label_rect = QRectF(0, cy + font_size * 0.45, w, 20)
        p.drawText(label_rect, Qt.AlignCenter, "km/h")

        p.end()


class AmperageBar(QWidget):
    """Animated horizontal bar showing current draw.

    Blue (regen/idle) → Green (low) → Yellow (mid) → Red (max).
    Includes a subtle animated glow pulse.
    """

    def __init__(self, max_amps=200.0, parent=None):
        super().__init__(parent)
        self._amps = 0.0
        self._max_amps = max_amps
        self._glow_phase = 0.0
        self.setMinimumSize(100, 20)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(24)

        # Animation timer for glow pulse
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(50)  # 20 fps

    def _tick(self):
        self._glow_phase += 0.15
        if self._glow_phase > math.pi * 2:
            self._glow_phase -= math.pi * 2
        self.update()

    def set_amps(self, amps: float):
        self._amps = amps
        self.update()

    def _color_for_amps(self, amps: float) -> QColor:
        ratio = abs(amps) / self._max_amps if self._max_amps > 0 else 0
        if amps < 0:
            return ACCENT_BLUE
        if ratio < 0.05:
            return ACCENT_BLUE
        if ratio < 0.3:
            # Blend blue → green
            t = ratio / 0.3
            return QColor(
                int(ACCENT_BLUE.red() + t * (ACCENT_GREEN.red() - ACCENT_BLUE.red())),
                int(ACCENT_BLUE.green() + t * (ACCENT_GREEN.green() - ACCENT_BLUE.green())),
                int(ACCENT_BLUE.blue() + t * (ACCENT_GREEN.blue() - ACCENT_BLUE.blue())),
            )
        if ratio < 0.6:
            # Blend green → yellow
            t = (ratio - 0.3) / 0.3
            return QColor(
                int(ACCENT_GREEN.red() + t * (ACCENT_YELLOW.red() - ACCENT_GREEN.red())),
                int(ACCENT_GREEN.green() + t * (ACCENT_YELLOW.green() - ACCENT_GREEN.green())),
                int(ACCENT_GREEN.blue() + t * (ACCENT_YELLOW.blue() - ACCENT_GREEN.blue())),
            )
        # Blend yellow → red
        t = min((ratio - 0.6) / 0.4, 1.0)
        return QColor(
            int(ACCENT_YELLOW.red() + t * (ACCENT_RED.red() - ACCENT_YELLOW.red())),
            int(ACCENT_YELLOW.green() + t * (ACCENT_RED.green() - ACCENT_YELLOW.green())),
            int(ACCENT_YELLOW.blue() + t * (ACCENT_RED.blue() - ACCENT_YELLOW.blue())),
        )

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        margin = 4

        # Background track
        track = QRectF(margin, margin, w - margin * 2, h - margin * 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(GAUGE_BG))
        p.drawRoundedRect(track, h / 2, h / 2)

        # Fill width based on amps
        ratio = min(abs(self._amps) / self._max_amps, 1.0) if self._max_amps > 0 else 0
        fill_w = (w - margin * 2) * max(ratio, 0.02)  # min visible sliver
        fill_rect = QRectF(margin, margin, fill_w, h - margin * 2)

        color = self._color_for_amps(self._amps)

        # Glow pulse: modulate alpha
        glow = 0.7 + 0.3 * math.sin(self._glow_phase)
        glow_color = QColor(color)
        glow_color.setAlphaF(glow)

        # Gradient fill (left to right: color → brighter)
        grad = QLinearGradient(fill_rect.topLeft(), fill_rect.topRight())
        darker = QColor(color)
        darker.setAlphaF(0.6 * glow)
        grad.setColorAt(0, darker)
        grad.setColorAt(0.7, glow_color)
        grad.setColorAt(1, color)

        p.setBrush(QBrush(grad))
        p.drawRoundedRect(fill_rect, h / 2, h / 2)

        # Glow halo on the leading edge
        if ratio > 0.03:
            edge_x = margin + fill_w
            glow_r = (h - margin * 2) * 0.8
            radial = QRadialGradient(edge_x, h / 2, glow_r)
            halo = QColor(color)
            halo.setAlphaF(0.4 * glow)
            radial.setColorAt(0, halo)
            radial.setColorAt(1, QColor(0, 0, 0, 0))
            p.setBrush(QBrush(radial))
            p.drawEllipse(QPointF(edge_x, h / 2), glow_r, glow_r)

        p.end()


class RangeDisplay(QWidget):
    """Estimated remaining range based on average Wh/km and SOC."""

    def __init__(self, battery_wh=7992.0, parent=None):
        super().__init__(parent)
        self._battery_wh = battery_wh
        self._range_km = 0
        self._avg_whkm = 0.0
        self._cumulative_wh = 0.0
        self._cumulative_km = 0.0
        self._last_soc = -1
        self.setMinimumSize(80, 60)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.setFixedHeight(70)

    def update_data(self, soc: int, speed_kmh: float, power_w: float, dt_s: float):
        """Call on each FarDriver update.

        Args:
            soc: battery SOC percentage (0-100)
            speed_kmh: current speed (already corrected by speed factor)
            power_w: current power consumption in watts
            dt_s: time since last update in seconds
        """
        if dt_s <= 0 or speed_kmh < 1.0:
            self._update_range(soc)
            return

        wh = power_w * dt_s / 3600.0
        km = speed_kmh * dt_s / 3600.0

        self._cumulative_wh += abs(wh)
        self._cumulative_km += km

        if self._cumulative_km > 0.05:
            self._avg_whkm = self._cumulative_wh / self._cumulative_km

        self._update_range(soc)

    def _update_range(self, soc: int):
        self._last_soc = soc
        remaining_wh = soc / 100.0 * self._battery_wh
        if self._avg_whkm > 0:
            self._range_km = int(remaining_wh / self._avg_whkm)
        else:
            self._range_km = 0
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()

        font = QFont("Monospace", 20, QFont.Bold)
        p.setFont(font)

        if self._avg_whkm > 0:
            p.setPen(ACCENT_BLUE)
            p.drawText(QRectF(4, 0, w - 8, h), Qt.AlignVCenter | Qt.AlignCenter,
                       f"~{self._range_km} km")
        else:
            p.setPen(TEXT_DIM)
            p.drawText(QRectF(4, 0, w - 8, h), Qt.AlignVCenter | Qt.AlignCenter,
                       "--- km")

        p.end()


class OdometerDisplay(QWidget):
    """Shows total km, trip km, session time, and total operating hours."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._total_km = 0.0
        self._session_km = 0.0
        self._session_secs = 0
        self._total_hours = 0.0
        self.setMinimumSize(280, 40)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(48)

    def set_values(self, total_km: float, session_km: float,
                   session_secs: int, total_hours: float):
        self._total_km = total_km
        self._session_km = session_km
        self._session_secs = session_secs
        self._total_hours = total_hours
        self.update()

    @staticmethod
    def _fmt_time(secs: int) -> str:
        h = secs // 3600
        m = (secs % 3600) // 60
        return f"{h}:{m:02d}"

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()

        # Background
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(BG_PANEL))
        p.drawRoundedRect(QRectF(0, 0, w, h), 6, 6)

        col_w = w / 4
        font_label = QFont("Monospace", 7)
        font_val = QFont("Monospace", 11, QFont.Bold)

        cols = [
            ("Total", f"{self._total_km:.1f}km", TEXT_PRIMARY),
            ("Trip", f"{self._session_km:.1f}km", ACCENT_BLUE),
            ("Session", self._fmt_time(self._session_secs), ACCENT_BLUE),
            ("Hours", f"{self._total_hours:.1f}h", TEXT_PRIMARY),
        ]

        for i, (label, value, color) in enumerate(cols):
            x = i * col_w + 6

            p.setFont(font_label)
            p.setPen(TEXT_DIM)
            p.drawText(QRectF(x, 2, col_w - 8, 16),
                       Qt.AlignLeft | Qt.AlignVCenter, label)

            p.setFont(font_val)
            p.setPen(color)
            p.drawText(QRectF(x, 18, col_w - 8, 26),
                       Qt.AlignLeft | Qt.AlignVCenter, value)
