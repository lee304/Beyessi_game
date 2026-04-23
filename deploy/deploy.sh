#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# 智能博弈模型系统 - 服务器一键部署脚本
# 用法: sudo bash deploy/deploy.sh
# ============================================================

APP_DIR="/opt/game-theory"
APP_USER="www-data"

echo "=========================================="
echo "  智能博弈模型系统 - 一键部署"
echo "=========================================="

# ---------- 1. 系统依赖 ----------
echo ""
echo "[1/7] 安装系统依赖..."
apt-get update -qq
apt-get install -y -qq python3.11 python3.11-venv python3-pip nginx curl

# Node.js (通过 NodeSource 安装 LTS 版本)
if ! command -v node &>/dev/null || [[ "$(node -v | cut -d. -f1 | tr -d v)" -lt 18 ]]; then
    echo "  安装 Node.js 18..."
    curl -fsSL https://deb.nodesource.com/setup_18.x | bash -
    apt-get install -y -qq nodejs
fi
echo "  Python: $(python3.11 --version)"
echo "  Node:   $(node --version)"
echo "  npm:    $(npm --version)"

# ---------- 2. Python 虚拟环境 ----------
echo ""
echo "[2/7] 配置 Python 虚拟环境..."
cd "$APP_DIR"
python3.11 -m venv .venv
source .venv/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -e .
echo "  Python 依赖安装完成"

# ---------- 3. 构建前端 ----------
echo ""
echo "[3/7] 构建前端静态文件..."
cd "$APP_DIR/frontend"
npm install --silent
npm run build
echo "  前端构建完成 -> frontend/dist/"

# ---------- 4. 环境配置 ----------
echo ""
echo "[4/7] 检查环境配置..."
cd "$APP_DIR"
if [ ! -f .env ]; then
    SERVER_IP=$(hostname -I | awk '{print $1}')
    cat > .env <<EOF
CORS_ORIGINS=http://${SERVER_IP}
EXTERNAL_DATA_ROOT=${APP_DIR}
EOF
    echo "  已自动生成 .env (服务器 IP: ${SERVER_IP})"
    echo "  如需修改请编辑: ${APP_DIR}/.env"
else
    echo "  .env 已存在，跳过"
fi

# ---------- 5. 文件权限 ----------
echo ""
echo "[5/7] 设置文件权限..."
chown -R "$APP_USER":"$APP_USER" "$APP_DIR/backend/data"
chmod 755 "$APP_DIR/backend/data"
echo "  数据目录权限已设置"

# ---------- 6. nginx 配置 ----------
echo ""
echo "[6/7] 配置 nginx..."
cp "$APP_DIR/deploy/nginx.conf" /etc/nginx/sites-available/game-theory
ln -sf /etc/nginx/sites-available/game-theory /etc/nginx/sites-enabled/game-theory
# 移除默认站点（避免冲突）
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl restart nginx
echo "  nginx 配置完成"

# ---------- 7. systemd 服务 ----------
echo ""
echo "[7/7] 配置 systemd 服务..."
cp "$APP_DIR/deploy/game-theory.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable game-theory
systemctl restart game-theory
echo "  后端服务已启动"

# ---------- 验证 ----------
echo ""
echo "=========================================="
echo "  部署完成！等待服务启动..."
echo "=========================================="
sleep 3

# 检查后端
if curl -sf http://127.0.0.1:5000/ > /dev/null 2>&1; then
    echo "  [OK] 后端 API 正常"
else
    echo "  [!!] 后端未响应，请检查: journalctl -u game-theory -f"
fi

# 检查 nginx
SERVER_IP=$(hostname -I | awk '{print $1}')
if curl -sf "http://127.0.0.1/" > /dev/null 2>&1; then
    echo "  [OK] nginx 正常"
else
    echo "  [!!] nginx 未响应，请检查: journalctl -u nginx -f"
fi

echo ""
echo "  访问地址: http://${SERVER_IP}"
echo "  API 文档: http://${SERVER_IP}/api/docs"
echo ""
echo "  常用命令:"
echo "    查看后端日志: journalctl -u game-theory -f"
echo "    重启后端:     sudo systemctl restart game-theory"
echo "    重启 nginx:   sudo systemctl restart nginx"
echo "=========================================="
