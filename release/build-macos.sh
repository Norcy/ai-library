#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
build_python=${AI_LIBRARY_BUILD_PYTHON:-python3}
out=${1:-"$root/dist"}
arch=$(/usr/bin/uname -m)
version=$("$build_python" -B "$root/library.py" --version)
work=$(mktemp -d "${TMPDIR:-/tmp}/ai-library-build.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT

bundle="$work/AI Library"
mkdir -p "$out" "$bundle/licenses" "$bundle/skill"
"$build_python" -m PyInstaller --noconfirm --onedir --name ai-library --paths "$root" \
    --distpath "$work/bin" --workpath "$work/work" --specpath "$work" "$root/release/launcher.py"
/usr/bin/ditto "$work/bin/ai-library" "$bundle/runtime"
cp "$root/release/install.command" "$bundle/install.command"
chmod +x "$bundle/install.command"
cp "$root/skill/ai-library/SKILL.md" "$bundle/skill/SKILL.md"
cp "$root/release/INSTALL.md" "$bundle/安装说明.md"
printf '%s\n' "$arch" > "$bundle/architecture"

# 许可证来自本次实际冻结的解释器和第三方依赖，发布包不读取构建机的用户数据。
"$build_python" - "$bundle/licenses" <<'PY'
from importlib.metadata import distribution
from pathlib import Path
import shutil
import sys
import sysconfig

licenses = Path(sys.argv[1])
python_license = Path(sysconfig.get_path('stdlib')) / 'LICENSE.txt'
shutil.copy2(python_license, licenses / 'Python.txt')
for name in ('playwright', 'greenlet', 'certifi', 'pyinstaller'):
    package = distribution(name)
    destination = licenses / name
    destination.mkdir()
    for file in package.files:
        if any(term in file.name.lower() for term in ('license', 'notice', 'copying')):
            shutil.copy2(package.locate_file(file), destination / '__'.join(file.parts))
PY

archive="AI-Library-$version-macos-$arch.zip"
/usr/bin/ditto -c -k --keepParent "$bundle" "$out/$archive"
(cd "$out" && /usr/bin/shasum -a 256 "$archive" > "$archive.sha256")
printf '%s\n' "$out/$archive"
