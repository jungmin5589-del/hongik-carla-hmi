"""Launch the installed lab MH profile with balanced camera rendering."""
import os
import subprocess
import sys
from pathlib import Path

if __name__ == '__main__':
    launcher = Path(__file__).resolve().parents[2] / 'start_carla_mh_experiment.py'
    if not launcher.is_file():
        raise SystemExit('The installed HJI MotionHouse launcher is missing.')
    env = dict(os.environ, HONGIK_LAB_BALANCED_CAMERAS='1')
    raise SystemExit(subprocess.call([sys.executable, '-B', str(launcher)], cwd=launcher.parent, env=env))
