@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Animal Translator LAN
py -3.12 app\server.py --open --lan
if errorlevel 1 pause
