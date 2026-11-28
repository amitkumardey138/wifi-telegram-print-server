@echo off
rem Put a copy of this file in the Windows Startup folder (Win+R -> shell:startup).
rem It waits for Wi-Fi to come up, then starts the print server in a minimized window.
rem Change the path below if your printserver folder is somewhere else.
timeout /t 15 /nobreak >nul
start "Print Server" /min cmd /c ""%USERPROFILE%\Desktop\printserver\start.bat""
