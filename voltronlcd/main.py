"""VoltronLCD entry point.

Wires up decoders and dashboard, starts the Qt event loop.

Usage (on Pi):
    python -m voltronlcd.main
"""

import sys
import logging

from PyQt5.QtWidgets import QApplication

from voltronlcd.gui.dashboard import Dashboard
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
    votol.wait(2000)
    fardriver.wait(2000)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
