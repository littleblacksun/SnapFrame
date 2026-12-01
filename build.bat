@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo [1/3] 检查 PyInstaller ...
if not exist "%~dp0vendor\PyInstaller" (
  echo       首次构建，正在下载 PyInstaller 及其依赖到 vendor\ ...
  python "%~dp0tools\fetch_deps.py"
  if errorlevel 1 goto :err
)

echo [2/3] 打包 SnapFrame.exe ...
set "PYTHONPATH=%~dp0vendor"
python -m PyInstaller --noconfirm --clean --onefile --noconsole --name SnapFrame ^
  --icon "%~dp0icon.ico" ^
  --runtime-tmpdir SnapFrame_runtime ^
  --distpath "%~dp0dist" --workpath "%~dp0..\build\pyinstaller" --specpath "%~dp0..\build" ^
  "%~dp0snapframe.py"
if errorlevel 1 goto :err

echo [3/3] 复制到 %~dp0SnapFrame.exe ...
copy /y "%~dp0dist\SnapFrame.exe" "%~dp0SnapFrame.exe" >nul
if errorlevel 1 goto :err

echo.
echo 构建成功：%~dp0SnapFrame.exe
pause
exit /b 0

:err
echo.
echo 构建失败，请查看上面的报错。
pause
exit /b 1