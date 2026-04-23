@echo off
chcp 65001 >nul
echo ============================================
echo   智能博弈模型系统 - 一键启动
echo ============================================
echo.
echo [1/2] 启动后端 FastAPI (端口 5000)...
start "Backend - FastAPI:5000" cmd /k "cd /d %~dp0 && uvicorn backend.main:app --reload --port 5000"

echo [2/2] 启动前端 Vite (端口 3000)...
start "Frontend - Vite:3000" cmd /k "cd /d %~dp0frontend && npm run dev"

echo.
echo 等待服务启动...
timeout /t 4 /nobreak >nul

echo 打开浏览器: http://localhost:3000
start http://localhost:3000

echo.
echo 服务已启动:
echo   前端: http://localhost:3000
echo   后端: http://localhost:5000/docs
echo.
echo 关闭对应终端窗口即可停止服务。
