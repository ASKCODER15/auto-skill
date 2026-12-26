@echo off
setlocal
set "SCRIPT_DIR=%~dp0"
python "%SCRIPT_DIR%..\auto_skill.py" %*
exit /b %ERRORLEVEL%
