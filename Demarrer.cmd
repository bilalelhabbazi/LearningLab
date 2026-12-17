@echo off
setlocal
cd /d "%~dp0"
docker compose up -d --build --wait
if errorlevel 1 (
 docker compose logs --tail 25 api
 pause
 exit /b 1
)
for /f "tokens=2 delims==" %%p in ('findstr /b WEB_PORT= .env') do start "" http://localhost:%%p/
