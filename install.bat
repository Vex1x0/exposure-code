@echo off
setlocal
cd /d "%~dp0"

echo Installing Exposure Project Alpha 1.3 as a global command...
python -m pip install -e .
if errorlevel 1 goto failed

for /f "delims=" %%S in ('python -c "import os, site; print(os.path.join(os.path.dirname(site.getusersitepackages()), 'Scripts'))"') do set "SCRIPTDIR=%%S"
if not defined SCRIPTDIR goto noscripts

where exposure >nul 2>nul
if errorlevel 1 goto addpath

echo.
echo OK: "exposure" command is available.
echo Test it from any folder:
echo   cd %USERPROFILE%\Desktop
echo   exposure
goto done

:addpath
echo.
echo Adding Python Scripts folder to your user PATH:
echo   %SCRIPTDIR%
powershell -NoProfile -Command "$s='%SCRIPTDIR%'; $p=[Environment]::GetEnvironmentVariable('Path','User'); if (-not $p) { $p='' }; if (($p -split ';') -notcontains $s) { [Environment]::SetEnvironmentVariable('Path', ($p.TrimEnd(';') + ';' + $s).TrimStart(';'), 'User') }"
if errorlevel 1 goto failed
set "PATH=%PATH%;%SCRIPTDIR%"

where exposure >nul 2>nul
if errorlevel 1 goto notfound

echo.
echo OK: "exposure" command is available.
echo Open a NEW CMD window, then test it from any folder:
echo   cd %USERPROFILE%\Desktop
echo   exposure
goto done

:noscripts
echo Could not find the Python Scripts folder.
goto failed

:notfound
echo.
echo "exposure" is still not on PATH. Add this folder manually:
echo   %SCRIPTDIR%
goto failed

:failed
echo Install did not finish.
exit /b 1

:done
echo Creating desktop shortcut...
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Exposure.lnk'); $s.TargetPath='cmd.exe'; $s.Arguments='/k exposure'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0assets\exposure.ico,0'; $s.Save()"
exit /b 0
