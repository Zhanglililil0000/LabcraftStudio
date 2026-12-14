@echo off
cd /d "%~dp0"
set "PY=python"
if not exist "%~dp0.venv\Scripts\python.exe" if exist D:\Anaconda\envs\py313\python.exe (
 set "PY=D:\Anaconda\envs\py313\python.exe"
 set "PATH=D:\Anaconda\envs\py313\Library\bin;%PATH%"
)
if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
"%PY%" main.py
if errorlevel 1 pause
