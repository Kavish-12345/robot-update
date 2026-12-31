#!/usr/bin/env bash
# Load ROS 2 and our installed packages, then run the given command.
set -e
source /opt/ros/jazzy/setup.bash
source /ws/install/setup.bash
echo "robot software version: ${ROBOT_VERSION}"
exec "$@"
