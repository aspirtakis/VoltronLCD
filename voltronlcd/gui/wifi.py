"""WiFi settings overlay with on-screen keyboard.

Full-screen view for scanning, selecting, and connecting to WiFi networks.
All rendering is QPainter-based, matching the dashboard theme.
"""

from PyQt5.QtCore import Qt, QRectF, pyqtSignal, QTimer
from PyQt5.QtGui import QPainter, QColor, QFont, QPen, QBrush, QPainterPath
from PyQt5.QtWidgets import QWidget

from voltronlcd.gui.widgets import (
    BG_DARK, BG_PANEL, TEXT_PRIMARY, TEXT_DIM,
    ACCENT_BLUE, ACCENT_GREEN, ACCENT_YELLOW, ACCENT_RED,
    ACCENT_ORANGE, GAUGE_BG,
)

# Layout constants
HEADER_H = 48
ROW_H = 48
PASSWORD_BAR_H = 48
KEY_H = 44
KEY_GAP = 4
KEYBOARD_H = KEY_H * 4 + KEY_GAP * 3  # 192px

# Keyboard layouts
ROWS_LOWER = [
    list("qwertyuiop"),
    list("asdfghjkl"),
    ["shift"] + list("zxcvbnm") + ["bksp"],
    ["123", "space", "cancel", "ok"],
]
ROWS_UPPER = [
    list("QWERTYUIOP"),
    list("ASDFGHJKL"),
    ["shift"] + list("ZXCVBNM") + ["bksp"],
    ["123", "space", "cancel", "ok"],
]
ROWS_SYMBOLS = [
    list("1234567890"),
    list("@#$%&*-+()"),
    ["shift"] + list('!":;/?.=') + ["bksp"],
    ["abc", "space", "cancel", "ok"],
]

SPECIAL_KEYS = {"shift", "bksp", "123", "abc", "space", "cancel", "ok"}


class SettingsButton(QWidget):
    """Small WiFi icon button for the dashboard bottom row."""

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

        # WiFi icon: three concentric arcs + dot
        cx, cy = w // 2, h // 2 + 8
        p.setPen(QPen(ACCENT_BLUE, 3))
        p.setBrush(Qt.NoBrush)
        for i, r in enumerate([20, 14, 8]):
            rect = QRectF(cx - r, cy - r, r * 2, r * 2)
            p.drawArc(rect, 45 * 16, 90 * 16)
        # Center dot
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(ACCENT_BLUE))
        p.drawEllipse(cx - 3, cy - 3, 6, 6)

        p.end()

    def mousePressEvent(self, event):
        self.clicked.emit()


class WifiSettingsView(QWidget):
    """Full-screen WiFi settings overlay."""

    back_requested = pyqtSignal()
    scan_requested = pyqtSignal()
    connect_requested = pyqtSignal(str, str)  # ssid, password

    def __init__(self, parent=None):
        super().__init__(parent)
        self._networks = []
        self._selected_idx = -1
        self._scroll_offset = 0
        self._show_keyboard = False
        self._password = ""
        self._password_visible = False
        self._status = ""
        self._shifted = False
        self._symbols = False
        self._pressed_key = None
        self._connecting = False

        # Touch drag tracking
        self._drag_start_y = None
        self._drag_start_offset = 0

        # Key press visual feedback
        self._flash_timer = QTimer(self)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.timeout.connect(self._clear_flash)

    # --- Public slots ---

    def update_networks(self, networks):
        self._networks = networks
        self._status = ""
        self.update()

    def on_connect_result(self, success, message):
        self._connecting = False
        self._status = message
        if success:
            self._show_keyboard = False
            self._password = ""
            self._selected_idx = -1
            # Re-scan to update connected status
            QTimer.singleShot(1000, self.scan_requested.emit)
        self.update()

    def set_status(self, text):
        self._status = text
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.scan_requested.emit()

    # --- Painting ---

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        # Background
        p.fillRect(0, 0, w, h, BG_DARK)

        self._draw_header(p, w)
        self._draw_network_list(p, w, h)
        if self._show_keyboard:
            self._draw_password_bar(p, w, h)
            self._draw_keyboard(p, w, h)

        p.end()

    def _draw_header(self, p, w):
        # Header background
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
        p.drawText(QRectF(0, 0, w, HEADER_H), Qt.AlignCenter, "WiFi Settings")

        # Scan button
        scanning = self._status == "Scanning..."
        p.setPen(QPen(TEXT_DIM if scanning else ACCENT_BLUE, 2))
        p.setFont(QFont("Monospace", 13, QFont.Bold))
        label = "Scanning..." if scanning else "Scan"
        p.drawText(QRectF(w - 120, 0, 112, HEADER_H), Qt.AlignVCenter | Qt.AlignRight, label)

        # Status message (below header, if any non-scan status)
        if self._status and self._status != "Scanning...":
            p.setPen(QPen(ACCENT_GREEN if "Connected" in self._status else ACCENT_ORANGE))
            p.setFont(QFont("Monospace", 11))
            p.drawText(QRectF(0, HEADER_H, w, 24), Qt.AlignCenter, self._status)

    def _list_rect(self, h):
        """Return the rectangle available for the network list."""
        top = HEADER_H + (24 if self._status and self._status != "Scanning..." else 0)
        if self._show_keyboard:
            bottom = h - KEYBOARD_H - PASSWORD_BAR_H
        else:
            bottom = h
        return top, bottom

    def _draw_network_list(self, p, w, h):
        top, bottom = self._list_rect(h)
        list_h = bottom - top
        visible_rows = list_h // ROW_H

        if not self._networks:
            p.setPen(QPen(TEXT_DIM))
            p.setFont(QFont("Monospace", 13))
            if self._status == "Scanning...":
                msg = "Scanning for networks..."
            elif self._status == "WiFi not available":
                msg = "WiFi interface not found"
            else:
                msg = "No networks found. Tap Scan."
            p.drawText(QRectF(0, top, w, list_h), Qt.AlignCenter, msg)
            return

        p.save()
        p.setClipRect(0, top, w, list_h)

        for i, net in enumerate(self._networks):
            y = top + i * ROW_H - self._scroll_offset
            if y + ROW_H < top or y > bottom:
                continue

            # Row background
            if i == self._selected_idx:
                p.setPen(Qt.NoPen)
                bg = QColor(ACCENT_BLUE)
                bg.setAlpha(50)
                p.setBrush(QBrush(bg))
                p.drawRect(0, y, w, ROW_H)
            elif i % 2 == 0:
                p.setPen(Qt.NoPen)
                bg = QColor(BG_PANEL)
                bg.setAlpha(80)
                p.setBrush(QBrush(bg))
                p.drawRect(0, y, w, ROW_H)

            x = 12

            # Connected indicator
            if net.is_connected:
                p.setPen(QPen(ACCENT_GREEN, 2))
                p.setFont(QFont("Monospace", 14, QFont.Bold))
                p.drawText(QRectF(x, y, 24, ROW_H), Qt.AlignVCenter, "\u2713")
            x += 28

            # SSID
            color = ACCENT_GREEN if net.is_connected else TEXT_PRIMARY
            p.setPen(QPen(color))
            p.setFont(QFont("Monospace", 13, QFont.Bold))
            ssid = net.ssid if len(net.ssid) <= 22 else net.ssid[:20] + ".."
            p.drawText(QRectF(x, y, 300, ROW_H), Qt.AlignVCenter, ssid)

            # Signal bars (4 bars)
            bars_x = w - 200
            self._draw_signal_bars(p, bars_x, y + 12, net.signal_percent)

            # dBm
            p.setPen(QPen(TEXT_DIM))
            p.setFont(QFont("Monospace", 10))
            p.drawText(QRectF(w - 150, y, 60, ROW_H), Qt.AlignVCenter, f"{net.signal_dbm}")

            # Security
            p.drawText(QRectF(w - 80, y, 72, ROW_H), Qt.AlignVCenter | Qt.AlignRight, net.security)

        p.restore()

    def _draw_signal_bars(self, p, x, y, percent):
        """Draw 4 signal strength bars."""
        if percent >= 75:
            color = ACCENT_GREEN
        elif percent >= 50:
            color = ACCENT_YELLOW
        else:
            color = ACCENT_RED

        bar_w = 6
        gap = 3
        max_h = 22
        for i in range(4):
            bh = int(max_h * (i + 1) / 4)
            bx = x + i * (bar_w + gap)
            by = y + max_h - bh
            threshold = (i + 1) * 25
            if percent >= threshold:
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(color))
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(GAUGE_BG))
            p.drawRoundedRect(bx, by, bar_w, bh, 2, 2)

    def _draw_password_bar(self, p, w, h):
        y = h - KEYBOARD_H - PASSWORD_BAR_H
        # Background
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(BG_PANEL))
        p.drawRect(0, y, w, PASSWORD_BAR_H)

        # Label
        p.setPen(QPen(TEXT_DIM))
        p.setFont(QFont("Monospace", 12))
        p.drawText(QRectF(12, y, 90, PASSWORD_BAR_H), Qt.AlignVCenter, "Password:")

        # Password field
        p.setPen(QPen(TEXT_PRIMARY))
        p.setFont(QFont("Monospace", 14))
        if self._password_visible:
            display = self._password
        else:
            display = "\u2022" * len(self._password)
        if not display:
            p.setPen(QPen(TEXT_DIM))
            display = "tap to type..."
        p.drawText(QRectF(108, y, w - 340, PASSWORD_BAR_H), Qt.AlignVCenter, display)

        # Show/Hide button
        btn_x = w - 220
        p.setPen(QPen(ACCENT_BLUE))
        p.setFont(QFont("Monospace", 11, QFont.Bold))
        label = "Hide" if self._password_visible else "Show"
        p.drawText(QRectF(btn_x, y, 60, PASSWORD_BAR_H), Qt.AlignCenter, label)

        # Connect button
        conn_x = w - 140
        has_pw = len(self._password) > 0
        if has_pw and not self._connecting:
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(ACCENT_GREEN))
            p.drawRoundedRect(conn_x, y + 8, 130, PASSWORD_BAR_H - 16, 6, 6)
            p.setPen(QPen(BG_DARK))
        else:
            p.setPen(QPen(GAUGE_BG, 2))
            p.setBrush(QBrush(BG_DARK))
            p.drawRoundedRect(conn_x, y + 8, 130, PASSWORD_BAR_H - 16, 6, 6)
            p.setPen(QPen(TEXT_DIM))
        p.setFont(QFont("Monospace", 12, QFont.Bold))
        label = "Connecting..." if self._connecting else "Connect"
        p.drawText(QRectF(conn_x, y, 130, PASSWORD_BAR_H), Qt.AlignCenter, label)

    def _draw_keyboard(self, p, w, h):
        kb_y = h - KEYBOARD_H
        # Background
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(10, 20, 50)))
        p.drawRect(0, kb_y, w, KEYBOARD_H)

        rows = self._current_rows()
        for row_idx, row in enumerate(rows):
            rects = self._key_rects(row_idx, row, w, kb_y)
            for key, rect in zip(row, rects):
                is_special = key in SPECIAL_KEYS
                is_pressed = self._pressed_key == key

                # Key background
                if is_pressed:
                    bg = ACCENT_BLUE
                elif key == "shift" and self._shifted:
                    bg = ACCENT_BLUE
                elif key == "ok":
                    bg = ACCENT_GREEN
                elif is_special:
                    bg = GAUGE_BG
                else:
                    bg = BG_PANEL

                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(bg))
                p.drawRoundedRect(rect, 5, 5)

                # Key label
                if is_pressed:
                    p.setPen(QPen(QColor(255, 255, 255)))
                elif key == "ok":
                    p.setPen(QPen(BG_DARK))
                else:
                    p.setPen(QPen(TEXT_PRIMARY))

                size = 11 if is_special else 14
                p.setFont(QFont("Monospace", size, QFont.Bold))

                display = self._key_label(key)
                p.drawText(rect, Qt.AlignCenter, display)

    def _current_rows(self):
        if self._symbols:
            return ROWS_SYMBOLS
        return ROWS_UPPER if self._shifted else ROWS_LOWER

    @staticmethod
    def _key_label(key):
        labels = {
            "shift": "Shift", "bksp": "Bksp",
            "123": "123", "abc": "abc",
            "space": "Space",
            "cancel": "Cancel", "ok": "OK",
        }
        return labels.get(key, key)

    def _key_rects(self, row_idx, row, w, kb_y):
        """Compute QRectF for each key in a row."""
        y = kb_y + row_idx * (KEY_H + KEY_GAP)
        margin = 4
        usable = w - margin * 2
        gap = 3

        # Special sizing for rows with special keys
        rects = []
        if row_idx < 2:
            # Rows 0-1: equal-width keys
            n = len(row)
            total_gap = gap * (n - 1)
            kw = (usable - total_gap) / n
            # Center offset for row 1 (staggered)
            offset = margin + (kw * 0.4 if row_idx == 1 else 0)
            for i in range(n):
                x = offset + i * (kw + gap)
                rects.append(QRectF(x, y, kw, KEY_H))
        elif row_idx == 2:
            # Shift + 7-8 letters + backspace
            letters = [k for k in row if k not in SPECIAL_KEYS]
            n_letters = len(letters)
            special_w = 85
            total_gap = gap * (len(row) - 1)
            letter_w = (usable - special_w * 2 - total_gap) / n_letters
            x = margin
            for key in row:
                if key in ("shift", "bksp"):
                    rects.append(QRectF(x, y, special_w, KEY_H))
                    x += special_w + gap
                else:
                    rects.append(QRectF(x, y, letter_w, KEY_H))
                    x += letter_w + gap
        else:
            # Row 3: 123/abc, space, cancel, ok
            x = margin
            widths = {
                "123": 70, "abc": 70,
                "space": usable - 70 - 100 - 100 - gap * 3,
                "cancel": 100, "ok": 100,
            }
            for key in row:
                kw = widths.get(key, 60)
                rects.append(QRectF(x, y, kw, KEY_H))
                x += kw + gap

        return rects

    # --- Touch handling ---

    def mousePressEvent(self, event):
        x, y = event.x(), event.y()
        w, h = self.width(), self.height()

        # Header buttons
        if y < HEADER_H:
            if x < 100:
                self._show_keyboard = False
                self._password = ""
                self._selected_idx = -1
                self.back_requested.emit()
            elif x > w - 130:
                if self._status != "Scanning...":
                    self.scan_requested.emit()
            return

        # Keyboard
        if self._show_keyboard:
            kb_y = h - KEYBOARD_H
            pw_y = h - KEYBOARD_H - PASSWORD_BAR_H

            # Password bar buttons
            if pw_y <= y < kb_y:
                if w - 220 <= x < w - 160:
                    # Show/Hide toggle
                    self._password_visible = not self._password_visible
                    self.update()
                elif w - 140 <= x and self._password and not self._connecting:
                    # Connect
                    self._do_connect()
                return

            # Keyboard keys
            if y >= kb_y:
                self._handle_key_press(x, y, w, kb_y)
                return

        # Network list tap
        top, bottom = self._list_rect(h)
        if top <= y < bottom:
            self._drag_start_y = y
            self._drag_start_offset = self._scroll_offset

    def mouseMoveEvent(self, event):
        if self._drag_start_y is not None:
            delta = event.y() - self._drag_start_y
            self._scroll_offset = self._drag_start_offset - delta
            max_scroll = max(0, len(self._networks) * ROW_H - (self._list_rect(self.height())[1] - self._list_rect(self.height())[0]))
            self._scroll_offset = max(0, min(self._scroll_offset, max_scroll))
            self.update()

    def mouseReleaseEvent(self, event):
        if self._drag_start_y is not None:
            delta = abs(event.y() - self._drag_start_y)
            if delta < 10:
                # Tap, not drag — select network
                self._handle_network_tap(event.y())
            self._drag_start_y = None

    def _handle_network_tap(self, y):
        top, _ = self._list_rect(self.height())
        idx = (y - top + self._scroll_offset) // ROW_H
        if 0 <= idx < len(self._networks):
            idx = int(idx)
            net = self._networks[idx]
            if net.security == "Open":
                # Connect directly (no password)
                self._selected_idx = idx
                self._connecting = True
                self.connect_requested.emit(net.ssid, "")
            else:
                self._selected_idx = idx
                self._password = ""
                self._password_visible = False
                self._show_keyboard = True
                self._shifted = False
                self._symbols = False
            self.update()

    def _handle_key_press(self, x, y, w, kb_y):
        rows = self._current_rows()
        for row_idx, row in enumerate(rows):
            rects = self._key_rects(row_idx, row, w, kb_y)
            for key, rect in zip(row, rects):
                if rect.contains(x, y):
                    self._on_key(key)
                    return

    def _on_key(self, key):
        if key == "shift":
            self._shifted = not self._shifted
            self._symbols = False
        elif key in ("123", "abc"):
            self._symbols = not self._symbols
            self._shifted = False
        elif key == "bksp":
            self._password = self._password[:-1]
        elif key == "space":
            self._password += " "
        elif key == "cancel":
            self._password = ""
            self._show_keyboard = False
            self._selected_idx = -1
        elif key == "ok":
            if self._password:
                self._do_connect()
            return
        else:
            # Letter/symbol key
            self._password += key
            if self._shifted and not self._symbols:
                self._shifted = False

        # Visual feedback
        self._pressed_key = key
        self._flash_timer.start(100)
        self.update()

    def _clear_flash(self):
        self._pressed_key = None
        self.update()

    def _do_connect(self):
        if self._selected_idx < 0 or self._selected_idx >= len(self._networks):
            return
        ssid = self._networks[self._selected_idx].ssid
        self._connecting = True
        self.update()
        self.connect_requested.emit(ssid, self._password)
