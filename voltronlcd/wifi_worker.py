"""WiFi worker thread for scanning and connecting to networks.

Runs subprocess calls (iw, wpa_cli, wpa_passphrase) in a background
QThread so the GUI never blocks.

Can be tested standalone:
    python -m voltronlcd.wifi_worker
"""

import logging
import os
import queue
import re
import subprocess
import time
from dataclasses import dataclass

from PyQt5.QtCore import QThread, pyqtSignal

log = logging.getLogger(__name__)

WPA_CONF = "/etc/wpa_supplicant/wpa_supplicant.conf"
IFACE = "wlan0"


@dataclass
class WifiNetwork:
    """A single WiFi network from scan results."""
    ssid: str
    signal_dbm: int          # e.g. -45
    signal_percent: int      # 0-100
    frequency: int           # MHz, e.g. 2437
    security: str            # "WPA2", "Open", etc.
    is_connected: bool = False


class WifiWorker(QThread):
    """Background thread for WiFi operations."""

    scan_complete = pyqtSignal(list)        # list[WifiNetwork]
    connect_result = pyqtSignal(bool, str)  # (success, message)
    status_update = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cmd_queue = queue.Queue()
        self._running = False

    def run(self):
        self._running = True
        while self._running:
            try:
                cmd = self._cmd_queue.get(timeout=0.5)
                if cmd[0] == "scan":
                    self._do_scan()
                elif cmd[0] == "connect":
                    self._do_connect(cmd[1], cmd[2])
            except queue.Empty:
                pass
            except Exception as e:
                log.error("WifiWorker error: %s", e)

    def stop(self):
        self._running = False

    def request_scan(self):
        self._cmd_queue.put(("scan",))

    def request_connect(self, ssid: str, password: str):
        self._cmd_queue.put(("connect", ssid, password))

    # --- Internal operations ---

    def _run_cmd(self, args, timeout=15):
        """Run a subprocess, return stdout."""
        try:
            r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
            return r.stdout
        except Exception as e:
            log.error("Command %s failed: %s", args, e)
            return ""

    def _get_current_ssid(self) -> str:
        """Get currently connected SSID (or empty string)."""
        out = self._run_cmd(["iw", "dev", IFACE, "link"])
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("SSID:"):
                return line.split(":", 1)[1].strip()
        return ""

    def _do_scan(self):
        if not os.path.exists(f"/sys/class/net/{IFACE}"):
            self.status_update.emit("WiFi not available")
            self.scan_complete.emit([])
            return

        self.status_update.emit("Scanning...")
        # Trigger fresh scan
        self._run_cmd(["iw", "dev", IFACE, "scan", "trigger"])
        time.sleep(2)
        # Get results
        out = self._run_cmd(["iw", "dev", IFACE, "scan", "dump"], timeout=15)
        if not out:
            # Fallback: try direct scan (blocks until done)
            out = self._run_cmd(["iw", "dev", IFACE, "scan"], timeout=20)

        networks = self._parse_scan(out)
        current = self._get_current_ssid()
        for n in networks:
            n.is_connected = (n.ssid == current)
        # Sort: connected first, then by signal
        networks.sort(key=lambda n: (not n.is_connected, n.signal_dbm))
        self.scan_complete.emit(networks)
        self.status_update.emit("")

    def _parse_scan(self, output: str) -> list:
        """Parse `iw dev wlan0 scan` output into WifiNetwork list."""
        networks = []
        cur = None

        for line in output.splitlines():
            if line.startswith("BSS "):
                if cur and cur.get("ssid"):
                    networks.append(self._make_network(cur))
                cur = {"ssid": "", "signal": -100, "freq": 0, "security": "Open"}
            elif cur is not None:
                s = line.strip()
                if s.startswith("SSID:"):
                    cur["ssid"] = s.split(":", 1)[1].strip()
                elif s.startswith("signal:"):
                    try:
                        cur["signal"] = int(float(s.split(":")[1].strip().split()[0]))
                    except ValueError:
                        pass
                elif s.startswith("freq:"):
                    try:
                        cur["freq"] = int(s.split(":")[1].strip())
                    except ValueError:
                        pass
                elif "RSN:" in s or "WPA:" in s:
                    cur["security"] = "WPA2"

        if cur and cur.get("ssid"):
            networks.append(self._make_network(cur))

        # Deduplicate: keep strongest signal per SSID
        seen = {}
        for n in networks:
            if n.ssid not in seen or n.signal_dbm > seen[n.ssid].signal_dbm:
                seen[n.ssid] = n
        return list(seen.values())

    @staticmethod
    def _make_network(d: dict) -> WifiNetwork:
        dbm = d["signal"]
        pct = min(100, max(0, 2 * (dbm + 100)))
        return WifiNetwork(
            ssid=d["ssid"],
            signal_dbm=dbm,
            signal_percent=pct,
            frequency=d["freq"],
            security=d["security"],
        )

    def _do_connect(self, ssid: str, password: str):
        self.status_update.emit(f"Connecting to {ssid}...")
        try:
            self._write_wpa_config(ssid, password)
            # Reconfigure wpa_supplicant
            self._run_cmd(["wpa_cli", "-i", IFACE, "reconfigure"], timeout=10)
            # Wait for connection
            for _ in range(10):
                time.sleep(2)
                if self._get_current_ssid() == ssid:
                    self.connect_result.emit(True, f"Connected to {ssid}")
                    self.status_update.emit("")
                    return
            self.connect_result.emit(False, f"Could not connect to {ssid}")
        except Exception as e:
            log.error("Connect error: %s", e)
            self.connect_result.emit(False, str(e))
        self.status_update.emit("")

    def _write_wpa_config(self, ssid: str, password: str):
        """Add/update network in wpa_supplicant.conf."""
        with open(WPA_CONF, "r") as f:
            content = f.read()

        # Remove existing block for this SSID
        pattern = r'\nnetwork=\{[^}]*ssid="' + re.escape(ssid) + r'"[^}]*\}'
        content = re.sub(pattern, '', content, flags=re.DOTALL)

        # Generate network block
        if password:
            # Use wpa_passphrase for hashed PSK
            r = subprocess.run(
                ["wpa_passphrase", ssid, password],
                capture_output=True, text=True, timeout=5,
            )
            if r.returncode == 0:
                # Strip the commented plaintext psk line
                block = "\n"
                for line in r.stdout.splitlines():
                    if not line.strip().startswith("#psk="):
                        block += line + "\n"
            else:
                block = f'\nnetwork={{\n\tssid="{ssid}"\n\tpsk="{password}"\n}}\n'
        else:
            block = f'\nnetwork={{\n\tssid="{ssid}"\n\tkey_mgmt=NONE\n}}\n'

        content = content.rstrip() + block

        with open(WPA_CONF, "w") as f:
            f.write(content)
        log.info("Updated wpa_supplicant.conf for %s", ssid)


# --- Standalone test ---
if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.DEBUG, format="%(levelname)s: %(message)s")

    from PyQt5.QtCore import QCoreApplication

    app = QCoreApplication(sys.argv)
    worker = WifiWorker()

    def on_scan(networks):
        for n in networks:
            mark = "*" if n.is_connected else " "
            print(f" {mark} {n.ssid:<25} {n.signal_dbm}dBm  {n.signal_percent}%  {n.security}")
        app.quit()

    worker.scan_complete.connect(on_scan)
    worker.status_update.connect(lambda s: print(f"  [{s}]") if s else None)
    worker.start()
    worker.request_scan()

    sys.exit(app.exec_())
