"""runtime: everything that touches Docker.

The update agent never calls docker directly; it goes through these functions.
That keeps the agent logic readable, and lets tests replace this module.
"""

import os
import subprocess

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPOSE_FILE = os.path.join(REPO, 'docker', 'docker-compose.yml')


def _run(cmd, env=None):
    return subprocess.run(cmd, capture_output=True, text=True, env=env)


def image_id(tag):
    """The sha256 fingerprint of a local image, or None if it doesn't exist."""
    r = _run(['docker', 'image', 'inspect', '--format', '{{.Id}}', tag])
    return r.stdout.strip() if r.returncode == 0 else None


def running_version():
    """ROBOT_VERSION of the running 'robot' container, or None if not running."""
    r = _run(['docker', 'inspect', '--format',
              '{{.State.Running}} {{range .Config.Env}}{{println .}}{{end}}', 'robot'])
    if r.returncode != 0 or not r.stdout.startswith('true'):
        return None
    for line in r.stdout.splitlines():
        if line.startswith('ROBOT_VERSION='):
            return line.split('=', 1)[1]
    return None


def switch_to(version):
    """Stop whatever robot container runs and start the given version."""
    env = dict(os.environ, ROBOT_VERSION=version)
    down = _run(['docker', 'compose', '-f', COMPOSE_FILE, 'down'], env=env)
    if down.returncode != 0:
        raise RuntimeError(f'docker compose down failed: {down.stderr.strip()}')
    up = _run(['docker', 'compose', '-f', COMPOSE_FILE, 'up', '-d'], env=env)
    if up.returncode != 0:
        raise RuntimeError(f'docker compose up failed: {up.stderr.strip()}')
