# 智能博弈模型系统 - 一键启动脚本
$root = $PSScriptRoot

Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  智能博弈模型系统 - 一键启动" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

Write-Host "[1/2] 启动后端 FastAPI (端口 5000)..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root'; uvicorn backend.main:app --reload --port 5000"

Write-Host "[2/2] 启动前端 Vite (端口 3000)..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm run dev"

Write-Host ""
Write-Host "等待服务启动..." -ForegroundColor Gray
Start-Sleep 4

Write-Host "打开浏览器: http://localhost:3000" -ForegroundColor Green
Start-Process "http://localhost:3000"

Write-Host ""
Write-Host "服务已启动:" -ForegroundColor Green
Write-Host "  前端: http://localhost:3000" -ForegroundColor White
Write-Host "  后端: http://localhost:5000/docs" -ForegroundColor White
Write-Host ""
Write-Host "关闭对应终端窗口即可停止服务。" -ForegroundColor Gray
