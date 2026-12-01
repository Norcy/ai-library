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
"$python" -m venv "$state_dir/venv"
"$state_dir/venv/bin/python" -m pip install 'playwright==1.65.2'
"$state_dir/venv/bin/python" -m playwright install chromium
