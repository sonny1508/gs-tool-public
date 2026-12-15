@echo off
:: Local uninstall - runs every per-DCC uninstaller in one go: each uninstall_local.bat under
:: Autodesk\, Blender\ and Adobe\, found by name, like install_local.bat. A DCC that is still
:: open is skipped and reported; close it and run this again.
setlocal

set "FAILED=0"
set "GS_NO_PAUSE=1"
for %%D in (Autodesk Blender Adobe) do call :run_all "%~dp0%%D"

echo.
if %FAILED% GTR 0 (
    echo [ERROR] %FAILED% uninstaller^(s^) did not finish - see above.
    set "RESULT=1"
) else (
    echo [OK] Every DCC's tools removed.
    set "RESULT=0"
)

:: A double-clicked window stays open so the result can be read.
echo %CMDCMDLINE% | "%SystemRoot%\System32\find.exe" /i "%~f0" >nul && pause
endlocal & exit /b %RESULT%


:run_all
:: %1 = a DCC family folder under Deploy\ (Autodesk, Blender, Adobe)
if not exist "%~1\" exit /b 0
:: With a plain name, FOR /R yields it for every folder, so only the ones that exist run.
for /r "%~1" %%F in (uninstall_local.bat) do if exist "%%F" call :run_one "%%F"
exit /b 0


:run_one
:: %1 = one per-DCC uninstaller
echo.
echo === %~dp1
call "%~1"
if errorlevel 1 (
    echo [FAILED] %~dp1
    set /a FAILED+=1
)
exit /b 0
