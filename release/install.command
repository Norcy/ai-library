#!/bin/sh
set -eu

case "${1:-}" in
    '') ;;
    --skill) ;;
    *) printf '%s\n' '用法：install.command [--skill]' >&2; exit 2 ;;
esac

source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ "$(/usr/bin/uname -m)" != "$(cat "$source_dir/architecture")" ]; then
    printf '%s\n' '这个安装包与当前 Mac 的芯片不匹配。' >&2
    exit 1
fi

version=$("$source_dir/runtime/ai-library" --version)
app_root="$HOME/Library/Application Support/AI Library"
version_dir="$app_root/$version"
command_dir="$HOME/.local/bin"
command_path="$command_dir/ai-library"
if [ -e "$command_path" ] || [ -L "$command_path" ]; then
    case "$(readlink "$command_path" || true)" in
        "$app_root/"*) ;;
        *) printf '%s\n' '安装位置已有其他 ai-library，请先核对。' >&2; exit 1 ;;
    esac
fi
mkdir -p "$app_root" "$command_dir"
if [ ! -d "$version_dir" ]; then
    # 安装完成后才切换命令入口，避免中断时把原本可用的版本换掉。
    stage=$(mktemp -d "$app_root/.install.XXXXXXXX")
    trap 'rm -rf -- "$stage"' EXIT
    /usr/bin/ditto "$source_dir/runtime" "$stage"
    /usr/bin/ditto "$source_dir/skill" "$stage/skill"
    /usr/bin/ditto "$source_dir/licenses" "$stage/licenses"
    mv -h "$stage" "$version_dir"
    trap - EXIT
fi
ln -sfn "$version_dir/ai-library" "$command_path"

if [ "${1:-}" = '--skill' ]; then
    skill_dir="${CODEX_HOME:-$HOME/.codex}/skills/ai-library"
    mkdir -p "$skill_dir"
    cp "$version_dir/skill/SKILL.md" "$skill_dir/SKILL.md"
    printf '已安装可选 Skill：%s\n' "$skill_dir"
fi
printf '已安装 AI Library %s\n运行："%s" --help\n' "$version" "$command_path"
