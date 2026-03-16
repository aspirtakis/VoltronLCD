"""VoltronLCD entry point.

Wires up the FarDriver decoder and dashboard, starts the Qt event loop.

Usage (on Pi):
    python -m voltronlcd.main
"""

import sys
import logging

from PyQt5.QtWidgets import QApplication

from voltronlcd.gui.dashboard import Dashboard
from voltronlcd.gui.setup import SetupView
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

    # FarDriver decoder
    fardriver = FarDriverDecoder()
    fardriver.data_received.connect(dashboard.update_fardriver)
    fardriver.connection_status.connect(dashboard.update_fardriver_status)

    # Setup/calibration overlay
    setup_view = SetupView(parent=dashboard)
    setup_view.hide()
    setup_view.setGeometry(dashboard.rect())

    dashboard.setup_requested.connect(
        lambda: _show_setup(setup_view, dashboard)
    )
    setup_view.back_requested.connect(lambda: setup_view.hide())
    setup_view.factor_changed.connect(dashboard.set_speed_factor)

    # Feed live data to setup view for preview
    def on_fardriver_data(data):
        setup_view.set_live_data(data.speed_kmh, data.rpm)

    fardriver.data_received.connect(on_fardriver_data)

    # Start decoder
    fardriver.start()
    log.info("Decoders started")

    # Show dashboard fullscreen
    dashboard.go_fullscreen()
    log.info("Dashboard running")

    exit_code = app.exec_()

    # Cleanup
    log.info("Shutting down...")
    fardriver.stop()
    fardriver.wait(2000)

    sys.exit(exit_code)


def _show_setup(setup_view, dashboard):
    """Show setup overlay on top of dashboard."""
    setup_view.setGeometry(0, 0, dashboard.width(), dashboard.height())
    setup_view.raise_()
    setup_view.show()


if __name__ == "__main__":
    main()
