# CloudSentinel
Monitors CPU, memory and disk of the machine it runs on, raises alerts, and restarts crashed service processes.

## Run
    python -m venv venv
    venv\Scripts\activate          # Windows
    source venv/bin/activate       # Mac/Linux
    pip install -r requirements.txt
    uvicorn app:app
Open http://localhost:8000 (API docs at /docs).

## Architecture
Browser dashboard -> FastAPI -> monitor loop (psutil, every 5 s) -> SQLite
                                   \-> restarts dead worker processes

## Limitations
One machine, demo worker processes, no login. Run it locally only.
