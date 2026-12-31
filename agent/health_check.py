#!/usr/bin/env python3
"""Robot health check: is the robot software actually working?

Runs on the laptop (outside the container) and judges the robot only by what
it can observe over ROS 2, the same way a real update agent would.

Checks:
  1. nodes      - the required nodes are running (/fake_motor, /controller)
  2. rate       - /joint_states arrives at the expected rate, with no long gaps
  3. response   - the motor's speed follows the commands on /cmd_vel

Exit code: 0 = HEALTHY, 1 = UNHEALTHY  (the agent decides keep/rollback on this)

Usage:
  python3 agent/health_check.py            # human-readable report
  python3 agent/health_check.py --json     # one JSON line, for the agent
"""

import argparse
import json
import sys
import time

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from sensor_msgs.msg import JointState

REQUIRED_NODES = ['fake_motor', 'controller']


class HealthProbe(Node):
    """Listens to the robot's topics and records what it sees."""

    def __init__(self):
        super().__init__('health_check')
        self.state_times = []      # arrival time of each /joint_states message
        self.samples = []          # (time, measured velocity)
        self.cmd_changes = []      # (time, new commanded velocity), only when it changes
        self.create_subscription(JointState, '/joint_states', self.on_state, 50)
        self.create_subscription(Twist, '/cmd_vel', self.on_cmd, 50)

    def on_state(self, msg):
        now = time.monotonic()
        self.state_times.append(now)
        if msg.velocity:
            self.samples.append((now, msg.velocity[0]))

    def on_cmd(self, msg):
        value = msg.linear.x
        if not self.cmd_changes or self.cmd_changes[-1][1] != value:
            self.cmd_changes.append((time.monotonic(), value))

    def reset(self):
        self.window_start = time.monotonic()
        self.state_times.clear()
        self.samples.clear()
        # keep the last known command so we know what was active at the start
        self.cmd_changes[:] = self.cmd_changes[-1:]


def spin_for(node, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        rclpy.spin_once(node, timeout_sec=0.05)


def wait_for_startup(node, timeout):
    """Wait until the required nodes exist and /joint_states has started."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        rclpy.spin_once(node, timeout_sec=0.1)
        names = set(node.get_node_names())
        if all(n in names for n in REQUIRED_NODES) and node.state_times:
            return True
    return False


def check_nodes(node):
    names = set(node.get_node_names())
    missing = [n for n in REQUIRED_NODES if n not in names]
    if missing:
        return False, f'missing nodes: {", ".join(missing)}'
    return True, f'running: {", ".join(REQUIRED_NODES)}'


def check_rate(node, window, rate_min, rate_max, max_gap):
    times = node.state_times
    if len(times) < 2:
        return False, f'/joint_states: {len(times)} messages in {window:.0f} s'
    # Count over the WHOLE observation window, and include the silence at the
    # start and end of it: a node that dies halfway must not look healthy.
    rate = len(times) / window
    edges = [node.window_start] + times + [node.window_end]
    gap = max(b - a for a, b in zip(edges, edges[1:]))
    ok = rate_min <= rate <= rate_max and gap <= max_gap
    return ok, (f'/joint_states {rate:.1f} Hz (allowed {rate_min:g}-{rate_max:g}), '
                f'longest gap {gap * 1000:.0f} ms (allowed {max_gap * 1000:.0f})')


def check_response(node, settle_time, tolerance, min_samples):
    """Once a command has been steady for settle_time, speed must be close to it."""
    changes = node.cmd_changes
    if not changes:
        return False, 'no commands seen on /cmd_vel'

    settled = 0
    settled_moving = 0
    worst = 0.0
    for t, velocity in node.samples:
        # which command was active at time t, and since when?
        active = [c for c in changes if c[0] <= t]
        if not active:
            continue
        since, command = active[-1]
        if t - since < settle_time:
            continue                    # motor still allowed to be catching up
        error = abs(velocity - command)
        worst = max(worst, error)
        settled += 1
        if abs(command) > 0.1:
            settled_moving += 1

    if settled_moving < min_samples:
        return False, (f'not enough steady non-zero commands to judge '
                       f'({settled_moving} samples, need {min_samples})')
    ok = worst <= tolerance
    return ok, (f'speed follows command: worst error {worst:.3f} rad/s '
                f'(allowed {tolerance}) over {settled} samples')


def main():
    p = argparse.ArgumentParser(description='Robot health check')
    p.add_argument('--startup-timeout', type=float, default=20.0)
    p.add_argument('--warmup', type=float, default=2.0)
    p.add_argument('--window', type=float, default=8.0)
    p.add_argument('--rate-min', type=float, default=45.0)
    p.add_argument('--rate-max', type=float, default=55.0)
    p.add_argument('--max-gap', type=float, default=0.1)
    p.add_argument('--settle-time', type=float, default=1.0)
    p.add_argument('--tolerance', type=float, default=0.1)
    p.add_argument('--min-samples', type=int, default=20)
    p.add_argument('--json', action='store_true')
    args = p.parse_args()

    rclpy.init()
    node = HealthProbe()
    results = []
    try:
        if not wait_for_startup(node, args.startup_timeout):
            ok, detail = check_nodes(node)
            if ok:
                detail = 'no /joint_states messages'
            results.append(('startup', False, detail))
        else:
            spin_for(node, args.warmup)     # ignore the first moments after start
            node.reset()
            spin_for(node, args.window)     # observe the robot
            node.window_end = time.monotonic()
            results.append(('nodes', *check_nodes(node)))
            results.append(('rate', *check_rate(node, args.window, args.rate_min,
                                                args.rate_max, args.max_gap)))
            results.append(('response', *check_response(node, args.settle_time,
                                                        args.tolerance, args.min_samples)))
    finally:
        node.destroy_node()
        rclpy.try_shutdown()

    healthy = all(ok for _, ok, _ in results)
    if args.json:
        print(json.dumps({
            'healthy': healthy,
            'checks': [{'name': n, 'ok': ok, 'detail': d} for n, ok, d in results],
        }))
    else:
        for name, ok, detail in results:
            print(f'[{"PASS" if ok else "FAIL"}] {name:9s} {detail}')
        print('RESULT:', 'HEALTHY' if healthy else 'UNHEALTHY')
    sys.exit(0 if healthy else 1)


if __name__ == '__main__':
    main()
