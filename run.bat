@echo off
setlocal EnableExtensions EnableDelayedExpansion
set "chcp_exe=!SystemRoot!\System32\chcp.com"
rem Keep literal ! characters in paths and forwarded arguments.
setlocal DisableDelayedExpansion
set "chosen="
set "codepage="
for /f "tokens=2 delims=:" %%C in ('"%chcp_exe%"') do set "codepage=%%C"
"%chcp_exe%" 65001 >nul

cd /d "%~dp0" || goto bad_directory
if not exist "main.py" goto missing_main
if exist "main.py\" goto missing_main

if defined LABCRAFT_PYTHON call :try_python "%LABCRAFT_PYTHON:"=%"
if defined chosen goto launch
call :try_python "%~dp0.venv\Scripts\python.exe"
if defined chosen goto launch
call :try_python "%~dp0venv\Scripts\python.exe"
if defined chosen goto launch
if defined CONDA_PREFIX call :try_python "%CONDA_PREFIX%\python.exe"
if defined chosen goto launch
if defined VIRTUAL_ENV call :try_python "%VIRTUAL_ENV%\Scripts\python.exe"
if defined chosen goto launch

for %%V in (-3.13 -3) do (
    for /f "delims=" %%P in ('py %%V -X utf8 -c "import sys; print(sys.executable)" 2^>nul') do call :try_python "%%P"
    if defined chosen goto launch
)
for /f "delims=" %%P in ('"%SystemRoot%\System32\where.exe" python 2^>nul') do call :try_python "%%P"
if defined chosen goto launch

rem Try preferred Conda environments immediately and defer the rest.
set "pending=0"
if exist "%USERPROFILE%\.conda\environments.txt" (
    for /f "usebackq delims=" %%E in ("%USERPROFILE%\.conda\environments.txt") do call :conda_env "%%E"
)
if defined chosen goto launch
for /f "delims=" %%C in ('"%SystemRoot%\System32\where.exe" conda 2^>nul') do call :conda_info "%%C"
if defined chosen goto launch
for %%D in ("%USERPROFILE%" "%LOCALAPPDATA%" "%ProgramData%") do (
    for %%N in (miniconda3 anaconda3) do (
        if exist "%%~D\%%N\condabin\conda.bat" (
            call :conda_info "%%~D\%%N\condabin\conda.bat"
        ) else if exist "%%~D\%%N\Scripts\conda.exe" (
            call :conda_info "%%~D\%%N\Scripts\conda.exe"
        )
        if defined chosen goto launch
    )
)
rem CALL expands each queued env[index] after the FOR index is substituted.
for /l %%I in (1,1,%pending%) do call :try_python "%%env[%%I]%%\python.exe"
if defined chosen goto launch

goto no_python

:try_python
if defined chosen exit /b 0
if /i not "%~x1"==".exe" exit /b 1
if not exist "%~1" exit /b 1
if "%~z1"=="0" exit /b 1
for %%D in ("%~dp1.") do if /i "%%~nxD"=="WindowsApps" exit /b 1
set "candidate=%~f1"
set "prefix=%~dp1"
set "extra="
if exist "%prefix%conda-meta\" goto conda_path
if not exist "%prefix%Library\bin\" goto probe
:conda_path
set "extra=%prefix%Library\bin;%prefix%Scripts;%prefix:~0,-1%;"
:probe
rem Isolate each probe so a rejected environment cannot supply the next one's DLLs.
setlocal EnableDelayedExpansion
set "PATH=!extra!!PATH!"
"!candidate!" -c "import sys; sys.version_info >= (3, 12) or sys.exit(1); import PySide6, pyqtgraph, numpy, matplotlib" >nul 2>&1
if not "!errorlevel!"=="0" exit /b 1
endlocal
set "chosen=%candidate%"
exit /b 0

:conda_info
if defined chosen exit /b
for /f "eol=# tokens=*" %%L in ('call "%~1" info --envs 2^>nul') do call :conda_line "%%L"
exit /b

:conda_line
rem Remove the optional name and active marker, keeping spaces in the prefix.
set "line=%~1"
if "%line:~1,2%"==":\" goto conda_env
if "%line:~0,2%"=="\\" goto conda_env
for /f "tokens=1,*" %%A in ("%line%") do if not "%%B"=="" call :conda_line "%%B"
exit /b

:conda_env
if defined chosen exit /b
if not exist "%~1\python.exe" exit /b
set "name=%~nx1"
if /i not "%name:labcraft=%"=="%name%" goto preferred
if /i not "%name:py313=%"=="%name%" goto preferred
set /a pending+=1 >nul
set "env[%pending%]=%~1"
exit /b
:preferred
call :try_python "%~1\python.exe"
exit /b

:launch
setlocal EnableDelayedExpansion
set "PATH=!extra!!PATH!"
if "!LABCRAFT_DRY_RUN!"=="1" (
    echo(!chosen!
    if defined codepage "%chcp_exe%" !codepage! >nul
    exit /b 0
)
setlocal DisableDelayedExpansion
if defined codepage "%chcp_exe%" %codepage% >nul
"%chosen%" main.py %*
set "result=%errorlevel%"
if not "%result%"=="0" if not "%LABCRAFT_NO_PAUSE%"=="1" pause
exit /b %result%

:no_python
echo 未找到依赖齐全的 Python 3.12 或更高版本环境。请按 README 创建虚拟环境：
echo   PySide6 / pyqtgraph / numpy / matplotlib
echo   py -3.13 -m venv .venv
echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
echo 或使用 Conda 安装依赖：
echo   conda create -n labcraft-py313 -c conda-forge python=3.13 pyside6 pyqtgraph numpy matplotlib
echo 也可以将 LABCRAFT_PYTHON 设为可用的 python.exe 完整路径。
goto failed

:bad_directory
echo 无法进入启动脚本所在目录，请检查目录和访问权限。
goto failed

:missing_main
echo 找不到 main.py，请将 run.bat 放在完整的 Labcraft Studio 源码目录中。

:failed
if defined codepage "%chcp_exe%" %codepage% >nul
if not "%LABCRAFT_NO_PAUSE%"=="1" pause
exit /b 1
