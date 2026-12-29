#!/usr/bin/env python3
"""Stable launcher. Releases contain the app; this file stays outside updates."""
import fcntl, json, logging, os, pathlib, shutil, signal, subprocess, sys, tempfile, time
from logging.handlers import RotatingFileHandler

ROOT = pathlib.Path.home() / 'exhibition'
STATE = ROOT / 'state'
RELEASES = ROOT / 'releases'
CONFIG = ROOT / 'config.json'
PYTHON = ROOT / 'venv/bin/python'
STATE.mkdir(parents=True, exist_ok=True)
RELEASES.mkdir(parents=True, exist_ok=True)
log = logging.getLogger('exhibition')
log.setLevel(logging.INFO)
handler = RotatingFileHandler(STATE / 'exhibition.log', maxBytes=1024*1024, backupCount=3)
handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
log.addHandler(handler); log.addHandler(logging.StreamHandler())
lock = open(STATE / 'lock', 'w')
try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError: sys.exit('Already running')
child = None
stopping = False

def stop(signum, frame):
    global stopping
    stopping = True
    if child and child.poll() is None: child.terminate()
signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)

def read_pointer(name):
    p = STATE / name
    return p.read_text().strip() if p.exists() else ''

def write_pointer(name, value):
    p = STATE / name
    tmp = STATE / (name + '.tmp')
    tmp.write_text(value + '\n'); os.replace(tmp, p)

def release_path(name):
    if not name or '/' in name or name.startswith('.'): raise ValueError('invalid release')
    path = RELEASES / name
    if not path.is_dir(): raise ValueError('release missing: ' + name)
    return path

def update():
    cfg = json.loads(CONFIG.read_text())
    url, branch = cfg['github_repo'], cfg.get('branch', 'main')
    if 'REPLACE_WITH_OWNER' in url or not url: return None, 'local / repository not configured'
    temp = pathlib.Path(tempfile.mkdtemp(prefix='.download-', dir=RELEASES))
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GIT_SSH_COMMAND='ssh -oBatchMode=yes -oConnectTimeout=5')
    try:
        log.info('Fetching configured repository, branch %s', branch)
        proc = subprocess.Popen(['git', 'clone', '--depth', '1', '--single-branch', '--branch', branch, '--', url, str(temp / 'repo')], env=env, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try: code = proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL); proc.wait()
            raise TimeoutError('Git operation exceeded 10 seconds')
        if code: raise RuntimeError('Git clone failed (exit %s)' % code)
        repo = temp / 'repo'
        sha = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()
        for name in ('main.py', 'encoder.py', 'config.py', 'output.py', 'effect.py'):
            subprocess.run([str(PYTHON), '-c', 'import ast,sys; ast.parse(open(sys.argv[1]).read())', str(repo/name)], check=True)
        # Dependencies are deliberately installed separately and must match the running environment.
        installed = (ROOT / 'requirements.txt').read_bytes()
        if (repo / 'requirements.txt').read_bytes() != installed: raise ValueError('requirements changed; install dependencies manually first')
        if sha == read_pointer('current'): return None, 'up to date'
        dest = RELEASES / sha
        if not dest.exists(): os.replace(repo, dest)
        log.info('Candidate downloaded: %s', sha)
        return sha, 'update candidate'
    except Exception as e:
        log.warning('Update unavailable: %s', e)
        return None, 'offline / update failed'
    finally: shutil.rmtree(temp, ignore_errors=True)

def launch(name, status, candidate=False):
    global child
    path = release_path(name)
    ready = STATE / 'ready'
    ready.unlink(missing_ok=True)
    env = dict(os.environ, EXHIBITION_CONFIG=str(CONFIG), APP_VERSION=name[:12], APP_UPDATE_STATUS=status, APP_READY_FILE=str(ready), PYTHONUNBUFFERED='1')
    log.info('Starting %s (%s)', name, status)
    if True:
        child = subprocess.Popen([str(PYTHON), str(path / 'main.py')], cwd=path, env=env)
        if candidate:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline and child.poll() is None and not stopping:
                if ready.exists():
                    old = read_pointer('current')
                    if old: write_pointer('previous', old)
                    write_pointer('current', name)
                    log.info('Candidate passed startup health check; activated %s', name)
                    break
                time.sleep(.2)
            else:
                log.error('Candidate failed startup health check; rolling back')
                if child.poll() is None: child.terminate(); child.wait(timeout=5)
                return 1, False
        code = child.wait()
        return code, True

def main():
    # /run/user is recreated on boot; restarts and encoder presses do not fetch again.
    marker = pathlib.Path(os.environ.get('XDG_RUNTIME_DIR', '/tmp')) / 'exhibition-update-attempted'
    candidate, status = None, 'local'
    if not marker.exists():
        marker.touch(); candidate, status = update()
    if candidate and not stopping:
        code, passed = launch(candidate, status, True)
        if not passed and not stopping: status = 'rollback'
        elif passed:
            if code != 75: return code
            status = 'updated'
    while not stopping:
        name = read_pointer('current')
        if not name: log.error('No current release installed'); return 1
        code, _ = launch(name, status)
        if code != 75: return code
        log.info('Encoder requested application restart')
    return 0

if __name__ == '__main__':
    try: sys.exit(main())
    except Exception: log.exception('Supervisor failed'); sys.exit(1)
