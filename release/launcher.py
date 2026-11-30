import os
from pathlib import Path
import sys

import certifi
from playwright.__main__ import main as playwright_main

from library import main

# 独立发布包的 Python 使用随包证书，避免依赖构建机器的 Homebrew 路径。
os.environ.setdefault('SSL_CERT_FILE', certifi.where())
os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(Path.home() / 'Library/Caches/AI Library'))

if sys.argv[1:] == ['--install-browser']:
    sys.argv[1:] = ['install', 'chromium', '--no-shell']
    playwright_main()
sys.exit(main())
