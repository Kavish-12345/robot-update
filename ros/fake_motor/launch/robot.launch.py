"""Starts the whole (fake) robot: motor + controller.

Usage:  ros2 launch fake_motor robot.launch.py
"""

from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(package='fake_motor', executable='fake_motor_node',
             name='fake_motor', output='screen'),
        Node(package='fake_motor', executable='controller_node',
             name='controller', output='screen'),
    ])
