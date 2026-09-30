@echo off
REM Sviluppo NATIVO (senza Docker): apre due finestre, una per il backend e una per il frontend.
cd /d "%~dp0"
start "backend" cmd /k "cd backend && venv\Scripts\activate && uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
start "frontend" cmd /k "cd frontend && npm run dev"
echo Backend:  http://127.0.0.1:8000/docs
echo Frontend: http://localhost:5173
