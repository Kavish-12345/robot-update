#!/usr/bin/env bash
# Build a robot software image for one release version.
# Usage:  ./docker/build.sh 1.0.0
set -e
VERSION="${1:?usage: ./docker/build.sh <version>}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
docker build -f "$REPO/docker/Dockerfile" \
  --build-arg ROBOT_VERSION="$VERSION" \
  -t "robot:$VERSION" "$REPO"
echo "Built robot:$VERSION"
