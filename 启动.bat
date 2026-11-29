@echo off
setlocal enabledelayedexpansion
rem 咕咚校园 - 备用启动方式（保留黑框，方便看报错）
cd /d "%~dp0"

if not exist "咕咚校园.py" (
    echo 找不到 咕咚校园.py，请使用完整文件夹。
    pause
    exit /b 1
)

set "PYW="

rem 1) PATH 里的 pythonw：先确认同目录 python.exe 能 import tkinter
for /f "delims=" %%P in ('where pythonw 2^>nul') do (
    if not defined PYW if exist "%%~dpPpython.exe" (
        "%%~dpPpython.exe" -c "import tkinter" >nul 2>nul
        if not errorlevel 1 set "PYW=%%P"
    )
)

rem 2) 常见安装目录：%LOCALAPPDATA%\Programs\Python\Python3*
if not defined PYW (
    for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
        if not defined PYW if exist "%%D\pythonw.exe" (
            "%%D\python.exe" -c "import tkinter" >nul 2>nul
            if not errorlevel 1 set "PYW=%%D\pythonw.exe"
        )
    )
)

if defined PYW (
    start "" "!PYW!" "咕咚校园.py"
    exit /b 0
)

echo 没有找到带 tkinter 的 Python。
echo 请安装 Python 3.8+ 并勾选 Add Python to PATH，再试一次。
pause
exit /b 1
