#!/bin/bash
# install.sh — Install system dependencies on the Raspberry Pi
# Run this once on the Pi: bash /opt/voltronlcd/install.sh

set -e

echo "=== VoltronLCD: Installing system dependencies ==="

apt-get update
apt-get install -y \
    python3 \
    python3-pip \
    python3-venv \
    python3-pyqt5 \
    python3-serial \
    python3-opencv \
    bluetooth \
    bluez \
    python3-dbus \
    libglib2.0-dev \
    fonts-dejavu-core

# Install Python packages (bleak for BLE, in case system package isn't available)
pip3 install --break-system-packages bleak 2>/dev/null || pip3 install bleak

echo "=== VoltronLCD: Dependencies installed ==="
echo "Run with: cd /opt/voltronlcd && python3 -m voltronlcd.main"
