"""history: permanent diary of every update attempt (one JSON object per line)."""

import json
import os
import time

from state import DATA_DIR

HISTORY_FILE = os.path.join(DATA_DIR, 'history.jsonl')


def record(**entry):
    entry = {'time': time.strftime('%Y-%m-%d %H:%M:%S'), **entry}
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(HISTORY_FILE, 'a') as f:
        f.write(json.dumps(entry) + '\n')
        f.flush()
        os.fsync(f.fileno())


def read_all():
    if not os.path.exists(HISTORY_FILE):
        return []
    with open(HISTORY_FILE) as f:
        return [json.loads(line) for line in f if line.strip()]
