@echo off
setlocal

:: Check for admin rights and re-launch elevated if needed
net session >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo Requesting administrator privileges...
    powershell -Command "Start-Process cmd -ArgumentList '/c, \"%~f0\" %*' -Verb RunAs -Wait"
    exit /b
)

echo LAN Device Inventory Agent Installer (Windows)
echo ==============================================

if "%~1"=="" (
    echo Usage: install_windows.bat ^<server_url^> ^<token^>
    echo Example: install_windows.bat http://192.168.1.100:8000 my_secret_token
    exit /b 1
)

if "%~2"=="" (
    echo Usage: install_windows.bat ^<server_url^> ^<token^>
    echo Example: install_windows.bat http://192.168.1.100:8000 my_secret_token
    exit /b 1
)

set SERVER_URL=%~1
set TOKEN=%~2
set AGENT_DIR=%LOCALAPPDATA%\LAN_Agent
set AGENT_FILE=%AGENT_DIR%\agent.py
set CONFIG_FILE=%AGENT_DIR%\agent_config.json
set TASK_NAME=LAN_Device_Inventory_Agent

echo Creating installation directory: %AGENT_DIR%
if not exist "%AGENT_DIR%" mkdir "%AGENT_DIR%"

echo Copying agent.py...
if not exist "agent.py" (
    echo Error: agent.py not found in current directory. Please run this script from the project root.
    exit /b 1
)
copy /Y "agent.py" "%AGENT_FILE%" >nul

echo Writing configuration to %CONFIG_FILE%...
echo { > "%CONFIG_FILE%"
echo   "server_url": "%SERVER_URL%", >> "%CONFIG_FILE%"
echo   "token": "%TOKEN%", >> "%CONFIG_FILE%"
echo   "report_interval_seconds": 300 >> "%CONFIG_FILE%"
echo } >> "%CONFIG_FILE%"

echo Looking for Python...
where pythonw >nul 2>nul
if %ERRORLEVEL% equ 0 (
    set PYTHON_EXE=pythonw
) else (
    where python >nul 2>nul
    if %ERRORLEVEL% equ 0 (
        set PYTHON_EXE=python
    ) else (
        echo Error: python is not in your PATH. Please install Python 3.
        exit /b 1
    )
)

echo Registering Task Scheduler task (%TASK_NAME%)...
schtasks /create /tn "%TASK_NAME%" /tr "%PYTHON_EXE% \"%AGENT_FILE%\"" /sc onlogon /f >nul
if %ERRORLEVEL% neq 0 (
    echo Failed to create scheduled task.
    exit /b 1
)

echo Starting the agent immediately...
schtasks /run /tn "%TASK_NAME%" >nul

echo.
echo Installation successful!
echo The agent will now run in the background and start automatically on user logon.
echo.
echo UNINSTALL INSTRUCTIONS:
echo 1. Open Command Prompt and run: schtasks /delete /tn "%TASK_NAME%" /f
echo 2. Delete the directory: %AGENT_DIR%
echo.
pause
