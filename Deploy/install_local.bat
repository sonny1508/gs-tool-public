@echo off
:: Local install - runs every per-DCC installer in one go: each install_local.bat under
:: Autodesk\, Blender\ and Adobe\, found by name, so a new DCC's installer is picked up
:: without touching this file.
::
:: Every installer copies from the tree it sits in (install_core walks up to the
:: nearest folder holding Environment\). Run this from the share for the published
:: tools, or from a working copy to try changes on this machine without publishing.
setlocal

set "FAILED=0"
:: FOR /R can't take a FOR variable as its root, so each folder goes through :run_all.
for %%D in (Autodesk Blender Adobe) do call :run_all "%~dp0%%D"

echo.
if %FAILED% GTR 0 (
    echo [ERROR] %FAILED% installer^(s^) failed - see above.
    set "RESULT=1"
) else (
    echo [OK] Every DCC installed.
    set "RESULT=0"
)

:: Close on success. On failure, a double-clicked window stays open so the error can be read.
if %RESULT% EQU 0 goto :done
echo %CMDCMDLINE% | "%SystemRoot%\System32\find.exe" /i "%~nx0" >nul && pause
:done
endlocal & exit /b %RESULT%


:run_all
:: %1 = a DCC family folder under Deploy\ (Autodesk, Blender, Adobe)
if not exist "%~1\" exit /b 0
:: With a plain name, FOR /R yields it for every folder, so only the ones that exist run.
for /r "%~1" %%F in (install_local.bat) do if exist "%%F" call :run_one "%%F"
exit /b 0


:run_one
:: %1 = one per-DCC installer
echo.
echo === %~dp1
call "%~1"
if errorlevel 1 (
    echo [FAILED] %~dp1
    set /a FAILED+=1
)
exit /b 0
