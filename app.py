import asyncio, csv, io, sqlite3, subprocess, sys
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
import psutil
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

BASE = Path(__file__).parent
DB = BASE / "cloudsentinel.db"
LIMITS = {"cpu": 80, "memory": 85, "disk": 90}   # alert thresholds (%)
SERVICES = ["web-api", "worker", "scheduler"]
procs, high = {}, set()

def query(sql, args=()):
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    with con:
        rows = [dict(r) for r in con.execute(sql, args)]
    con.close()
    return rows

def event(kind, message):
    query("INSERT INTO events(time,kind,message) VALUES(?,?,?)",
          (datetime.now().isoformat(timespec="seconds"), kind, message))

def start(name):
    procs[name] = subprocess.Popen([sys.executable, str(BASE / "worker.py"), name])

def check():
    m = {"cpu": psutil.cpu_percent(), "memory": psutil.virtual_memory().percent,
         "disk": psutil.disk_usage(str(Path.home().anchor)).percent}
    query("INSERT INTO metrics VALUES(?,?,?,?)",
          (datetime.now().isoformat(timespec="seconds"), m["cpu"], m["memory"], m["disk"]))
    for key, value in m.items():
        if value > LIMITS[key]:
            if key not in high:          # alert once, not every 5 seconds
                event("alert", f"High {key}: {value}%")
                high.add(key)
        else:
            high.discard(key)
    for name, p in list(procs.items()):
        if p.poll() is not None:         # the process has died
            event("alert", f"Service {name} is down")
            start(name)
            event("healing", f"Restarted {name} (new PID {procs[name].pid})")

async def monitor():
    while True:
        try:
            check()
        except Exception as e:
            print("monitor error:", e)
        await asyncio.sleep(5)

@asynccontextmanager
async def lifespan(app):
    query("CREATE TABLE IF NOT EXISTS metrics(time TEXT,cpu REAL,memory REAL,disk REAL)")
    query("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,time TEXT,kind TEXT,message TEXT)")
    for name in SERVICES:
        start(name)
    task = asyncio.create_task(monitor())
    yield
    task.cancel()
    for p in procs.values():
        p.kill()

app = FastAPI(title="CloudSentinel", lifespan=lifespan)

# Mount static files directory
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

@app.get("/")
def home():
    return FileResponse(BASE / "static" / "index.html")

@app.get("/api/status")
def status():
    return {
        "metrics": query("SELECT * FROM metrics ORDER BY rowid DESC LIMIT 30")[::-1],
        "services": [{"name": n, "pid": p.pid, "running": p.poll() is None} for n, p in procs.items()],
        "events": query("SELECT * FROM events ORDER BY id DESC LIMIT 15"),
    }

@app.post("/api/services/{name}/kill")
def kill(name: str):
    if name not in procs:
        raise HTTPException(404, "Unknown service")
    procs[name].kill()
    return {"killed": name}

@app.get("/api/report.csv")
def report():
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["time", "cpu", "memory", "disk"])
    w.writerows(r.values() for r in query("SELECT * FROM metrics"))
    return Response(out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=report.csv"})
