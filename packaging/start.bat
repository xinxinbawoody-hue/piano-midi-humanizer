@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "python\python.exe" (
  echo 请先把整个压缩包解压出来，再双击里面的 start.bat
  pause
  exit /b 1
)
echo 正在启动软件，第一次可能要等几秒...
"python\python.exe" "app\app.py" %*
pause
