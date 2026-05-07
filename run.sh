#!/bin/bash
# Novel Agent 启动脚本
# 用法: ./run.sh [command] [args...]
#
# 示例:
#   ./run.sh provider add deepseek ...
#   ./run.sh project new my-novel
#   ./run.sh chapter write -p my-novel -c "第1章"
#   ./run.sh web run --port 8765

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 确保已安装
if ! pip show novel-agent &>/dev/null; then
    echo "📦 正在安装 novel-agent..."
    pip install -e . --break-system-packages
fi

# 解析命令
CMD="${1:-}"
shift 2>/dev/null || true

case "$CMD" in
    "")
        echo "Novel Agent - 智能小说创作助手"
        echo ""
        echo "用法: ./run.sh <command> [args...]"
        echo ""
        echo "常用命令:"
        echo "  ./run.sh provider add <name> --api-key xxx --base-url xxx  添加 Provider"
        echo "  ./run.sh provider list                                      列出 Provider"
        echo "  ./run.sh project new <name>                                创建项目"
        echo "  ./run.sh character new --name xxx --project xxx            创建角色"
        echo "  ./run.sh chapter write -p <proj> -c <chapter>              写章节"
        echo "  ./run.sh plot init -p <proj>                               初始化剧情世界"
        echo "  ./run.sh plot scene -p <proj> -d '场景描述'                  运行剧情场景"
        echo "  ./run.sh web run --port 8765                               启动 Web UI"
        echo "  ./run.sh logs stats                                        查看 Token 消耗"
        echo ""
        echo "完整帮助: ./run.sh --help"
        ;;
    "install")
        echo "📦 安装 novel-agent..."
        pip install -e . --break-system-packages
        echo "✅ 安装完成"
        novel-agent --version
        ;;
    *)
        novel-agent $CMD "$@"
        ;;
esac
