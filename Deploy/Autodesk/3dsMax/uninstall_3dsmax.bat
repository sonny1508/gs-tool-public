@echo off
:: Removes GSTools from every 3ds Max version, for this user: the bundles, the vendor copies
:: gs_vendor_setup.ms makes, the GSPipeline hotkey set, the tool preferences, the GSTools menu
:: Max 2023-2024 saved, and what the old per-version installer left behind.
:: install_3dsmax.bat puts the tools back. %LOCALAPPDATA%\GSApplication\GSPipeline stays:
:: Maya and Blender use it too.
setlocal
set "REMOVE=%~dp0..\..\_core\remove.bat"
set "PLUGINS=%USERPROFILE%\AppData\Roaming\Autodesk\ApplicationPlugins"
set "MAXDIR=%USERPROFILE%\AppData\Local\Autodesk\3dsMax"
set "FAILED=0"

tasklist /fi "imagename eq 3dsmax.exe" 2>nul | "%SystemRoot%\System32\find.exe" /i "3dsmax.exe" >nul
if not errorlevel 1 (
    echo [ERROR] 3ds Max is running. Close every 3ds Max window, then run this again.
    set "FAILED=1"
    goto :end
)

call "%REMOVE%" "%PLUGINS%\GlendaStudio.bundle" "%PLUGINS%\GlendaStudioProjects.bundle" "%MAXDIR%\gstools_prefs.json" "%MAXDIR%\common\gstools"
if errorlevel 1 set "FAILED=1"
rd "%MAXDIR%\common" 2>nul

:: One folder per version ("2026 - 64bit"), one per language under it (ENU).
for /d %%V in ("%MAXDIR%\* - 64bit") do for /d %%L in ("%%~V\*") do (
    if exist "%%~L\scripts\" call :clean_version "%%~L"
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0remove_gstools_menu.ps1" "%MAXDIR%"
if errorlevel 1 set "FAILED=1"

:end
if "%FAILED%"=="0" echo [OK] 3ds Max starts without GSTools now.
:: A double-clicked window stays open so the result can be read.
if not defined GS_NO_PAUSE echo %CMDCMDLINE% | "%SystemRoot%\System32\find.exe" /i "%~f0" >nul && pause
endlocal & exit /b %FAILED%


:clean_version
:: %1 = a version's user folder, e.g. ...\3dsMax\2026 - 64bit\ENU
:: GSPipeline\ is the hotkey set gs_menu_startup.ms made; where it was the active set, Max
:: falls back to its default keys.
set "D=%~1"
call "%REMOVE%" "%D%\scripts\NikScripts" "%D%\scripts\PolySmoother" "%D%\scripts\TexelDensityTool" ^
    "%D%\scripts\startup\gs_menu_startup.ms" "%D%\scripts\startup\gs_vendor_setup.ms" ^
    "%D%\scripts\startup\projects_menu.ms" "%D%\scripts\startup\UVTools_loader.mse" ^
    "%D%\scripts\startup\polysmoother_autoload.mse" ^
    "%D%\usermacros\01_General" "%D%\usermacros\02_UV" "%D%\usermacros\03_Normals" ^
    "%D%\usermacros\04_Review" "%D%\usermacros\05_File_IO" "%D%\usermacros\06_Projects" ^
    "%D%\usermacros\GSTools-*.mcr" "%D%\usermacros\PolySmoother-*.mcr" ^
    "%D%\usericons\CustomNormalsToolIcon_*" "%D%\usericons\NikScripts_uvtools_*" ^
    "%D%\GSPipeline"
if errorlevel 1 set "FAILED=1"
exit /b 0
