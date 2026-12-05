@echo off
cd /d "%~dp0"
title Athena - Smart Library (Live Public HTTPS Link)
python launch_server.py --public
pause
