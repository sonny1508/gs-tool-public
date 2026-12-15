@echo off
:: Removes the studio's Blender tools for this user: the shared common\ folder and, in each
:: version folder this tree deploys (3.6, 4.5, ...), the add-ons, startup scripts and config
:: files its installer copies. Read from this tree, so a new add-on needs nothing here.
:: Blender's preferences keep the GSTools_Common script folder and the enabled add-ons;
:: with their files gone Blender skips them. install_blender.bat puts the tools back.
:: %LOCALAPPDATA%\GSApplication\GSPipeline stays: Maya and 3ds Max use it too.
setlocal
set "REMOVE=%~dp0..\_core\remove.bat"
set "SRC=%~dp0..\..\Environment\Blender"
set "BL=%USERPROFILE%\AppData\Roaming\Blender Foundation\Blender"
set "FAILED=0"

tasklist /fi "imagename eq blender.exe" 2>nul | "%SystemRoot%\System32\find.exe" /i "blender.exe" >nul
if not errorlevel 1 (
    echo [ERROR] Blender is running. Close every Blender window, then run this again.
    set "FAILED=1"
    goto :end
)

call "%REMOVE%" "%BL%\common"
if errorlevel 1 set "FAILED=1"
for /d %%V in ("%SRC%\*") do if /i not "%%~nxV"=="common" call :clean_version "%%~nxV"

:end
if "%FAILED%"=="0" echo [OK] Blender starts without the studio tools now.
:: A double-clicked window stays open so the result can be read.
if not defined GS_NO_PAUSE echo %CMDCMDLINE% | "%SystemRoot%\System32\find.exe" /i "%~f0" >nul && pause
endlocal & exit /b %FAILED%


:clean_version
:: %1 = a version folder name, e.g. 3.6
for %%S in ("scripts\addons" "scripts\startup" "config") do (
    for /d %%I in ("%SRC%\%~1\%%~S\*") do call :remove "%BL%\%~1\%%~S\%%~nxI"
    for %%I in ("%SRC%\%~1\%%~S\*") do call :remove "%BL%\%~1\%%~S\%%~nxI"
)
exit /b 0


:remove
call "%REMOVE%" "%~1"
if errorlevel 1 set "FAILED=1"
exit /b 0
