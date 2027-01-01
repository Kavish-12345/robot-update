"""Fast unit tests for the update agent's state machine.

Docker and the health check are replaced by fakes, so these run in about a
second and need no robot.  Run:  python3 -m pytest agent/tests -v
"""

import os
import sys
import tempfile

HOME = tempfile.mkdtemp()
os.environ['ROBOT_UPDATE_HOME'] = HOME
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest                         # noqa: E402

import history                        # noqa: E402
import manifest                       # noqa: E402
import runtime                        # noqa: E402
import state as st                    # noqa: E402
import update_agent as ua             # noqa: E402

BROKEN = {'1.1.0-slow': 'rate', '1.1.0-deaf': 'response', '1.1.0-crash': 'nodes'}


class FakeRobot:
    """Pretends to be Docker + the robot."""

    def __init__(self, running='1.0.0'):
        self.running = running
        self.switches = []
        self.fail_install = set()

    def switch_to(self, version):
        if version in self.fail_install:
            raise RuntimeError('docker compose up failed')
        self.switches.append(version)
        self.running = version

    def health(self):
        bad = BROKEN.get(self.running)
        return (bad is None), ([f'{bad}: broken'] if bad else [])


@pytest.fixture
def robot(monkeypatch):
    for f in (st.STATE_FILE, history.HISTORY_FILE):
        if os.path.exists(f):
            os.remove(f)
    fake = FakeRobot()
    monkeypatch.setattr(runtime, 'switch_to', fake.switch_to)
    monkeypatch.setattr(ua, 'run_health_check', fake.health)

    def fake_load(version):
        if version == 'missing':
            raise manifest.ManifestError('no manifest for missing')
        return {'version': version}
    monkeypatch.setattr(manifest, 'load', fake_load)
    monkeypatch.setattr(manifest, 'verify', lambda m, firmware_version=None: None)
    st.save(st.State(current='1.0.0'))
    return fake


def last():
    return history.read_all()[-1]


@pytest.mark.parametrize('version', sorted(BROKEN))
def test_broken_release_is_rolled_back(robot, version):
    assert ua.update(version) == 1
    s = st.load()
    assert (s.current, s.candidate, s.phase) == ('1.0.0', None, st.IDLE)
    assert robot.running == '1.0.0'
    assert last()['result'] == 'rolled_back'
    assert BROKEN[version] in last()['reason']


def test_good_release_is_committed(robot):
    assert ua.update('1.1.0') == 0
    s = st.load()
    assert (s.current, s.previous, s.phase) == ('1.1.0', '1.0.0', st.IDLE)
    assert last()['result'] == 'committed'


def test_rejected_release_never_touches_robot(robot):
    assert ua.update('missing') == 1
    assert robot.switches == []
    assert st.load().current == '1.0.0'
    assert last()['result'] == 'rejected'


def test_install_failure_rolls_back(robot):
    robot.fail_install.add('1.2.0')
    assert ua.update('1.2.0') == 1
    assert st.load().current == '1.0.0'
    assert robot.running == '1.0.0'
    assert 'install' in last()['reason']


def test_same_version_does_nothing(robot):
    assert ua.update('1.0.0') == 0
    assert robot.switches == []


def test_recover_after_crash_mid_check(robot):
    # agent died while checking a candidate that was already running
    st.save(st.State(current='1.0.0', candidate='1.1.0-deaf', phase=st.CHECKING))
    robot.running = '1.1.0-deaf'
    assert ua.recover() == 0
    assert robot.running == '1.0.0'
    assert st.load().phase == st.IDLE
    assert last()['result'] == 'recovered'


def test_recover_while_verifying_does_not_touch_robot(robot):
    st.save(st.State(current='1.0.0', candidate='1.1.0', phase=st.VERIFYING))
    assert ua.recover() == 0
    assert robot.switches == []
    assert last()['result'] == 'cancelled'


def test_update_recovers_first_if_interrupted(robot):
    st.save(st.State(current='1.0.0', candidate='1.1.0-slow', phase=st.INSTALLING))
    robot.running = '1.1.0-slow'
    assert ua.update('1.1.0') == 0
    assert st.load().current == '1.1.0'
    results = [e['result'] for e in history.read_all()]
    assert results == ['recovered', 'committed']


def test_state_save_is_atomic(robot):
    st.save(st.State(current='2.0.0'))
    assert not os.path.exists(st.STATE_FILE + '.tmp')
    assert st.load().current == '2.0.0'


@pytest.mark.parametrize('actual,rule,expected', [
    ('1.2.0', '>=1.0.0', True), ('0.9.0', '>=1.0.0', False),
    ('1.1.0-deaf', '==1.1.0', True), ('2.0.0', '<2.0.0', False),
])
def test_version_rules(actual, rule, expected):
    assert manifest.satisfies(actual, rule) is expected
