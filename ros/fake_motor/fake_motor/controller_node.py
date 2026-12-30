"""controller: drives the motor through a repeating speed pattern.

Publishes: /cmd_vel (geometry_msgs/Twist)  linear.x = wanted wheel speed [rad/s]

It stands in for the robot's "brain". It also gives the health check
something to verify: the motor's speed should follow these commands.

Parameters:
  pattern       list of speeds to cycle through (default [1.0, 0.0, -1.0, 0.0])
  step_time_s   seconds to hold each speed (default 3.0)
  rate_hz       how often the current command is re-sent (default 10.0)
"""

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist


class Controller(Node):

    def __init__(self):
        super().__init__('controller')

        self.pattern = list(self.declare_parameter('pattern', [1.0, 0.0, -1.0, 0.0]).value)
        self.step_time = self.declare_parameter('step_time_s', 3.0).value
        rate_hz = self.declare_parameter('rate_hz', 10.0).value

        self.publisher = self.create_publisher(Twist, '/cmd_vel', 10)
        self.start_time = self.get_clock().now()
        self.create_timer(1.0 / rate_hz, self.on_timer)

        self.get_logger().info(
            f'controller started: pattern {self.pattern}, {self.step_time} s per step')

    def on_timer(self):
        # Which step of the pattern are we in, based on time since start?
        elapsed = (self.get_clock().now() - self.start_time).nanoseconds / 1e9
        step = int(elapsed // self.step_time) % len(self.pattern)

        msg = Twist()
        msg.linear.x = float(self.pattern[step])
        self.publisher.publish(msg)


def main():
    rclpy.init()
    node = Controller()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
