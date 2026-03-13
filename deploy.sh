#!/bin/bash
# deploy.sh — Deploy VoltronLCD to the Raspberry Pi via SSH/rsync
#
# Usage:
#   ./deploy.sh              # just deploy code
#   ./deploy.sh --install    # deploy + install system deps
#   ./deploy.sh --run        # deploy + restart the app
#   ./deploy.sh --install --run  # full setup + run

set -e

PI_HOST="root@192.168.1.68"
PI_PATH="/opt/voltronlcd"
PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"

DO_INSTALL=false
DO_RUN=false

for arg in "$@"; do
    case $arg in
        --install) DO_INSTALL=true ;;
        --run)     DO_RUN=true ;;
    esac
done

echo "=== Deploying VoltronLCD to $PI_HOST:$PI_PATH ==="

# Sync project files (exclude dev/git stuff)
rsync -avz --delete \
    --exclude='.git' \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='.env' \
    --exclude='venv' \
    --exclude='.vscode' \
    --exclude='.idea' \
    "$PROJECT_DIR/" "$PI_HOST:$PI_PATH/"

echo "=== Code deployed ==="

if $DO_INSTALL; then
    echo "=== Installing dependencies on Pi ==="
    ssh "$PI_HOST" "bash $PI_PATH/install.sh"
fi

if $DO_RUN; then
    echo "=== Stopping existing VoltronLCD (if any) ==="
    ssh "$PI_HOST" "pkill -f 'python.*voltronlcd' || true"
    echo "=== Starting VoltronLCD ==="
    # Run with linuxfb backend (direct framebuffer, no compositor needed)
    ssh "$PI_HOST" "cd $PI_PATH && QT_QPA_PLATFORM=linuxfb nohup python3 -m voltronlcd.main > /var/log/voltronlcd.log 2>&1 &"
    sleep 2
    ssh "$PI_HOST" "head -20 /var/log/voltronlcd.log"
    echo "=== VoltronLCD started on Pi (log: /var/log/voltronlcd.log) ==="
fi

echo "Done."
