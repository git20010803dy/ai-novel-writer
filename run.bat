@echo off
rem Novel Agent 启动脚本 (Windows)
rem 用法: run.bat [command] [args...]
rem
rem 示例:
rem   run.bat provider add deepseek ...
rem   run.bat project new my-novel
rem   run.bat chapter write -p my-novel -c "第1章"
rem   run.bat web run --port 8765

setlocal enabledelayedexpansion

set "SCRIPT_DIR=%~dp0"
cd /d "%SCRIPT_DIR%"

if "%~1"=="" goto :help
if "%~1"=="help" goto :help
if "%~1"=="/?" goto :help
if "%~1"=="--help" goto :help

rem 检查是否已安装
pip show novel-agent >nul 2>&1
if errorlevel 1 (
    echo 📦 正在安装 novel-agent...
    pip install -e . --break-system-packages
    if errorlevel 1 (
        echo ❌ 安装失败，请检查 Python 和 pip
        pause
        exit /b 1
    )
    echo ✅ 安装完成
)

rem 执行命令
python -m novel_agent %*
exit /b %ERRORLEVEL%

:help
echo Novel Agent - 智能小说创作助手
echo.
echo 用法: run.bat ^<command^> [args...]
echo.
echo 常用命令:
echo   run.bat provider add ^<name^> --api-key xxx --base-url xxx  添加 Provider
echo   run.bat provider list                                     列出 Provider
echo   run.bat project new ^<name^>                             创建项目
echo   run.bat character new --name xxx --project xxx           创建角色
echo   run.bat chapter write -p ^<proj^> -c ^<chapter^>         写章节
echo   run.bat plot init -p ^<proj^>                            初始化剧情世界
echo   run.bat plot scene -p ^<proj^> -d "场景描述"             运行剧情场景
echo   run.bat web run --port 8765                              启动 Web UI
echo   run.bat logs stats                                       查看 Token 消耗
echo.
echo 完整帮助: run.bat --help
