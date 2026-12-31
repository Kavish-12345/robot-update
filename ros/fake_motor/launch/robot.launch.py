"""Starts the whole (fake) robot: motor + controller.

Usage:  ros2 launch fake_motor robot.launch.py
The motor's settings come from config/<MOTOR_PROFILE>.yaml
(MOTOR_PROFILE is an environment variable, default "good").
"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    profile = os.environ.get('MOTOR_PROFILE', 'good')
    params_file = os.path.join(
        get_package_share_directory('fake_motor'), 'config', f'{profile}.yaml')

    return LaunchDescription([
        Node(package='fake_motor', executable='fake_motor_node',
             name='fake_motor', output='screen', parameters=[params_file]),
        Node(package='fake_motor', executable='controller_node',
             name='controller', output='screen'),
    ])
