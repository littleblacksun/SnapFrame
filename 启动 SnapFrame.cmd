@echo off
rem SnapFrame 启动器：经由脚本启动，可绕开资源管理器双击时的 SmartScreen 声誉拦截
cd /d "%~dp0"
start "" "%~dp0SnapFrame.exe"
exit /b 0