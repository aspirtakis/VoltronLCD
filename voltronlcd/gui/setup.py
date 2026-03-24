"""Setup/calibration overlay with speed factor slider.

Touch-friendly full-screen page for adjusting speed and RPM correction
factor to account for differential ratio or wheel size mismatch.
Factor is saved to disk and persists across reboots.
"""

import json
import logging
import os

from PyQt5.QtCore import Qt, QRectF, pyqtSignal
from PyQt5.QtGui import QPainter, QFont, QPen, QBrush
from PyQt5.QtWidgets import QWidget

from voltronlcd.gui.widgets import (
    BG_DARK, BG_PANEL, TEXT_PRIMARY, TEXT_DIM,
    ACCENT_BLUE, ACCENT_GREEN, ACCENT_RED, GAUGE_BG,
)

log = logging.getLogger(__name__)

CALIBRATION_FILE = "/opt/voltronlcd/calibration.json"

# Layout
HEADER_H = 48
SLIDER_Y = 200
SLIDER_H = 60
TRACK_H = 12

# Factor range: 0.30 to 3.00
FACTOR_MIN = 0.30
FACTOR_MAX = 3.00
FACTOR_DEFAULT = 0.39


def load_calibration() -> float:
    """Load speed factor from disk."""
    try:
        with open(CALIBRATION_FILE, "r") as f:
            data = json.load(f)
            factor = float(data.get("speed_factor", FACTOR_DEFAULT))
            log.info("Loaded speed_factor=%.2f from %s", factor, CALIBRATION_FILE)
            return factor
    except (FileNotFoundError, json.JSONDecodeError, ValueError):
        return FACTOR_DEFAULT


def save_calibration(factor: float):
    """Save speed factor to disk."""
    os.makedirs(os.path.dirname(CALIBRATION_FILE), exist_ok=True)
    with open(CALIBRATION_FILE, "w") as f:
        json.dump({"speed_factor": round(factor, 2)}, f)
    log.info("Saved speed_factor=%.2f to %s", factor, CALIBRATION_FILE)


class SetupButton(QWidget):
    """Small gear button for the dashboard bottom row."""

    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(56, 48)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        # Background
        p.setPen(QPen(ACCENT_BLUE, 2))
        p.setBrush(QBrush(BG_PANEL))
        p.drawRoundedRect(2, 2, w - 4, h - 4, 6, 6)

        # Gear icon (simple)
        cx, cy = w // 2, h // 2
        p.setPen(QPen(ACCENT_BLUE, 2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(cx - 8, cy - 8, 16, 16)
        p.drawEllipse(cx - 3, cy - 3, 6, 6)
        # Gear teeth (4 lines)
        for angle in [0, 90, 45, 135]:
            import math
            rad = math.radians(angle)
            x1 = cx + int(8 * math.cos(rad))
            y1 = cy + int(8 * math.sin(rad))
            x2 = cx + int(12 * math.cos(rad))
            y2 = cy + int(12 * math.sin(rad))
            p.drawLine(x1, y1, x2, y2)
            # Opposite side
            p.drawLine(cx - (x1 - cx), cy - (y1 - cy), cx - (x2 - cx), cy - (y2 - cy))

        p.end()

    def mousePressEvent(self, event):
        self.clicked.emit()


class SetupView(QWidget):
    """Full-screen setup/calibration overlay."""

    back_requested = pyqtSignal()
    factor_changed = pyqtSignal(float)  # emitted on Save

    def __init__(self, parent=None):
        super().__init__(parent)
        self._factor = load_calibration()
        self._dragging = False
        self._live_speed = 0.0    # raw speed from decoder
        self._live_rpm = 0

    @property
    def factor(self):
        return self._factor

    def set_live_data(self, speed_kmh, rpm):
        """Update live speed/RPM for preview."""
        self._live_speed = speed_kmh
        self._live_rpm = rpm
        if self.isVisible():
            self.update()

    # --- Painting ---

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        # Background
        p.fillRect(0, 0, w, h, BG_DARK)

        self._draw_header(p, w)
        self._draw_info(p, w)
        self._draw_slider(p, w)
        self._draw_preview(p, w, h)
        self._draw_buttons(p, w, h)

        p.end()

    def _draw_header(self, p, w):
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(BG_PANEL))
        p.drawRect(0, 0, w, HEADER_H)

        # Back button
        p.setPen(QPen(ACCENT_BLUE, 2))
        p.setFont(QFont("Monospace", 13, QFont.Bold))
        p.drawText(QRectF(8, 0, 80, HEADER_H), Qt.AlignVCenter | Qt.AlignLeft, "< Back")

        # Title
        p.setPen(QPen(TEXT_PRIMARY))
        p.setFont(QFont("Monospace", 15, QFont.Bold))
        p.drawText(QRectF(0, 0, w, HEADER_H), Qt.AlignCenter, "Speed Calibration")

    def _draw_info(self, p, w):
        y = 70
        p.setPen(QPen(TEXT_DIM))
        p.setFont(QFont("Monospace", 11))
        p.drawText(QRectF(20, y, w - 40, 30), Qt.AlignCenter,
                   "Adjust the factor to match your real speed.")
        y += 30
        p.drawText(QRectF(20, y, w - 40, 30), Qt.AlignCenter,
                   "If dashboard shows 50 but real speed is 40, set factor to 0.80")

        # Current factor display
        y += 50
        p.setPen(QPen(ACCENT_BLUE))
        p.setFont(QFont("Monospace", 28, QFont.Bold))
        p.drawText(QRectF(0, y, w, 50), Qt.AlignCenter, f"{self._factor:.2f}x")

    def _draw_slider(self, p, w):
        margin = 40
        track_x = margin
        track_w = w - margin * 2
        track_y = SLIDER_Y + (SLIDER_H - TRACK_H) // 2

        # Track background
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(GAUGE_BG))
        p.drawRoundedRect(track_x, track_y, track_w, TRACK_H, 6, 6)

        # Filled portion
        frac = (self._factor - FACTOR_MIN) / (FACTOR_MAX - FACTOR_MIN)
        fill_w = int(track_w * frac)
        p.setBrush(QBrush(ACCENT_BLUE))
        p.drawRoundedRect(track_x, track_y, fill_w, TRACK_H, 6, 6)

        # Thumb
        thumb_x = track_x + fill_w
        thumb_y = SLIDER_Y + SLIDER_H // 2
        p.setPen(QPen(TEXT_PRIMARY, 2))
        p.setBrush(QBrush(ACCENT_BLUE))
        p.drawEllipse(thumb_x - 16, thumb_y - 16, 32, 32)

        # Labels
        p.setPen(QPen(TEXT_DIM))
        p.setFont(QFont("Monospace", 9))
        p.drawText(QRectF(track_x, SLIDER_Y + SLIDER_H + 4, 60, 20),
                   Qt.AlignLeft, f"{FACTOR_MIN:.1f}x")
        p.drawText(QRectF(track_x + track_w - 60, SLIDER_Y + SLIDER_H + 4, 60, 20),
                   Qt.AlignRight, f"{FACTOR_MAX:.1f}x")
        # 1.00 marker
        one_x = track_x + int(track_w * (1.0 - FACTOR_MIN) / (FACTOR_MAX - FACTOR_MIN))
        p.setPen(QPen(TEXT_DIM, 1))
        p.drawLine(one_x, track_y - 4, one_x, track_y + TRACK_H + 4)
        p.drawText(QRectF(one_x - 20, SLIDER_Y + SLIDER_H + 4, 40, 20),
                   Qt.AlignCenter, "1.0x")

    def _draw_preview(self, p, w, h):
        y = 310
        p.setPen(QPen(TEXT_DIM))
        p.setFont(QFont("Monospace", 11))
        p.drawText(QRectF(0, y, w, 24), Qt.AlignCenter, "Live preview:")

        y += 30
        raw_speed = self._live_speed
        adj_speed = raw_speed * self._factor
        raw_rpm = self._live_rpm
        adj_rpm = int(raw_rpm * self._factor)

        # Raw vs adjusted
        p.setFont(QFont("Monospace", 16, QFont.Bold))
        col_w = w // 2

        # Speed
        p.setPen(QPen(TEXT_DIM))
        p.drawText(QRectF(0, y, col_w, 30), Qt.AlignCenter,
                   f"Raw: {raw_speed:.0f} km/h")
        p.setPen(QPen(ACCENT_GREEN))
        p.drawText(QRectF(0, y + 34, col_w, 30), Qt.AlignCenter,
                   f"Adj: {adj_speed:.0f} km/h")

        # RPM
        p.setPen(QPen(TEXT_DIM))
        p.drawText(QRectF(col_w, y, col_w, 30), Qt.AlignCenter,
                   f"Raw: {raw_rpm} RPM")
        p.setPen(QPen(ACCENT_GREEN))
        p.drawText(QRectF(col_w, y + 34, col_w, 30), Qt.AlignCenter,
                   f"Adj: {adj_rpm} RPM")

    def _draw_buttons(self, p, w, h):
        btn_y = h - 70
        btn_h = 50
        btn_w = 160

        # Reset button
        rx = w // 2 - btn_w - 20
        p.setPen(QPen(ACCENT_BLUE, 2))
        p.setBrush(QBrush(BG_PANEL))
        p.drawRoundedRect(rx, btn_y, btn_w, btn_h, 8, 8)
        p.setPen(QPen(ACCENT_BLUE))
        p.setFont(QFont("Monospace", 14, QFont.Bold))
        p.drawText(QRectF(rx, btn_y, btn_w, btn_h), Qt.AlignCenter, "Reset 1.0x")

        # Save button
        sx = w // 2 + 20
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(ACCENT_GREEN))
        p.drawRoundedRect(sx, btn_y, btn_w, btn_h, 8, 8)
        p.setPen(QPen(BG_DARK))
        p.drawText(QRectF(sx, btn_y, btn_w, btn_h), Qt.AlignCenter, "Save")

    # --- Touch handling ---

    def _slider_rect(self):
        margin = 40
        return margin, SLIDER_Y, self.width() - margin * 2, SLIDER_H

    def _factor_from_x(self, x):
        margin = 40
        track_w = self.width() - margin * 2
        frac = (x - margin) / track_w
        frac = max(0.0, min(1.0, frac))
        return round(FACTOR_MIN + frac * (FACTOR_MAX - FACTOR_MIN), 2)

    def mousePressEvent(self, event):
        x, y = event.x(), event.y()
        w, h = self.width(), self.height()

        # Header - Back button
        if y < HEADER_H and x < 100:
            self.back_requested.emit()
            return

        # Slider area
        sx, sy, sw, sh = self._slider_rect()
        if sy - 20 <= y <= sy + sh + 20:
            self._dragging = True
            self._factor = self._factor_from_x(x)
            self.update()
            return

        # Buttons
        btn_y = h - 70
        btn_h = 50
        btn_w = 160

        if btn_y <= y <= btn_y + btn_h:
            rx = w // 2 - btn_w - 20
            sx_btn = w // 2 + 20

            if rx <= x <= rx + btn_w:
                # Reset
                self._factor = FACTOR_DEFAULT
                self.update()
            elif sx_btn <= x <= sx_btn + btn_w:
                # Save
                save_calibration(self._factor)
                self.factor_changed.emit(self._factor)
                self.back_requested.emit()

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._factor = self._factor_from_x(event.x())
            self.update()

    def mouseReleaseEvent(self, event):
        self._dragging = False
