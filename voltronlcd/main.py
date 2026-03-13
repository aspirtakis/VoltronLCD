"""VoltronLCD entry point.

Wires up decoders and dashboard, starts the Qt event loop.
Camera view is embedded inside the Dashboard via QStackedLayout.

Usage (on Pi):
    python -m voltronlcd.main
"""

import sys
import logging

from PyQt5.QtWidgets import QApplication

from voltronlcd.gui.dashboard import Dashboard
from voltronlcd.gui.camera import CameraView
from voltronlcd.decoders.votol import VotolDecoder
from voltronlcd.decoders.fardriver import FarDriverDecoder

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("VoltronLCD")

    # Dashboard GUI (top-level frameless window)
    dashboard = Dashboard()

    # Camera view (kept separate, shown/hidden on top of dashboard)
    camera = CameraView(parent=dashboard)
    camera.hide()
    camera.setGeometry(dashboard.rect())

    # VOTOL decoder
    votol = VotolDecoder()
    votol.data_received.connect(dashboard.update_votol)
    votol.connection_status.connect(dashboard.update_votol_status)

    # FarDriver decoder
    fardriver = FarDriverDecoder()
    fardriver.data_received.connect(dashboard.update_fardriver)
    fardriver.connection_status.connect(dashboard.update_fardriver_status)

    # Mode selector buttons → FarDriver BLE write
    dashboard.mode_requested.connect(fardriver.write_mode)

    # Camera: tap to go back to dashboard
    camera.back_requested.connect(lambda: _show_dashboard(camera))

    # Auto-switch to camera on reverse gear
    _last_gear = {"value": "N"}

    def _check_gear(gear, voltage=0.0, soc=0, speed=0):
        camera.set_overlay(voltage=voltage, soc=soc, speed=speed)
        if gear == "R" and _last_gear["value"] != "R":
            _show_camera(camera, dashboard)
        elif gear != "R" and _last_gear["value"] == "R":
            _show_dashboard(camera)
        _last_gear["value"] = gear

    def on_fardriver_data(data):
        _check_gear(data.gear, data.voltage, data.soc, int(data.speed_kmh))

    def on_votol_data(data):
        _check_gear(data.gear, data.voltage, data.soc, 0)

    fardriver.data_received.connect(on_fardriver_data)
    votol.data_received.connect(on_votol_data)

    # Start decoders
    votol.start()
    fardriver.start()
    log.info("Decoders started")

    # Show dashboard fullscreen
    dashboard.go_fullscreen()
    log.info("Dashboard running")

    exit_code = app.exec_()

    # Cleanup
    log.info("Shutting down...")
    votol.stop()
    fardriver.stop()
    camera.stop_capture()
    votol.wait(2000)
    fardriver.wait(2000)

    sys.exit(exit_code)


def _show_camera(camera, dashboard):
    """Show camera overlay on top of dashboard."""
    camera.setGeometry(0, 0, dashboard.width(), dashboard.height())
    camera.raise_()
    camera.show()


def _show_dashboard(camera):
    """Hide camera, return to dashboard."""
    camera.hide()
    camera.stop_capture()


if __name__ == "__main__":
    main()
