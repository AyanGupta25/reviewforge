@echo off
setlocal
cd /d "%~dp0"

if "%~1"=="--dry-run" (
    ".venv\Scripts\python.exe" -m scripts.run_review_demo --dry-run
    exit /b
)

if not "%~1"=="" (
    echo Usage: cmd /c review-demo [--dry-run]
    exit /b 2
)

if not defined OPENAI_API_KEY (
    echo OPENAI_API_KEY is not set. Run this from the same terminal where you entered the key.
    exit /b 2
)

".venv\Scripts\python.exe" -m scripts.run_review_demo
if errorlevel 1 (
    echo Review did not complete successfully. Share the error or the Errors section of the report, without your key.
    exit /b 1
)
echo Report created: %CD%\.venv\first-live-review.md
