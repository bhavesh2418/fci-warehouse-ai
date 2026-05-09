@echo off
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "f:\FCI WAREHOUSE AI"
echo.
echo ============================================
echo  FCI Shed Incharge AI Chatbot
echo  URL: http://localhost:9000
echo ============================================
echo.
echo Keep this window open while using the chatbot.
echo Press Ctrl+C to stop.
echo.
venv\Scripts\python.exe -m streamlit run app\chatbot.py
pause
