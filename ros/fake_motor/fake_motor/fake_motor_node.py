import rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState


class FakeMotor(Node):

    def __init__(self):
        super().__init__('fake_motor')          # node name

        self.rate_hz = 50.0                     # messages per second
        self.dt = 1.0 / self.rate_hz            # time between messages
        self.position = 0.0                     # wheel angle [rad]
        self.velocity = 2.0                     # wheel speed [rad/s], fixed for now

        # Publisher: sends JointState messages on /joint_states
        self.publisher = self.create_publisher(JointState, '/joint_states', 10)

        # Timer: calls on_timer() every dt seconds (50 times per second)
        self.create_timer(self.dt, self.on_timer)

        self.get_logger().info('fake_motor started')

    def on_timer(self):
        self.position += self.velocity * self.dt   # move the wheel a little

        msg = JointState()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.name = ['wheel']
        msg.position = [self.position]
        msg.velocity = [self.velocity]
        self.publisher.publish(msg)


def main():
    rclpy.init()                 # start ROS 2
    node = FakeMotor()
    try:
        rclpy.spin(node)         # keep running timers and callbacks
    except KeyboardInterrupt:
        pass                     # Ctrl+C: exit quietly
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()