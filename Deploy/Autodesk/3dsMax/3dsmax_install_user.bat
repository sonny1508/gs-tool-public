@echo off
:: 3ds Max user install. All copy logic lives in _core\install_core.bat.
:: Every 3ds Max from 2023 on loads the bundles in ApplicationPlugins, so nothing goes into
:: the per-version folders. Both bundles are studio-owned and mirrored: files removed
:: upstream are removed here. From USERPROFILE, not APPDATA, so a wrapper that sets
:: USERPROFILE installs for that user.
setlocal
set "CORE=%~dp0..\..\_core\install_core.bat"
set "SRC=Environment\Autodesk\3dsMax"
set "PLUGINS=%USERPROFILE%\AppData\Roaming\Autodesk\ApplicationPlugins"

call "%CORE%" "%SRC%\GlendaStudio.bundle" "%PLUGINS%\GlendaStudio.bundle" mirror
if errorlevel 1 goto :end
:: Project tools: not in the public copy.
if not exist "%~dp0..\..\..\%SRC%\GlendaStudioProjects.bundle\" goto :end
call "%CORE%" "%SRC%\GlendaStudioProjects.bundle" "%PLUGINS%\GlendaStudioProjects.bundle" mirror

:end
endlocal & exit /b %ERRORLEVEL%
