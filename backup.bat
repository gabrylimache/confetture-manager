@echo off
REM Crea un backup coerente del database nella cartella "backups".
cd /d "%~dp0"
docker compose exec app python -m app.cli backup
if errorlevel 1 (
  echo Backup non riuscito. L'app e' avviata? (start.bat)
) else (
  echo Backup creato nella cartella "backups".
)
pause
