@echo off
setlocal
cd /d "%~dp0"

if "%~1"=="--dry-run" (
    ".venv\Scripts\python.exe" -m scripts.run_review_demo --provider groq --dry-run
    exit /b
)
if not "%~1"=="" (
    echo Usage: cmd /c review-free [--dry-run]
    exit /b 2
)
".venv\Scripts\python.exe" -m scripts.run_review_demo --provider groq
exit /b %errorlevel%
