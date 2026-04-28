@echo off
echo ============================================================
echo  toc-search — Ollama setup
echo  Starts Ollama service and pulls required models
echo ============================================================
echo.

REM ── Check Ollama is installed ──────────────────────────────────────────────
where ollama >nul 2>&1
if errorlevel 1 (
    echo ERROR: Ollama is not installed or not on PATH.
    echo Download it from https://ollama.com/download and re-run this script.
    pause
    exit /b 1
)

REM ── Start Ollama service if not already running ────────────────────────────
curl -sf http://localhost:11434 >nul 2>&1
if errorlevel 1 (
    echo Starting Ollama service...
    start /b "" ollama serve
    echo Waiting for Ollama to be ready...
    set RETRIES=20
    :wait_ollama
    timeout /t 2 /nobreak >nul
    curl -sf http://localhost:11434 >nul 2>&1
    if not errorlevel 1 goto ollama_ready
    set /a RETRIES-=1
    if %RETRIES%==0 (
        echo ERROR: Ollama did not start in time.
        pause
        exit /b 1
    )
    goto wait_ollama
) else (
    echo Ollama is already running.
)

:ollama_ready
echo Ollama is ready.
echo.

REM ── Read model names from .env (fall back to defaults) ────────────────────
set EMBEDDING_MODEL=nomic-embed-text
set CHAT_MODEL=llama3:8b

for /f "usebackq tokens=1,* delims==" %%A in (".env") do (
    if "%%A"=="EMBEDDING_MODEL" set EMBEDDING_MODEL=%%B
    if "%%A"=="CHAT_MODEL"      set CHAT_MODEL=%%B
)

REM Strip surrounding quotes if present
set EMBEDDING_MODEL=%EMBEDDING_MODEL:"=%
set CHAT_MODEL=%CHAT_MODEL:"=%

REM ── Pull models ───────────────────────────────────────────────────────────
echo Pulling embedding model: %EMBEDDING_MODEL%
ollama pull %EMBEDDING_MODEL%
if errorlevel 1 (
    echo ERROR: Failed to pull %EMBEDDING_MODEL%.
    pause
    exit /b 1
)

echo.
echo Pulling chat model: %CHAT_MODEL%
ollama pull %CHAT_MODEL%
if errorlevel 1 (
    echo ERROR: Failed to pull %CHAT_MODEL%.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo  Done. Models ready:
echo    Embeddings : %EMBEDDING_MODEL%
echo    Chat       : %CHAT_MODEL%
echo ============================================================
echo.
echo You can now run start.bat
pause