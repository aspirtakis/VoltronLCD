"""Reverse camera view widget.

Captures video from a USB capture dongle via OpenCV and displays it
fullscreen with a telemetry overlay bar at the bottom.

The view auto-starts capture when shown and stops when hidden.
Tap anywhere to emit back_requested signal (manual return to dashboard).
"""

import logging

from PyQt5.QtCore import Qt, QTimer, QRectF, pyqtSignal
from PyQt5.QtGui import QPainter, QImage, QFont, QColor, QBrush, QPen
from PyQt5.QtWidgets import QWidget, QSizePolicy

from voltronlcd.config import CAMERA_DEVICE, CAMERA_FPS, SCREEN_WIDTH, SCREEN_HEIGHT
from voltronlcd.gui.widgets import BG_DARK, TEXT_PRIMARY, ACCENT_BLUE, ACCENT_RED

log = logging.getLogger(__name__)


class CameraView(QWidget):
    """Fullscreen camera view with telemetry overlay."""

    back_requested = pyqtSignal()

    def __init__(self, device=CAMERA_DEVICE, parent=None):
        super().__init__(parent)
        self._device = device
        self._cap = None
        self._frame = None  # QImage
        self._overlay_voltage = 0.0
        self._overlay_soc = 0
        self._overlay_speed = 0
        self.setMinimumSize(SCREEN_WIDTH, SCREEN_HEIGHT)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._grab_frame)

    def start_capture(self):
        """Open camera device and start frame grabbing."""
        if self._cap is not None:
            return
        try:
            import cv2
            self._cap = cv2.VideoCapture(self._device)
            if not self._cap.isOpened():
                log.warning("Camera: failed to open %s", self._device)
                self._cap = None
                return
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, SCREEN_WIDTH)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, SCREEN_HEIGHT)
            self._timer.start(1000 // CAMERA_FPS)
            log.info("Camera: started on %s", self._device)
        except ImportError:
            log.warning("Camera: opencv not available")
        except Exception as e:
            log.error("Camera: error opening %s: %s", self._device, e)
            self._cap = None

    def stop_capture(self):
        """Stop frame grabbing and release camera."""
        self._timer.stop()
        if self._cap is not None:
            self._cap.release()
            self._cap = None
            self._frame = None
            log.info("Camera: stopped")
        self.update()

    def set_overlay(self, voltage: float = 0.0, soc: int = 0, speed: int = 0):
        """Update the telemetry overlay values."""
        self._overlay_voltage = voltage
        self._overlay_soc = soc
        self._overlay_speed = speed

    def _grab_frame(self):
        """Grab a frame from OpenCV and trigger repaint."""
        if self._cap is None:
            return
        import cv2
        ret, frame = self._cap.read()
        if not ret:
            return
        # Convert BGR → RGB
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = frame.shape
        self._frame = QImage(frame.data, w, h, ch * w, QImage.Format_RGB888).copy()
        self.update()

    def showEvent(self, event):
        """Auto-start capture when widget becomes visible."""
        super().showEvent(event)
        self.start_capture()

    def hideEvent(self, event):
        """Auto-stop capture when widget becomes hidden."""
        super().hideEvent(event)
        self.stop_capture()

    def mousePressEvent(self, event):
        """Tap anywhere to go back to dashboard."""
        self.back_requested.emit()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()

        if self._frame:
            # Draw camera frame scaled to widget
            p.drawImage(QRectF(0, 0, w, h), self._frame)
        else:
            # No camera — dark background with message
            p.fillRect(0, 0, w, h, BG_DARK)
            font = QFont("Monospace", 16)
            p.setFont(font)
            p.setPen(TEXT_PRIMARY)
            p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, "Camera not available")

        # Semi-transparent overlay bar at bottom
        bar_h = 40
        bar_y = h - bar_h
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(15, 30, 70, 180)))
        p.drawRect(QRectF(0, bar_y, w, bar_h))

        # Overlay text
        font = QFont("Monospace", 14, QFont.Bold)
        p.setFont(font)
        p.setPen(TEXT_PRIMARY)

        margin = 16
        p.drawText(
            QRectF(margin, bar_y, w / 3, bar_h),
            Qt.AlignVCenter | Qt.AlignLeft,
            f"{self._overlay_voltage:.1f}V"
        )
        p.drawText(
            QRectF(w / 3, bar_y, w / 3, bar_h),
            Qt.AlignVCenter | Qt.AlignCenter,
            f"SOC: {self._overlay_soc}%"
        )
        p.setPen(ACCENT_BLUE)
        p.drawText(
            QRectF(2 * w / 3, bar_y, w / 3 - margin, bar_h),
            Qt.AlignVCenter | Qt.AlignRight,
            f"{self._overlay_speed} km/h"
        )

        # "REVERSE" indicator
        p.setPen(ACCENT_RED)
        font_rev = QFont("Monospace", 12, QFont.Bold)
        p.setFont(font_rev)
        p.drawText(QRectF(0, 4, w, 24), Qt.AlignCenter, "REVERSE")

        p.end()
