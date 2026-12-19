@echo off
setlocal
cd /d "%~dp0"

where uv >nul 2>&1
if errorlevel 1 (
    echo uv is required. Install it from https://docs.astral.sh/uv/getting-started/installation/
    exit /b 1
)

uv run --no-project --python 3.14 --with-requirements requirements.txt -- python -m streamlit run app.py --server.address 127.0.0.1 %*
exit /b %errorlevel%
