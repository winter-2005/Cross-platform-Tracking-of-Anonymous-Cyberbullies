 @echo off
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8000 ^| findstr LISTENING') do (
    echo Found existing process on port 8000: %%a, terminating...
    taskkill /PID %%a /F >nul 2>&1
)

echo Starting Cyberbullying Tracking System...
echo [1/2] Launching Backend API Server (Port 8000)...
start "Backend API" python backend_api.py

echo [2/2] Launching Patrol Bot (Data Ingestion & Analysis)...
start "Patrol Bot" python run_patrol.py

echo.
echo All systems go! 
echo The dashboard should open in your browser shortly.
echo If not, please visit: http://127.0.0.1:8000/home.html
echo.
echo NOTE: Do not close the popped-up command windows, they are running the services.
echo.
pause
