@echo off
REM Ferma Confetture Manager (i dati NON vengono cancellati).
cd /d "%~dp0"
docker compose down
pause
