# robot-update

Safe software and firmware updates for a ROS 2 robot, with automatic rollback.

The update agent installs a new release (ROS 2 software in Docker + ESP32 motor-controller
firmware), runs robot-aware health checks (nodes, topic rates, controller state, a motor
self-test with encoder and current feedback), and rolls back automatically if anything fails,
including after a power cut in the middle of a firmware update. Works offline.

## Status

- [x] Week 1: simulated robot (ROS 2 nodes) in Docker + health check (nodes, topic rate, motor response)
- [x] Week 1: deliberately broken releases (slow, deaf, crash), each caught by the health check
- [x] Week 2: release manifests with image fingerprint (sha256) check
- [x] Week 2: update agent with atomic state file, automatic rollback, crash recovery and history log
- [x] Week 2: automated unit tests + failure matrix against the real (simulated-motor) robot
- [ ] Week 3: ESP32 firmware with A/B OTA slots and boot-time self-test
- [ ] Week 4: real motor, encoder and current sensor in the health checks
- [ ] Week 5: update server, GitHub Releases, dashboard, agent as a service
- [ ] Week 6: power-cut tests, docs, demo video

## Quick demo

```bash
source /opt/ros/jazzy/setup.bash
python3 agent/update_agent.py update 1.1.0-deaf   # broken: motor ignores commands
# -> health check FAILED (response) -> ROLLING BACK -> robot healthy on previous version
python3 agent/update_agent.py history
```

## Testing

```bash
python3 -m pytest agent/tests -v       # fast: update state machine with a fake robot (~1 s)
python3 agent/failure_matrix.py        # real: every broken release against the running robot (~5 min)
```

Results of the real run: [docs/failure-matrix.md](docs/failure-matrix.md)

## Layout

| Folder | Contents |
|---|---|
| `ros/` | ROS 2 packages (robot nodes, launch files) |
| `agent/` | Update agent, health check, manifests, state + history |
| `releases/` | Release manifests (good and deliberately broken) |
| `docker/` | Dockerfiles and Compose files |
| `firmware/` | ESP32 firmware (ESP-IDF) |
| `docs/` | Design notes and diagrams |

## Stack

ROS 2 Jazzy · Ubuntu 24.04 (WSL2) · Docker Engine · Python · ESP32 (ESP-IDF OTA) · FastAPI
