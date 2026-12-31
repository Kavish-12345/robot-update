# Robot software image: ROS 2 Jazzy + our packages.
# Each release is built as its own tagged image (robot:1.0.0, robot:1.1.0, ...),
# so rolling back = starting the previous image again.

FROM ros:jazzy-ros-base

ARG ROBOT_VERSION=dev
ENV ROBOT_VERSION=${ROBOT_VERSION}
# Which motor profile (config/<profile>.yaml) this release ships with.
# "good" for real releases; slow/deaf/crash for deliberately broken test releases.
ARG MOTOR_PROFILE=good
ENV MOTOR_PROFILE=${MOTOR_PROFILE}
LABEL org.opencontainers.image.title="robot-update robot software" \
      org.opencontainers.image.version="${ROBOT_VERSION}" \
      robot.motor_profile="${MOTOR_PROFILE}"

SHELL ["/bin/bash", "-c"]

# Copy only the ROS source code and build it inside the image
WORKDIR /ws
COPY ros/ /ws/src/
RUN source /opt/ros/jazzy/setup.bash \
 && colcon build --install-base /ws/install \
 && rm -rf /ws/build /ws/log

COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
CMD ["ros2", "launch", "fake_motor", "robot.launch.py"]
