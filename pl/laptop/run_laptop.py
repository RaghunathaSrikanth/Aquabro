#!/usr/bin/env python3
"""Launcher for laptop: starts dashboard (Flask) and vision loop (`main.py`).
Run from any folder: python laptop/run_laptop.py
It will try to use the project's venv python if present at ../venv.
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(HERE, '..'))

# determine python executable (prefer venv in project root)
venv_py = None
if os.name == 'nt':
    candidate = os.path.join(PROJECT_ROOT, 'venv', 'Scripts', 'python.exe')
else:
    candidate = os.path.join(PROJECT_ROOT, 'venv', 'bin', 'python')
if os.path.isfile(candidate):
    venv_py = candidate
else:
    venv_py = sys.executable

print('Using python:', venv_py)

env = os.environ.copy()
# prefer local dashboard API binding to avoid network timeouts
env.setdefault('DASHBOARD_API', 'http://127.0.0.1:5000')
# allow user to override PI_API via env before running this script
env.setdefault('PI_API', env.get('PI_API', 'http://192.168.0.11:5000'))

print('Project root:', PROJECT_ROOT)

def start_dashboard():
    print('Starting Flask dashboard...')
    # run from project root so package imports work
    cmd = [venv_py, '-m', 'flask', 'run', '--host=0.0.0.0']
    env2 = env.copy()
    env2['FLASK_APP'] = 'laptop.dashboard.app'
    p = subprocess.Popen(cmd, cwd=PROJECT_ROOT, env=env2)
    print('Dashboard PID', p.pid)
    return p

def start_main():
    print('Starting vision loop (main.py)...')
    cmd = [venv_py, 'main.py']
    p = subprocess.Popen(cmd, cwd=os.path.join(PROJECT_ROOT, 'laptop'), env=env)
    print('Main PID', p.pid)
    return p

if __name__ == '__main__':
    procs = []
    procs.append(start_dashboard())
    time.sleep(1.0)
    procs.append(start_main())

    print('\nLaunched processes. Press Ctrl-C to stop both.')
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print('Stopping child processes...')
        for p in procs:
            try:
                p.terminate()
            except Exception:
                pass
        print('Done.')
