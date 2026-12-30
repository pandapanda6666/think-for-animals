@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Animal Translator
py -3.12 app\server.py --open
if errorlevel 1 pause
