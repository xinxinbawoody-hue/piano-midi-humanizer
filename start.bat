@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动【流行钢琴 MIDI 力度拟人化工作台】...
python app.py
pause
