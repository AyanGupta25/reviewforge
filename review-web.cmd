@echo off
cd /d "%~dp0web"
node --env-file-if-exists=.env.local dev.mjs
