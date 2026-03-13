"""Custom QPainter-based dashboard widgets.

All widgets use a dark theme with high-contrast colors for in-car visibility.
"""

import math

from PyQt5.QtCore import Qt, QRectF, QPointF, pyqtSignal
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
    """Segmented battery bar with SOC% and voltage shown inline."""

    NUM_SEGMENTS = 10

    def __init__(self, parent=None):
        super().__init__(parent)
        self._soc = 0
        self._voltage = 0.0
        self.setMinimumSize(200, 40)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(50)

    def set_soc(self, soc: int):
        self._soc = max(0, min(100, soc))
        self.update()

    def set_voltage(self, voltage: float):
        self._voltage = voltage
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()

        # Layout: [segments area] [info text area]
        info_w = 120
        seg_area_w = w - info_w - 12
        seg_y = (h - 26) / 2
        seg_h = 26
        gap = 3
        seg_w = (seg_area_w - gap * (self.NUM_SEGMENTS - 1)) / self.NUM_SEGMENTS

        # Determine color
        if self._soc > 50:
            color = ACCENT_GREEN
        elif self._soc > 25:
            color = ACCENT_YELLOW
        elif self._soc > 10:
            color = ACCENT_ORANGE
        else:
            color = ACCENT_RED

        filled = int(self._soc / 100.0 * self.NUM_SEGMENTS + 0.5)

        for i in range(self.NUM_SEGMENTS):
            x = 6 + i * (seg_w + gap)
            rect = QRectF(x, seg_y, seg_w, seg_h)
            p.setPen(Qt.NoPen)
            if i < filled:
                p.setBrush(QBrush(color))
            else:
                p.setBrush(QBrush(GAUGE_BG))
            p.drawRoundedRect(rect, 3, 3)

        # SOC% and voltage text to the right of segments
        text_x = seg_area_w + 10
        font_pct = QFont("Monospace", 14, QFont.Bold)
        font_v = QFont("Monospace", 10)

        p.setFont(font_pct)
        p.setPen(color)
        p.drawText(QRectF(text_x, 2, info_w, h / 2), Qt.AlignLeft | Qt.AlignVCenter,
                   f"{self._soc}%")

        p.setFont(font_v)
        p.setPen(TEXT_DIM)
        p.drawText(QRectF(text_x, h / 2, info_w, h / 2 - 2), Qt.AlignLeft | Qt.AlignVCenter,
                   f"{self._voltage:.1f}V")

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
    """Shows F/N/R with active state highlighted."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._gear = "N"
        self.setMinimumSize(70, 80)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setFixedSize(80, 90)

    def set_gear(self, gear: str):
        self._gear = gear.upper() if gear else "N"
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        gears = ["F", "N", "R"]
        item_h = h / len(gears)

        font = QFont("Monospace", 14, QFont.Bold)
        p.setFont(font)

        for i, g in enumerate(gears):
            y = i * item_h
            rect = QRectF(4, y + 2, w - 8, item_h - 4)

            if g == self._gear:
                # Active gear: highlighted background
                if g == "R":
                    bg = ACCENT_RED
                elif g == "F":
                    bg = ACCENT_GREEN
                else:
                    bg = ACCENT_BLUE
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(bg))
                p.drawRoundedRect(rect, 6, 6)
                p.setPen(QColor(255, 255, 255))
            else:
                # Inactive: dim
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(BG_PANEL))
                p.drawRoundedRect(rect, 6, 6)
                p.setPen(TEXT_DIM)

            p.setFont(font)
            p.drawText(rect, Qt.AlignCenter, g)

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


class ModeSelector(QWidget):
    """Row of 4 touchscreen buttons for FarDriver speed modes 1-4."""

    mode_requested = pyqtSignal(int)  # emits 1-4

    def __init__(self, parent=None):
        super().__init__(parent)
        self._active_mode = 1
        self._num_modes = 4
        self.setMinimumSize(200, 52)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(56)

    def set_active_mode(self, mode: int):
        self._active_mode = max(1, min(mode, self._num_modes))
        self.update()

    def _button_rects(self):
        """Return list of (mode_num, QRectF) for each button."""
        w = self.width()
        h = self.height()
        spacing = 6
        btn_w = (w - spacing * (self._num_modes + 1)) / self._num_modes
        rects = []
        for i in range(self._num_modes):
            x = spacing + i * (btn_w + spacing)
            rects.append((i + 1, QRectF(x, 4, btn_w, h - 8)))
        return rects

    def mousePressEvent(self, event):
        for mode, rect in self._button_rects():
            if rect.contains(QPointF(event.x(), event.y())):
                self.set_active_mode(mode)
                self.mode_requested.emit(mode)
                return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        font = QFont("Monospace", 14, QFont.Bold)
        p.setFont(font)

        for mode, rect in self._button_rects():
            if mode == self._active_mode:
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(ACCENT_BLUE))
                p.drawRoundedRect(rect, 8, 8)
                p.setPen(QColor(255, 255, 255))
            else:
                p.setPen(QPen(ACCENT_BLUE, 2))
                p.setBrush(QBrush(BG_PANEL))
                p.drawRoundedRect(rect, 8, 8)
                p.setPen(TEXT_DIM)

            p.setFont(font)
            p.drawText(rect, Qt.AlignCenter, str(mode))

        p.end()
