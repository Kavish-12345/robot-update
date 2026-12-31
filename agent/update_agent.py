#!/usr/bin/env python3
"""robot-update: the update agent.

Commands:
  status              what is running and what the agent's state is
  init <version>      tell the agent which version is installed right now
  verify <version>    check a release's manifest + image, without installing it
  update <version>    install a release; keep it only if the health check passes
  recover             finish/undo an update that was interrupted (also automatic)
  history             every update attempt so far

The update is a state machine. The phase is saved BEFORE each risky step:

  IDLE -> VERIFYING -> INSTALLING -> CHECKING -> IDLE (committed)
              |                          |
              v                          v
          IDLE (rejected)          ROLLING_BACK -> IDLE (rolled back)
"""

import argparse
import json
import os
import subprocess
import sys
import time

AGENT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AGENT_DIR)
import history                        # noqa: E402
import manifest                       # noqa: E402
import runtime                        # noqa: E402
import state as st                    # noqa: E402

HEALTH_CHECK = os.path.join(AGENT_DIR, 'health_check.py')


def say(msg):
    print(f'[{time.strftime("%H:%M:%S")}] {msg}', flush=True)


def run_health_check():
    """Run health_check.py --json. Returns (healthy, list of failed checks)."""
    r = subprocess.run([sys.executable, HEALTH_CHECK, '--json'],
                       capture_output=True, text=True)
    try:
        report = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return False, [f'health check crashed: {r.stderr.strip()[-200:]}']
    failed = [f'{c["name"]}: {c["detail"]}' for c in report['checks'] if not c['ok']]
    return report['healthy'] and r.returncode == 0, failed


# ---------------------------------------------------------------- update ----

def update(version):
    s = st.load()
    if s.phase != st.IDLE:
        say(f'previous update was interrupted (phase {s.phase}) - recovering first')
        recover()
        s = st.load()
    if s.current is None:
        say('agent not initialised - run: init <version>')
        return 1
    if version == s.current:
        say(f'{version} is already the current version - nothing to do')
        return 0
    old = s.current
    started = time.time()

    # 1. VERIFYING: robot is untouched until the release is proven genuine
    s.candidate, s.phase = version, st.VERIFYING
    st.save(s)
    say(f'verifying {version} ...')
    try:
        m = manifest.load(version)
        manifest.verify(m, firmware_version=s.firmware)
    except manifest.ManifestError as e:
        s.candidate, s.phase = None, st.IDLE
        st.save(s)
        history.record(action='update', from_version=old, to_version=version,
                       result='rejected', reason=str(e))
        say(f'REJECTED: {e}')
        say(f'robot untouched, still on {old}')
        return 1

    # 2. INSTALLING: switch the container to the candidate
    s.phase = st.INSTALLING
    st.save(s)
    say(f'installing {version} (was {old}) ...')
    try:
        runtime.switch_to(version)
        install_error = None
    except RuntimeError as e:
        install_error = str(e)

    # 3. CHECKING: is the robot actually working on the new version?
    if install_error is None:
        s.phase = st.CHECKING
        st.save(s)
        say('running health check on the new version ...')
        healthy, failed = run_health_check()
    else:
        healthy, failed = False, [f'install: {install_error}']

    if healthy:
        s.previous, s.current, s.candidate, s.phase = old, version, None, st.IDLE
        st.save(s)
        history.record(action='update', from_version=old, to_version=version,
                       result='committed', seconds=round(time.time() - started, 1))
        say(f'health check PASSED - {version} committed')
        return 0

    for f in failed:
        say(f'health check FAILED - {f}')
    rolled_ok, rb_failed = rollback(s, old)
    history.record(action='update', from_version=old, to_version=version,
                   result='rolled_back' if rolled_ok else 'rollback_unhealthy',
                   reason='; '.join(failed), rollback_failures=rb_failed,
                   seconds=round(time.time() - started, 1))
    return 1


def rollback(s, target):
    """Go back to `target` (the last trusted version) and check it again."""
    s.phase = st.ROLLING_BACK
    st.save(s)
    say(f'ROLLING BACK to {target} ...')
    try:
        runtime.switch_to(target)
        healthy, failed = run_health_check()
    except RuntimeError as e:
        healthy, failed = False, [f'rollback install: {e}']
    s.candidate, s.phase = None, st.IDLE
    st.save(s)
    if healthy:
        say(f'rolled back - robot healthy on {target}')
    else:
        say(f'WARNING: robot still unhealthy after rollback to {target}: {"; ".join(failed)}')
    return healthy, failed


# --------------------------------------------------------------- recover ----

def recover():
    """Called at start-up: an update that never finished must not stay installed."""
    s = st.load()
    if s.phase == st.IDLE:
        say('nothing to recover')
        return 0
    if s.phase == st.VERIFYING:
        # robot was never touched
        say(f'interrupted while verifying {s.candidate} - robot untouched, cancelling')
        s.candidate, s.phase = None, st.IDLE
        st.save(s)
        history.record(action='recover', to_version=s.current, result='cancelled')
        return 0
    say(f'interrupted in phase {s.phase} (candidate {s.candidate}) - '
        f'returning to last trusted version {s.current}')
    healthy, failed = rollback(s, s.current)
    history.record(action='recover', to_version=s.current,
                   result='recovered' if healthy else 'recovery_unhealthy',
                   reason='; '.join(failed))
    return 0 if healthy else 1


# ------------------------------------------------------- other commands ----

def cmd_status(_):
    s = st.load()
    print(f'running container : {runtime.running_version() or "none"}')
    print(f'current (trusted) : {s.current or "unknown - run: init <version>"}')
    print(f'previous          : {s.previous or "-"}')
    print(f'candidate         : {s.candidate or "-"}')
    print(f'phase             : {s.phase}')
    print(f'state file        : {st.STATE_FILE}')


def cmd_init(args):
    m = manifest.load(args.version)
    manifest.verify(m)
    st.save(st.State(current=args.version))
    print(f'agent initialised: current version = {args.version}')


def cmd_verify(args):
    s = st.load()
    try:
        manifest.verify(manifest.load(args.version), firmware_version=s.firmware)
    except manifest.ManifestError as e:
        print(f'REJECTED {args.version}: {e}')
        return 1
    print(f'OK {args.version}: manifest valid, image fingerprint matches')
    return 0


def cmd_history(_):
    entries = history.read_all()
    if not entries:
        print('no updates yet')
        return
    for e in entries:
        frm = e.get('from_version', '')
        arrow = f'{frm} -> {e.get("to_version", "")}' if frm else e.get('to_version', '')
        line = f'{e["time"]}  {e["action"]:7s} {arrow:28s} {e["result"].upper()}'
        if e.get('reason'):
            line += f'  ({e["reason"][:90]})'
        print(line)


def main():
    if 'ROS_DISTRO' not in os.environ:
        sys.exit('ROS 2 is not loaded - run: source /opt/ros/jazzy/setup.bash')
    p = argparse.ArgumentParser(prog='update_agent', description='robot-update agent')
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('status')
    sub.add_parser('init').add_argument('version')
    sub.add_parser('verify').add_argument('version')
    sub.add_parser('update').add_argument('version')
    sub.add_parser('recover')
    sub.add_parser('history')
    args = p.parse_args()
    handlers = {
        'status': cmd_status, 'init': cmd_init, 'verify': cmd_verify,
        'update': lambda a: update(a.version), 'recover': lambda a: recover(),
        'history': cmd_history,
    }
    try:
        code = handlers[args.cmd](args)
    except manifest.ManifestError as e:
        print(f'error: {e}')
        code = 1
    sys.exit(code or 0)


if __name__ == '__main__':
    main()
