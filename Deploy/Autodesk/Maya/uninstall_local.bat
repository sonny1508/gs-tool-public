@echo off
:: Removes the studio's Maya tools for this user: Documents\maya\GlendaStudio, our files in
:: modules\ and plug-ins\ (the ones this tree's installer copies), and the studio shelves
:: Maya saved into each version's prefs, which would load again without their tools.
:: install_local.bat puts the tools back. %LOCALAPPDATA%\GSApplication\GSPipeline stays:
:: 3ds Max and Blender use it too.
setlocal
set "REMOVE=%~dp0..\..\_core\remove.bat"
set "SRC=%~dp0..\..\..\Environment\Autodesk\Maya"
set "MAYA=%USERPROFILE%\Documents\maya"
set "FAILED=0"

tasklist /fi "imagename eq maya.exe" 2>nul | "%SystemRoot%\System32\find.exe" /i "maya.exe" >nul
if not errorlevel 1 (
    echo [ERROR] Maya is running. Close every Maya window, then run this again.
    set "FAILED=1"
    goto :end
)

call "%REMOVE%" "%MAYA%\GlendaStudio"
if errorlevel 1 set "FAILED=1"
for %%S in (modules plug-ins) do for %%F in ("%SRC%\%%S\*") do (
    call "%REMOVE%" "%MAYA%\%%S\%%~nxF"
    if errorlevel 1 set "FAILED=1"
)

:: Shelves: shelf_GSPipeline.mel is built by GSPipeline.py, the others come from shelves\.
for /d %%V in ("%MAYA%\20*") do (
    call "%REMOVE%" "%%~V\prefs\shelves\shelf_GSPipeline.mel" "%%~V\prefs\shelves\shelf_GSTools.mel" "%%~V\prefs\shelves\shelf_GIANTS.mel"
    if errorlevel 1 set "FAILED=1"
)

:end
if "%FAILED%"=="0" echo [OK] Maya starts without the studio tools now.
:: A double-clicked window stays open so the result can be read.
if not defined GS_NO_PAUSE echo %CMDCMDLINE% | "%SystemRoot%\System32\find.exe" /i "%~f0" >nul && pause
endlocal & exit /b %FAILED%

