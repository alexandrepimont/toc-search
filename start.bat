@echo off
echo ============================================================
echo  toc-search — geological PDF knowledge base
echo ============================================================
echo.

REM Check Docker is running
docker info >nul 2>&1
if errorlevel 1 (
    echo ERROR: Docker Desktop is not running.
    echo Please start Docker Desktop and try again.
    pause
    exit /b 1
)

echo Starting Neo4j...
docker compose up -d neo4j

if errorlevel 1 (
    echo.
    echo ERROR: Failed to start Neo4j. Check the output above.
    pause
    exit /b 1
)

echo.
echo Waiting for Neo4j to be ready...
set RETRIES=30
:wait_neo4j
curl -sf http://localhost:7474 >nul 2>&1
if not errorlevel 1 goto neo4j_ready
set /a RETRIES-=1
if %RETRIES%==0 (
    echo ERROR: Neo4j did not become ready in time.
    pause
    exit /b 1
)
timeout /t 3 /nobreak >nul
goto wait_neo4j

:neo4j_ready
echo Neo4j is ready.
echo.
echo Starting Streamlit app (http://localhost:8501)...
start "toc-search" cmd /k "uv run streamlit run app.py"
timeout /t 3 /nobreak >nul

echo.
echo ============================================================
echo  App available at: http://localhost:8501
echo  Neo4j browser at: http://localhost:7474
echo ============================================================
echo.
start http://localhost:8501