@echo off
cd /d "%~dp0.."
python scripts\publish_docs.py
exit /b %ERRORLEVEL%
