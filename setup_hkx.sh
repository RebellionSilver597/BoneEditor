#!/bin/bash
""" : ; exec /usr/bin/env bash "$0" "$@"
# HKX 解析依赖安装脚本 — 装 soulstruct-havok 到可用的 Python 3.11+
set -e

echo "=== BoneEditor HKX 依赖安装 ==="
echo ""

# 找可用的 Python 3.11+
PYTHON=""
for exe in python3.13 python3.12 python3.11 /usr/local/bin/python3 python3; do
    if command -v $exe &>/dev/null; then
        ver=$($exe --version 2>&1 | grep -oP '\d+\.\d+')
        major=$(echo $ver | cut -d. -f1)
        minor=$(echo $ver | cut -d. -f2)
        if [ "$major" -ge 3 ] && [ "$minor" -ge 11 ]; then
            PYTHON=$exe
            echo "  使用: $PYTHON ($($PYTHON --version))"
            break
        fi
    fi
done

if [ -z "$PYTHON" ]; then
    echo "  ERROR: 未找到 Python 3.11+"
    echo "  请先安装 Python 3.11: https://www.python.org/downloads/"
    exit 1
fi

echo ""
echo "  安装 soulstruct-havok (numpy, scipy 等依赖)..."
$PYTHON -m pip install soulstruct-havok --break-system-packages 2>&1 | tail -5

echo ""
echo "  验证..."
if $PYTHON -c "from soulstruct.havok import HKX; print('OK')" 2>&1; then
    echo "  ✅ soulstruct-havok 安装成功！"
else
    echo "  ❌ 安装失败，请手动运行:"
    echo "     $PYTHON -m pip install soulstruct-havok --break-system-packages"
    exit 1
fi
