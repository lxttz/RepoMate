@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ==========================================
echo   码仓管家 RepoMate 打包脚本
echo ==========================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未找到 python，请先安装 Python 3.8 及以上版本并加入 PATH。
    goto :failed
)

echo [1/3] 生成应用图标...
python tools\make_icon.py
if errorlevel 1 goto :failed

echo [2/3] 检查并安装 PyInstaller...
python -m PyInstaller --version >nul 2>nul
if errorlevel 1 (
    python -m pip install --disable-pip-version-check pyinstaller
    if errorlevel 1 goto :failed
) else (
    echo      已安装 PyInstaller，跳过安装步骤。
)

echo [3/3] 开始打包（首次约需 1-2 分钟）...
python -m PyInstaller --noconfirm --clean repomate.spec
if errorlevel 1 goto :failed

echo.
echo ==========================================
echo   打包完成：dist\RepoMate.exe
echo   该 exe 为单文件版本，可直接双击运行或分发给他人。
echo ==========================================
pause
exit /b 0

:failed
echo.
echo [失败] 打包未完成，请查看上面的错误信息。
pause
exit /b 1
