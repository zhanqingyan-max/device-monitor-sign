import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
TARGETS = ['poll.py', 'server.py']
DETACHED = 0x00000008 | 0x00000200

procs = {}


def alive(name):
    p = procs.get(name)
    return p is not None and p.poll() is None


while True:
    for name in TARGETS:
        if not alive(name):
            try:
                procs[name] = subprocess.Popen([PY, os.path.join(ROOT, name)], cwd=ROOT,
                                               creationflags=DETACHED)
                print(time.strftime('%H:%M:%S'), '拉起', name, 'pid', procs[name].pid)
            except Exception as e:
                print(time.strftime('%H:%M:%S'), '拉起', name, '失败', e)
    time.sleep(60)
