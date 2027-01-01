#!/usr/bin/env bash
# Build / flash the ESP32 firmware. Build output goes to Ubuntu's own disk (fast).
#
# Usage (in a tab where you ran get_idf):
#   ./firmware/build.sh build
#   ./firmware/build.sh -p /dev/ttyUSB0 flash monitor
set -e
if [ -z "$IDF_PATH" ]; then
  echo "ESP-IDF is not active in this tab - run: get_idf" >&2
  exit 1
fi
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT="$REPO/firmware/motor_controller"
BUILD="$HOME/esp/build/motor_controller"
idf.py -C "$PROJECT" -B "$BUILD" "$@"
