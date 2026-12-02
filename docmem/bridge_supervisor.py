"""Start and recover the local document bridge without touching unrelated services."""

import json
import os
import signal
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

BRIDGE = Path.home() / 'work/2026/local_web_bridge'
API = 'http://127.0.0.1:8000/w/api.php?action=query&meta=siteinfo&siprop=general&format=json&formatversion=2'


def healthy():
    try:
        with urllib.request.urlopen(API, timeout=10) as response:
            general = json.load(response)['query']['general']
            return general.get('script') == '/w/index.php' and general.get('server') == 'http://127.0.0.1:8000'
    except (OSError, ValueError, KeyError):
        return False


def listener_pids():
    p = subprocess.run(['fuser', '-n', 'tcp', '8000'], capture_output=True, text=True)
    return [int(x) for x in p.stdout.split() if x.isdigit()]


def restart():
    for pid in listener_pids():
        proc = Path('/proc') / str(pid)
        try:
            cwd = (proc / 'cwd').resolve(strict=True)
            cmd = (proc / 'cmdline').read_bytes().replace(b'\0', b' ')
        except FileNotFoundError:
            continue
        if cwd != BRIDGE.resolve() or b'uvicorn' not in cmd or b'app:app' not in cmd:
            raise RuntimeError(f'port 8000 is occupied by non-bridge process {pid}')
        os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + 15
    while listener_pids():
        if time.monotonic() >= deadline:
            raise RuntimeError('bridge did not release port 8000 after termination')
        time.sleep(0.2)
    env = os.environ.copy()
    for name in ('DOCMEM_CONFLUENCE_TOKEN', 'DOCMEM_API_KEY', 'DOCMEM_MEDIAWIKI_PASSWORD'):
        env.pop(name, None)
    env['LWB_SOURCES_FILE'] = str(BRIDGE / 'sources.av.json')
    logdir = Path.home() / '.local/share/docmem'
    logdir.mkdir(parents=True, exist_ok=True)
    with (logdir / 'bridge.log').open('a', encoding='utf-8') as log:
        subprocess.Popen([str(BRIDGE / '.venv/bin/python'), '-m', 'uvicorn', 'app:app',
                          '--host', '127.0.0.1', '--port', '8000', '--no-access-log'],
                         cwd=BRIDGE, env=env, stdout=log, stderr=log, start_new_session=True)
    deadline = time.monotonic() + 30
    while not healthy():
        if time.monotonic() >= deadline:
            raise RuntimeError('bridge did not become healthy; see ~/.local/share/docmem/bridge.log')
        time.sleep(0.5)


def ensure():
    if not healthy():
        restart()
