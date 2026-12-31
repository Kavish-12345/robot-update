"""state: the update agent's notebook, saved atomically.

Where the agent is right now, written BEFORE every risky step, so that after
a crash or power cut it knows exactly what was going on.

Stored outside the repo (default ~/.robot-update/state.json), because it
describes this robot, not the source code.
"""

import json
import os
import time
from dataclasses import asdict, dataclass, field

DATA_DIR = os.environ.get('ROBOT_UPDATE_HOME', os.path.expanduser('~/.robot-update'))
STATE_FILE = os.path.join(DATA_DIR, 'state.json')

# Phases of the update state machine
IDLE = 'IDLE'                   # nothing in progress
VERIFYING = 'VERIFYING'         # checking manifest + image, robot untouched
INSTALLING = 'INSTALLING'       # switching the container to the candidate
CHECKING = 'CHECKING'           # running the health check on the candidate
ROLLING_BACK = 'ROLLING_BACK'   # switching back to the previous version


@dataclass
class State:
    current: str = None          # last version that passed its health check
    previous: str = None         # the one before it
    candidate: str = None        # version on trial, if any
    phase: str = IDLE
    firmware: str = None         # ESP32 firmware version (week 3)
    updated_at: float = field(default_factory=time.time)


def load():
    if not os.path.exists(STATE_FILE):
        return State()
    with open(STATE_FILE) as f:
        return State(**json.load(f))


def save(state):
    """Atomic save: write a temp file, flush it to disk, then rename over the old one.

    os.replace() is all-or-nothing, so a power cut leaves either the old
    state or the new state on disk, never a half-written file.
    """
    os.makedirs(DATA_DIR, exist_ok=True)
    state.updated_at = time.time()
    tmp = STATE_FILE + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(asdict(state), f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, STATE_FILE)
