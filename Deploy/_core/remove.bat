@echo off
:: Deletes each path given: a folder, a file or a wildcard. Prints what it removed.
:: Used by the uninstall_<dcc>.bat wrappers. Exits 1 if anything could not be removed.
setlocal
set "FAILED=0"

:next
if "%~1"=="" goto :done
for %%G in ("%~1") do call :remove_one "%%~fG" "%%~aG"
shift
goto :next

:done
endlocal & exit /b %FAILED%


:remove_one
:: %1 = path, %2 = its attributes (empty when it doesn't exist). Not "if exist path\":
:: that is also true for a file.
set "ATTR=%~2"
if not defined ATTR exit /b 0
if /i "%ATTR:~0,1%"=="d" (rd /s /q "%~1") else (del /f /q "%~1" 2>nul)
if exist "%~1" (
    echo [WARN] Could not remove %~1
    set "FAILED=1"
) else (
    echo Removed %~1
)
exit /b 0
