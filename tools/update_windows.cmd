@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
title Music to MIDI - Offline update
set "MTM_UPDATE_WRAPPED=1"
set "result=1"
echo Music to MIDI - 离线升级 / Offline update
if not exist "%~dp0PortableUpdate.exe" goto missing
if not exist "%~dp0payload.zip" goto missing
"%~dp0PortableUpdate.exe" %*
set "result=%errorlevel%"
if "%result%"=="0" goto finish
if "%result%"=="2" goto finish
echo 请查看上方错误。若程序未启动，请完整解压到本机可写目录，检查安全软件记录和临时目录权限。
echo If the updater did not start, extract all files to a writable local folder. Check security software and TEMP permissions.
goto finish
:missing
echo 升级文件不完整。请解压整个压缩包，再运行 Update.cmd。
echo Files missing. Extract the entire archive before running Update.cmd.
:finish
if "%~1"=="" pause
exit /b %result%
