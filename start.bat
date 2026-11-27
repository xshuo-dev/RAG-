@echo off
chcp 65001 >nul
setlocal

REM 项目根目录（脚本所在目录，末尾带反斜杠）
set "ROOT=%~dp0"

echo ==============================================
echo   RAG Studio - 一键启动
echo ==============================================
echo.

REM 优先使用项目内虚拟环境，其次使用 PATH 中的 python。
set "PY=%ROOT%.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

where node >nul 2>nul
if errorlevel 1 (
    echo [错误] 未找到 Node.js，请安装 Node.js 20+ 并加入 PATH
    pause
    exit /b 1
)

"%PY%" --version >nul 2>nul
if errorlevel 1 (
    echo [错误] 未找到可用的 Python。
    echo 请创建 .venv 并安装 backend\requirements.txt，或把 python 加入 PATH。
    echo.
    pause
    exit /b 1
)

if not exist "%ROOT%frontend\node_modules" (
    echo [错误] 前端依赖未安装。
    echo 请先运行：cd /d "%ROOT%frontend" ^&^& npm ci
    pause
    exit /b 1
)

echo [1/2] 启动后端服务  http://127.0.0.1:8000
start "RAG-Backend" powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\start-backend.ps1"

echo [2/2] 启动前端服务  http://localhost:5173
start "RAG-Frontend" powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\start-frontend.ps1"

echo.
echo 启动完成！请用浏览器打开：
echo     http://localhost:5173
echo.
echo 管理员首次口令见 backend\data\bootstrap_admin.txt（登录后请立即修改并删除该文件）。
echo 如后端因 JWT_SECRET 缺失而退出，请先按 README 创建 backend\.env。
echo.
echo 提示：分别关闭 "RAG-Backend" 和 "RAG-Frontend" 窗口即可停止对应服务
echo 提示：若后端提示端口被占用，请先关闭已运行的后端窗口
echo.
pause
