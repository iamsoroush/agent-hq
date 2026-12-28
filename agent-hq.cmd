@echo off
setlocal
set "root=%USERPROFILE%\.local\share\agent-hq"
if not exist "%root%\venv\Scripts\python.exe" (
    echo Run py -3 install.py from your AgentHQ checkout first. 1>&2
    exit /b 1
)
"%root%\venv\Scripts\python.exe" "%root%\src\start.py" %*
exit /b %errorlevel%
