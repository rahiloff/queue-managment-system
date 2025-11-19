# main.py
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import sqlite3
from typing import Optional
from datetime import datetime
from fastapi.responses import FileResponse
from fastapi.responses import FileResponse
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from typing import Optional
import json
import asyncio
# service durations in minutes (tweak per your shop)
SERVICE_DURATIONS = {
    "haircut": 20,
    "shave": 10,
    "haircut_shave": 30,
    "kids": 15,
    "general": 12
}


DB = "queue.db"
# NEW FUNCTION 
def get_avg_service_minutes(service: str):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("""
        SELECT AVG( (julianday(completed_at) - julianday(started_at)) * 24 * 60 )
        FROM tokens
        WHERE service = ?
        AND started_at IS NOT NULL
        AND completed_at IS NOT NULL
    """, (service,))
    row = cur.fetchone()
    conn.close()
    return row[0] if row and row[0] is not None else None

def complete_token(token_number):
    finished = datetime.utcnow().isoformat()
    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    # set completed_at and status
    cur.execute("UPDATE tokens SET status=?, completed_at=? WHERE token_number=?", ("done", finished, token_number))
    conn.commit()

    # compute duration (in minutes) if started_at exists
    cur.execute("SELECT started_at, completed_at, service FROM tokens WHERE token_number=?", (token_number,))
    row = cur.fetchone()
    conn.close()
    if row and row[0]:
       started = datetime.fromisoformat(row[0])
       completed = datetime.fromisoformat(row[1])
       duration_min = max(1, int((completed - started).total_seconds() / 60))  # at least 1 min
       service = row[2] or 'general'
       # store this measured duration somewhere (or recompute averages on demand)
       # Option A: store in another table service_stats
       # Option B: just compute averages by querying completed tokens per service
       return duration_min, service
    return None, None

def insert_token(token_number: int, service: str = "general"):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("INSERT INTO tokens (token_number, status, time_created, service) VALUES (?, ?, ?, ?)",
                (token_number, "waiting", datetime.utcnow().isoformat(), service))
    new_id = cur.lastrowid
    conn.commit()
    conn.close()
    return new_id


def init_db():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS tokens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        token_number INTEGER,
        status TEXT,
        time_created TEXT
    )
    """)
    conn.commit()
    conn.close()

def get_next_token_number():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("SELECT MAX(token_number) FROM tokens")
    row = cur.fetchone()
    conn.close()
    return (row[0] or 0) + 1

def insert_token(token_number):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO tokens (token_number, status, time_created) VALUES (?, 'waiting', ?)",
        (token_number, datetime.utcnow().isoformat())
    )
    conn.commit()
    last_id = cur.lastrowid
    conn.close()
    return last_id

def fetch_tokens(status: Optional[str]=None, limit: int=100):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    if status:
        cur.execute("SELECT id, token_number, status, time_created FROM tokens WHERE status=? ORDER BY id ASC LIMIT ?", (status, limit))
    else:
        cur.execute("SELECT id, token_number, status, time_created FROM tokens ORDER BY id ASC LIMIT ?", (limit,))
    rows = cur.fetchall()
    conn.close()
    return [{"id": r[0], "token_number": r[1], "status": r[2], "time_created": r[3]} for r in rows]

def update_status(token_number: int, new_status: str):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("UPDATE tokens SET status=? WHERE token_number=?", (new_status, token_number))
    conn.commit()
    changed = cur.rowcount
    conn.close()
    return changed

def get_now_serving():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("SELECT MAX(token_number) FROM tokens WHERE status='called'")
    row = cur.fetchone()
    conn.close()
    return row[0] if row and row[0] is not None else None

def get_next_waiting():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("SELECT token_number FROM tokens WHERE status='waiting' ORDER BY id ASC LIMIT 1")
    row = cur.fetchone()
    conn.close()
    return row[0] if row else None

def get_queue_length():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM tokens WHERE status='waiting'")
    row = cur.fetchone()
    conn.close()
    return row[0] or 0

# ---------- Admin helper operations ----------
def call_next_token():
    """
    Atomically pick the next waiting token and mark it 'called'.
    Returns the token_number called or None.
    """
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    try:
        # begin transaction
        cur.execute("BEGIN")
        cur.execute("SELECT id, token_number FROM tokens WHERE status='waiting' ORDER BY id ASC LIMIT 1")
        row = cur.fetchone()
        if not row:
            conn.rollback()
            return None
        token_id, token_number = row
        cur.execute("UPDATE tokens SET status='called' WHERE id=?", (token_id,))
        conn.commit()
        return token_number
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def mark_token_status(token_number: int, new_status: str):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("UPDATE tokens SET status=? WHERE token_number=?", (new_status, token_number))
    conn.commit()
    changed = cur.rowcount
    conn.close()
    return changed

def reset_queue():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute("DELETE FROM tokens")
    conn.commit()
    conn.close()

# ---------- FastAPI app ----------
app = FastAPI(on_startup=[init_db])
# Simple WebSocket manager (keeps connections in memory)

class NewTokenRequest(BaseModel):
    service: Optional[str] = "general"

class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []
        self.lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        async with self.lock:
            self.active_connections.append(websocket)

    async def disconnect(self, websocket: WebSocket):
        async with self.lock:
            if websocket in self.active_connections:
                self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        data = json.dumps(message)
        # iterate over a copy to avoid mutation issues
        async with self.lock:
            conns = list(self.active_connections)
        for ws in conns:
            try:
                await ws.send_text(data)
            except Exception:
                # connection dead? remove it
                await self.disconnect(ws)

manager = ConnectionManager()


class NewTokenResponse(BaseModel):
    token_number: int
    id: int

class UpdateStatusRequest(BaseModel):
    token_number: int
    status: str

class AdminTokenRequest(BaseModel):
    token_number: Optional[int] = None
@app.post("/new-token")
def new_token(req: NewTokenRequest):
    next_num = get_next_token_number()
    new_id = insert_token(next_num, req.service or "general")
    # compute position and ETA for this new token
    tokens_waiting = fetch_tokens(status="waiting")  # returns list ordered by time_created
    # find number of people ahead of this new token
    ahead = sum(1 for t in tokens_waiting if t['token_number'] != next_num and t['time_created'] <= datetime.utcnow().isoformat())
    # safer ETA: count waiting tokens that were created before new one
    # but easier: compute estimated time by summing durations of tokens ahead
    total_mins = 0
    for t in tokens_waiting:
        if t['token_number'] == next_num:
            break
        service_name = t.get('service') or 'general'
        total_mins += SERVICE_DURATIONS.get(service_name, SERVICE_DURATIONS['general'])
    # also add own service time if you want ETA until start or until finish; here we return time until start
    return {"token_number": next_num, "id": new_id, "estimated_wait_min": total_mins}

@app.post("/new-token", response_model=NewTokenResponse)
def new_token():
    next_num = get_next_token_number()
    new_id = insert_token(next_num)
    return {"token_number": next_num, "id": new_id}

@app.get("/tokens")
def list_tokens(status: Optional[str] = None, limit: int = 100):
    return fetch_tokens(status, limit)

@app.post("/update-status")
def change_status(req: UpdateStatusRequest):
    ok = update_status(req.token_number, req.status)
    if ok == 0:
        raise HTTPException(status_code=404, detail="Token not found")
    return {"updated": ok}

@app.get("/current-status")
def current_status():
    now_serving = get_now_serving()
    next_token = get_next_waiting()
    queue_len = get_queue_length()
    return {"now_serving": now_serving, "next_token": next_token, "queue_length": queue_len}

# ---------- Admin endpoints ----------
# ---------- Admin endpoints (async so we can broadcast) ----------
@app.post("/admin/call-next")
async def admin_call_next():
    token = call_next_token()
    # broadcast the new state to all connected clients
    status = {"event": "call_next", "called": token}
    await manager.broadcast({"type": "status_update", "payload": status})
    if token is None:
        return {"called": None, "message": "no waiting tokens"}
    return {"called": token}

@app.post("/admin/skip")
async def admin_skip(req: AdminTokenRequest):
    if req.token_number is None:
        raise HTTPException(status_code=400, detail="token_number required")
    changed = mark_token_status(req.token_number, "skipped")
    if changed == 0:
        raise HTTPException(status_code=404, detail="token not found")
    # broadcast
    await manager.broadcast({"type": "status_update", "payload": {"event": "skip", "token": req.token_number}})
    return {"skipped": req.token_number}

@app.post("/admin/complete")
async def admin_complete(req: AdminTokenRequest):
    if req.token_number is None:
        raise HTTPException(status_code=400, detail="token_number required")
    changed = mark_token_status(req.token_number, "done")
    if changed == 0:
        raise HTTPException(status_code=404, detail="token not found")
    # broadcast
    await manager.broadcast({"type": "status_update", "payload": {"event": "complete", "token": req.token_number}})
    return {"completed": req.token_number}

@app.post("/admin/reset")
async def admin_reset(confirm: Optional[bool] = False):
    if not confirm:
        raise HTTPException(status_code=400, detail="confirm=true required to reset queue")
    reset_queue()
    await manager.broadcast({"type": "status_update", "payload": {"event": "reset"}})
    return {"reset": True}

@app.get("/admin-ui")
def admin_ui():
    return FileResponse("admin_ui.html")   # <-- ADD THIS HERE

@app.get("/")
def home():
    return {"message": "Queue API (with admin) running"}

@app.get("/customer-ui")
def customer_ui():
    return FileResponse("customer_ui.html")

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            # keep connection alive; clients don't need to send, but we listen
            await websocket.receive_text()
    except WebSocketDisconnect:
        await manager.disconnect(websocket)



@app.get("/")
def home():
    return {"message": "Queue API (with admin) running"}

