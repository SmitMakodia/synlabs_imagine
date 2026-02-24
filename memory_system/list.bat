@echo off
setlocal

REM Get the directory where this BAT file is located
set "BASE_DIR=%~dp0"

REM Remove trailing backslash (optional cleanup)
cd /d "%BASE_DIR%"

REM List everything recursively and save to file
dir /s /b > full_directory_list.txt

echo Done! File saved as full_directory_list.txt
pause