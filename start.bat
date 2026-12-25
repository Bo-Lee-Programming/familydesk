@echo off
rem FamilyDesk launcher. Needs Python 3.10+ with Pillow, and Ollama with the model:
rem   ollama pull qwen3-vl:2b-instruct-q4_K_M
cd /d "%~dp0"
if "%NOTICELENS_MODEL%"=="" set NOTICELENS_MODEL=qwen3-vl:2b-instruct-q4_K_M
start "" http://127.0.0.1:8770
python server.py %*
