#!/bin/sh
set -eu

state_dir=${LIBRARY_STATE_DIR:-"$HOME/.shenzhen-library-ai"}
python=${AI_LIBRARY_PYTHON:-python3}
version_check='import sys; sys.exit(sys.version_info < (3, 10))'
if ! "$python" -c "$version_check"; then
    for candidate in /opt/homebrew/bin/python3 /usr/local/bin/python3; do
        if [ -x "$candidate" ] && "$candidate" -c "$version_check"; then
            python=$candidate
            break
        fi
    done
fi
if ! "$python" -c "$version_check"; then
    printf '%s\n' '首次登录需要 Python 3.10 或更新版本。' >&2
    exit 1
fi
umask 077
mkdir -p "$state_dir"
"$python" - "$state_dir" <<'PYTHON'
import fcntl
from pathlib import Path
import subprocess
import sys

state = Path(sys.argv[1])
venv = state / 'venv'
python = venv / 'bin/python'

# 两种借阅服务可能同时触发首次登录，串行准备同一个环境，避免并行修改依赖。
with (state / 'setup.lock').open('a') as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    for command in (
        (sys.executable, '-m', 'venv', venv),
        (python, '-m', 'pip', 'install', 'playwright==1.65.2'),
        (python, '-m', 'playwright', 'install', '--no-shell', 'chromium'),
    ):
        result = subprocess.run(command)
        if result.returncode:
            sys.exit(result.returncode)
PYTHON
