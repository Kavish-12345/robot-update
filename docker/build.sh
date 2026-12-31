#!/usr/bin/env bash
# Build a robot software image for one release version.
# Usage:  ./docker/build.sh <version> [motor_profile]
#   ./docker/build.sh 1.0.0                  good release
#   ./docker/build.sh 1.1.0-slow slow        broken: motor publishes at 10 Hz
#   ./docker/build.sh 1.1.0-deaf deaf        broken: motor ignores commands
#   ./docker/build.sh 1.1.0-crash crash      broken: motor node crashes after 4 s
set -e
VERSION="${1:?usage: ./docker/build.sh <version> [motor_profile]}"
PROFILE="${2:-good}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ ! -f "$REPO/ros/fake_motor/config/$PROFILE.yaml" ]; then
  echo "unknown motor profile: $PROFILE (see ros/fake_motor/config/)" >&2
  exit 1
fi
docker build -f "$REPO/docker/Dockerfile" \
  --build-arg ROBOT_VERSION="$VERSION" \
  --build-arg MOTOR_PROFILE="$PROFILE" \
  -t "robot:$VERSION" "$REPO"
echo "Built robot:$VERSION (motor profile: $PROFILE)"
