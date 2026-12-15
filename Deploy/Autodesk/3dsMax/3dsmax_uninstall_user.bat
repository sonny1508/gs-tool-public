@echo off
:: Removes every 3ds Max file GSTools put on this machine for this user, for every Max
:: version: the bundles, the vendor copies gs_vendor_setup.ms makes, the GSPipeline hotkey
:: set, the tool preferences, and what the old per-version installer left behind.
:: 3dsmax_install_user.bat puts the tools back.
:: Not removed: %LOCALAPPDATA%\GSApplication\GSPipeline (Maya and Blender use it too) and,
:: on 2023-2024, the GSTools entry Max saved into its menu file (it stays, with no tools
:: behind it, until the menus are reset in Customize User Interface).
setlocal EnableDelayedExpansion

tasklist /fi "imagename eq 3dsmax.exe" 2>nul | "%SystemRoot%\System32\find.exe" /i "3dsmax.exe" >nul
if not errorlevel 1 (
    echo [ERROR] 3ds Max is running. Close every 3ds Max window, then run this again.
    set "RESULT=1"
    goto :end
)

set "PLUGINS=%USERPROFILE%\AppData\Roaming\Autodesk\ApplicationPlugins"
set "MAXDIR=%USERPROFILE%\AppData\Local\Autodesk\3dsMax"
set "REMOVED=0"

call :rmdir "%PLUGINS%\GlendaStudio.bundle"
call :rmdir "%PLUGINS%\GlendaStudioProjects.bundle"
call :rmfile "%MAXDIR%\gstools_prefs.json"
call :rmdir "%MAXDIR%\common\gstools"
rd "%MAXDIR%\common" 2>nul

:: One folder per version ("2026 - 64bit"), one per language under it (ENU).
for /d %%V in ("%MAXDIR%\* - 64bit") do for /d %%L in ("%%~V\*") do (
    if exist "%%~L\scripts\" call :clean_version "%%~L"
)

echo.
echo [OK] Removed %REMOVED% item(s). 3ds Max now starts without GSTools.
set "RESULT=0"

:end
:: A double-clicked window stays open so the result can be read.
echo %CMDCMDLINE% | "%SystemRoot%\System32\find.exe" /i "%~nx0" >nul && pause
endlocal & exit /b %RESULT%


:clean_version
:: %1 = a version's user folder, e.g. ...\3dsMax\2026 - 64bit\ENU
set "D=%~1"
call :rmdir "%D%\scripts\NikScripts"
call :rmdir "%D%\scripts\PolySmoother"
call :rmdir "%D%\scripts\TexelDensityTool"
for %%F in (gs_menu_startup.ms gs_vendor_setup.ms projects_menu.ms UVTools_loader.mse polysmoother_autoload.mse) do (
    call :rmfile "%D%\scripts\startup\%%F"
)
for %%F in (01_General 02_UV 03_Normals 04_Review 05_File_IO 06_Projects) do (
    call :rmdir "%D%\usermacros\%%F"
)
for %%P in ("%D%\usermacros\GSTools-*.mcr" "%D%\usermacros\PolySmoother-*.mcr" "%D%\usericons\CustomNormalsToolIcon_*" "%D%\usericons\NikScripts_uvtools_*") do (
    call :rmfile "%%~fP"
)
:: The hotkey set gs_menu_startup.ms made. Where it was the active set, Max falls back to
:: its default keys at the next start.
call :rmdir "%D%\GSPipeline"
exit /b 0


:rmdir
if not exist "%~1\" exit /b 0
rd /s /q "%~1"
if exist "%~1\" (
    echo [WARN] Could not remove %~1
) else (
    echo Removed %~1
    set /a REMOVED+=1
)
exit /b 0


:rmfile
:: %1 may be a wildcard pattern.
for %%G in ("%~1") do if exist "%%~fG" (
    del /f /q "%%~fG" 2>nul
    if exist "%%~fG" (
        echo [WARN] Could not remove %%~fG
    ) else (
        echo Removed %%~fG
        set /a REMOVED+=1
    )
)
exit /b 0
