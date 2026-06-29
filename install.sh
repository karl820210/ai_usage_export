#!/usr/bin/env bash
#
# 將 ai-usage-record / ai-usage-record-extract 技能安裝到 Claude Code 或 Cursor 的全域技能目錄。
#
# 來源為本 repo 的 skills/ 目錄；兩個技能彼此以相對路徑互相引用，因此一律一起安裝。
# 複製時排除 __pycache__ 與 *.pyc。
#
# 用法:
#   ./install.sh [--target claude|cursor|both] [--force] [--uninstall]
#
#   ./install.sh                    # 安裝到 Claude 與 Cursor
#   ./install.sh --target claude    # 只裝 Claude Code
#   ./install.sh --force            # 覆寫既有
#   ./install.sh --uninstall        # 移除
#
set -euo pipefail

TARGET="both"
FORCE=0
UNINSTALL=0

while [ $# -gt 0 ]; do
    case "$1" in
        --target) TARGET="${2:-}"; shift 2 ;;
        --target=*) TARGET="${1#*=}"; shift ;;
        --force) FORCE=1; shift ;;
        --uninstall) UNINSTALL=1; shift ;;
        -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
        *) echo "未知參數: $1" >&2; exit 2 ;;
    esac
done

case "$TARGET" in
    claude|cursor|both) ;;
    *) echo "--target 必須是 claude / cursor / both" >&2; exit 2 ;;
esac

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_ROOT="$SCRIPT_DIR/skills"
[ -d "$SOURCE_ROOT" ] || { echo "找不到來源技能目錄: $SOURCE_ROOT" >&2; exit 1; }

SKILL_NAMES=("ai-usage-record" "ai-usage-record-extract")

declare -a KEYS
if [ "$TARGET" = "both" ]; then KEYS=("claude" "cursor"); else KEYS=("$TARGET"); fi

skills_dir_for() {
    case "$1" in
        claude) echo "$HOME/.claude/skills" ;;
        cursor) echo "$HOME/.cursor/skills" ;;
    esac
}

copy_skill_tree() {
    local src="$1" dest="$2"
    rm -rf "$dest"
    mkdir -p "$dest"
    # 用 tar 串流複製並排除 pyc/pycache，相容 macOS/Linux 且保留目錄結構
    ( cd "$src" && tar --exclude='__pycache__' --exclude='*.pyc' -cf - . ) | ( cd "$dest" && tar -xf - )
}

for key in "${KEYS[@]}"; do
    skills_root="$(skills_dir_for "$key")"
    echo ""
    echo "==> $key : $skills_root"

    for name in "${SKILL_NAMES[@]}"; do
        src="$SOURCE_ROOT/$name"
        dest="$skills_root/$name"

        if [ "$UNINSTALL" -eq 1 ]; then
            if [ -d "$dest" ]; then
                rm -rf "$dest"
                echo "   [removed] $name"
            else
                echo "   [skip]    $name（不存在）"
            fi
            continue
        fi

        if [ ! -d "$src" ]; then
            echo "   [skip]    $name（來源缺失: $src）"
            continue
        fi

        if [ -d "$dest" ] && [ "$FORCE" -eq 0 ]; then
            echo "   [skip]    $name（已存在，加 --force 覆寫）"
            continue
        fi

        mkdir -p "$skills_root"
        copy_skill_tree "$src" "$dest"
        echo "   [ok]      $name"
    done
done

echo ""
if [ "$UNINSTALL" -eq 1 ]; then
    echo "完成。"
else
    echo "完成。重新開啟 Claude Code / Cursor session 後即可使用 /ai-usage-record 與 /ai-usage-record-extract。"
fi
