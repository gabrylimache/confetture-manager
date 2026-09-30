@echo off
REM Avvia Confetture Manager in Docker e apre il browser.
cd /d "%~dp0"
docker info >nul 2>&1
if errorlevel 1 (
  echo Docker Desktop non e' in esecuzione. Avvialo, attendi che sia pronto e riprova.
  pause
  exit /b 1
)
if not exist .env (
  echo Manca il file .env. Copia .env.example in .env e imposta SECRET_KEY.
  pause
  exit /b 1
)
if not exist backups mkdir backups
docker compose up -d --build
if errorlevel 1 (
  echo Errore durante l'avvio. Controlla i messaggi sopra.
  pause
  exit /b 1
)
echo Attendo l'avvio...
timeout /t 5 /nobreak >nul
start "" http://localhost:8000
