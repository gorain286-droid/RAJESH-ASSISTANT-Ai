
import os
import sqlite3
import secrets
import traceback
import logging
from pathlib import Path
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from google import genai


# =========================================================
# RAJESH ASSISTANT INFINITY 100.0
# SINGLE FILE BACKEND + FRONTEND + DIAGNOSTIC DASHBOARD
# =========================================================

APP_NAME = "RAJESH ASSISTANT INFINITY 100.0"
BASE_DIR = Path(__file__).resolve().parent

DB_PATH = Path(
    os.getenv("DT_DB_PATH", str(BASE_DIR / "rajesh_assistant.db")
)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

ADMIN_PANEL_TOKEN = os.getenv("ADMIN_PANEL_TOKEN", "").strip()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)
logger = logging.getLogger("rajesh_assistant")

client = None

if GEMINI_API_KEY:
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        logger.info("Gemini client initialized.")
    except Exception:
        logger.exception("Gemini client initialization failed.")


# =========================================================
# DATABASE
# =========================================================

def get_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(str(DB_PATH), timeout=20)


def init_db():
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS chat_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_message TEXT NOT NULL,
                assistant_reply TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS error_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                error_type TEXT NOT NULL,
                error_message TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        db.commit()


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def log_error(error_type, error_message):
    """Save diagnostic errors without exposing secrets."""
    message = str(error_message)

    if GEMINI_API_KEY:
        message = message.replace(GEMINI_API_KEY, "[REDACTED]")

    logger.error("%s: %s", error_type, message)

    try:
        with get_db() as db:
            db.execute(
                """
                INSERT INTO error_logs
                (error_type, error_message, created_at)
                VALUES (?, ?, ?)
                """,
                (str(error_type)[:100], message[:3000], now_utc())
            )
            db.commit()
    except Exception:
        logger.exception("Could not save error to database.")


# =========================================================
# LIFESPAN
# =========================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("%s started.", APP_NAME)
    yield
    logger.info("%s stopped.", APP_NAME)


# =========================================================
# FASTAPI
# =========================================================

app = FastAPI(
    title=APP_NAME,
    version="100.0",
    description="Unified SANIA AI Assistant and Diagnostic System",
    lifespan=lifespan
)

origins = [
    item.strip()
    for item in os.getenv("CORS_ORIGINS", "*").split(",")
    if item.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)


# =========================================================
# REQUEST MODELS
# =========================================================

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)


class NoteRequest(BaseModel):
    content: str = Field(min_length=1, max_length=10000)


# =========================================================
# ADMIN AUTHENTICATION
# =========================================================

def verify_admin(x_admin_token: Optional[str]):
    if not ADMIN_PANEL_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="Admin panel is not configured. Set ADMIN_PANEL_TOKEN."
        )

    if not x_admin_token or not secrets.compare_digest(
        x_admin_token, ADMIN_PANEL_TOKEN
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid admin token."
        )


# =========================================================
# FRONTEND + ADMIN DASHBOARD
# =========================================================

HTML_PAGE = r"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RAJESH ASSISTANT INFINITY</title>
<style>
*{box-sizing:border-box}
body{
 margin:0;background:#08111f;color:#eaf2ff;
 font-family:Arial,sans-serif;padding:18px
}
.wrap{max-width:900px;margin:auto}
header{
 padding:20px;background:#111f35;border:1px solid #263b59;
 border-radius:15px;margin-bottom:15px
}
h1{font-size:22px;margin:0 0 7px}
.sub{color:#9bb1cc;font-size:13px}
.tabs{display:flex;gap:8px;margin:12px 0}
button{
 background:#1677e8;color:white;border:0;border-radius:9px;
 padding:11px 15px;cursor:pointer;font-weight:bold
}
button.secondary{background:#263b59}
input,textarea{
 width:100%;padding:12px;border-radius:9px;
 border:1px solid #344b6b;background:#0c192a;color:white;
 margin:7px 0
}
textarea{min-height:90px;resize:vertical}
.panel{
 background:#111f35;border:1px solid #263b59;
 border-radius:13px;padding:15px;margin:12px 0
}
#chatlog{
 height:330px;overflow:auto;background:#091525;
 border-radius:10px;padding:12px
}
.msg{padding:10px;margin:8px 0;border-radius:9px;white-space:pre-wrap}
.user{background:#173b65}
.ai{background:#1b3045}
.small{font-size:12px;color:#9bb1cc}
.status{padding:10px;background:#091525;border-radius:8px;margin:7px 0}
.hidden{display:none}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}
</style>
</head>
<body>
<div class="wrap">
<header>
<h1>RAJESH ASSISTANT INFINITY 100.0</h1>
<div class="sub">SANIA AI • Backend • Frontend • System Diagnostics</div>
</header>

<div class="tabs">
<button onclick="showTab('chat')">SANIA CHAT</button>
<button class="secondary" onclick="showTab('admin')">DIAGNOSTICS</button>
</div>

<section id="chat">
<div class="panel">
<div id="chatlog">
<div class="msg ai">नमस्ते! मैं SANIA हूँ। अपना सवाल लिखिए।</div>
</div>
<textarea id="message" placeholder="Type your message..."></textarea>
<button onclick="sendMessage()" id="sendBtn">Send Message</button>
<button class="secondary" onclick="loadHistory()">Load History</button>
<div id="chatStatus" class="small"></div>
</div>

<div class="panel">
<h3>Saved Notes</h3>
<textarea id="noteText" placeholder="Write a note..."></textarea>
<button onclick="saveNote()">Save Note</button>
<button class="secondary" onclick="loadNotes()">Load Notes</button>
<div id="notes"></div>
</div>
</section>

<section id="admin" class="hidden">
<div class="panel">
<h3>Admin Authentication</h3>
<input id="adminToken" type="password" placeholder="ADMIN_PANEL_TOKEN">
<button onclick="runDiagnostics()">Check System</button>
<button class="secondary" onclick="testGemini()">Test Gemini</button>
<div id="adminStatus" class="small"></div>
</div>

<div class="panel">
<h3>System Diagnostics</h3>
<div id="diagnostics">Press Check System.</div>
</div>

<div class="panel">
<h3>Recent Error Logs</h3>
<button class="secondary" onclick="loadErrors()">Refresh Errors</button>
<div id="errors"></div>
</div>
</section>
</div>

<script>
function showTab(tab){
 document.getElementById('chat').classList.toggle('hidden',tab!=='chat');
 document.getElementById('admin').classList.toggle('hidden',tab!=='admin');
}

function addMessage(text,who){
 const log=document.getElementById('chatlog');
 const div=document.createElement('div');
 div.className='msg '+who;
 div.textContent=text;
 log.appendChild(div);
 log.scrollTop=log.scrollHeight;
}

async function sendMessage(){
 const input=document.getElementById('message');
 const message=input.value.trim();
 if(!message)return;

 input.value='';
 addMessage(message,'user');
 document.getElementById('sendBtn').disabled=true;
 document.getElementById('chatStatus').textContent='SANIA is thinking...';

 try{
  const res=await fetch('/api/chat',{
   method:'POST',
   headers:{'Content-Type':'application/json'},
   body:JSON.stringify({message})
  });
  const data=await res.json();
  if(!res.ok)throw new Error(data.detail||'Chat request failed');
  addMessage(data.reply||'No response','ai');
  document.getElementById('chatStatus').textContent='Connected';
 }catch(e){
  addMessage('Error: '+e.message,'ai');
  document.getElementById('chatStatus').textContent='Request failed';
 }finally{
  document.getElementById('sendBtn').disabled=false;
 }
}

async function loadHistory(){
 try{
  const res=await fetch('/api/history');
  const rows=await res.json();
  const log=document.getElementById('chatlog');
  log.innerHTML='';
  rows.reverse().forEach(row=>{
   addMessage(row.message,'user');
   addMessage(row.reply,'ai');
  });
 }catch(e){alert(e.message)}
}

async function saveNote(){
 const content=document.getElementById('noteText').value.trim();
 if(!content)return;
 try{
  const res=await fetch('/api/notes',{
   method:'POST',
   headers:{'Content-Type':'application/json'},
   body:JSON.stringify({content})
  });
  const data=await res.json();
  if(!res.ok)throw new Error(data.detail||'Save failed');
  document.getElementById('noteText').value='';
  loadNotes();
 }catch(e){alert(e.message)}
}

async function loadNotes(){
 try{
  const res=await fetch('/api/notes');
  const rows=await res.json();
  const area=document.getElementById('notes');
  area.innerHTML='';
  rows.forEach(row=>{
   const div=document.createElement('div');
   div.className='status';
   div.textContent=row.content+' — '+row.created_at;
   area.appendChild(div);
  });
 }catch(e){alert(e.message)}
}

function adminHeaders(){
 return {
  'X-Admin-Token':document.getElementById('adminToken').value
 };
}

async function runDiagnostics(){
 const out=document.getElementById('diagnostics');
 const status=document.getElementById('adminStatus');
 out.textContent='Checking...';
 try{
  const res=await fetch('/api/admin/diagnostics',{headers:adminHeaders()});
  const data=await res.json();
  if(!res.ok)throw new Error(data.detail||'Admin request failed');
  out.textContent=JSON.stringify(data,null,2);
  status.textContent='Diagnostics loaded.';
  loadErrors();
 }catch(e){status.textContent=e.message;out.textContent='Unable to load diagnostics.'}
}

async function testGemini(){
 const status=document.getElementById('adminStatus');
 status.textContent='Testing Gemini...';
 try{
  const res=await fetch('/api/admin/test-gemini',{
   method:'POST',headers:adminHeaders()
  });
  const data=await res.json();
  if(!res.ok)throw new Error(data.detail||'Gemini test failed');
  status.textContent=data.message||'Gemini test complete.';
 }catch(e){status.textContent=e.message}
}

async function loadErrors(){
 const out=document.getElementById('errors');
 try{
  const res=await fetch('/api/admin/errors',{headers:adminHeaders()});
  const data=await res.json();
  if(!res.ok)throw new Error(data.detail||'Could not load errors');
  out.textContent=JSON.stringify(data,null,2);
 }catch(e){out.textContent=e.message}
}

loadNotes();
</script>
</body>
</html>
"""


# =========================================================
# HOME - GET + HEAD
# =========================================================

@app.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)
def home():
    return HTMLResponse(
        content="" if False else HTML_PAGE,
        status_code=200
    )


# =========================================================
# HEALTH CHECK
# =========================================================

@app.api_route("/api/health", methods=["GET", "HEAD"])
def health():
    database_ok = False

    try:
        with get_db() as db:
            db.execute("SELECT 1")
        database_ok = True
    except Exception as exc:
        log_error("DATABASE_HEALTH", exc)

    return {
        "app": APP_NAME,
        "status": "healthy" if database_ok else "degraded",
        "database": "connected" if database_ok else "error",
        "gemini_configured": client is not None,
        "gemini_model": GEMINI_MODEL,
        "admin_configured": bool(ADMIN_PANEL_TOKEN),
        "timestamp": now_utc()
    }


# =========================================================
# SANIA AI CHAT
# =========================================================

@app.post("/api/chat")
def chat(data: ChatRequest):
    message = data.message.strip()

    if not message:
        raise HTTPException(400, "Message is required.")

    if client is None:
        log_error("GEMINI_CONFIGURATION", "Gemini API client is not configured.")
        raise HTTPException(
            503,
            "Gemini API key is not configured. Check Render environment variables."
        )

    try:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=(
                "You are SANIA, the Hindi and English AI assistant "
                "inside Rajesh Assistant. Be helpful, clear and safe.\n\n"
                + message
            )
        )

        reply = response.text

        if not reply:
            raise RuntimeError("Gemini returned an empty response.")

    except Exception as exc:
        error_id = secrets.token_hex(4)
        log_error("GEMINI_CHAT_" + error_id, traceback.format_exc())

        raise HTTPException(
            status_code=502,
            detail=(
                "Gemini request failed. Check Render logs. "
                "Error ID: " + error_id
            )
        )

    try:
        with get_db() as db:
            db.execute(
                """
                INSERT INTO chat_history
                (user_message, assistant_reply, created_at)
                VALUES (?, ?, ?)
                """,
                (message, reply, now_utc())
            )
            db.commit()
    except Exception as exc:
        log_error("CHAT_DATABASE_SAVE", traceback.format_exc())
        raise HTTPException(
            status_code=500,
            detail="AI replied, but chat history could not be saved."
        )

    return {"reply": reply, "persona": "SANIA"}


# =========================================================
# CHAT HISTORY
# =========================================================

@app.get("/api/history")
def history():
    try:
        with get_db() as db:
            rows = db.execute(
                """
                SELECT id, user_message, assistant_reply, created_at
                FROM chat_history
                ORDER BY id DESC LIMIT 50
                """
            ).fetchall()

        return [
            {
                "id": row[0],
                "message": row[1],
                "reply": row[2],
                "created_at": row[3]
            }
            for row in rows
        ]
    except Exception:
        log_error("CHAT_HISTORY", traceback.format_exc())
        raise HTTPException(500, "Could not load chat history.")


# =========================================================
# ADD NOTE
# =========================================================

@app.post("/api/notes")
def add_note(data: NoteRequest):
    content = data.content.strip()

    if not content:
        raise HTTPException(400, "Note cannot be empty.")

    try:
        with get_db() as db:
            cursor = db.execute(
                """
                INSERT INTO notes (content, created_at)
                VALUES (?, ?)
                """,
                (content, now_utc())
            )
            db.commit()

        return {"id": cursor.lastrowid, "message": "Note saved."}
    except Exception:
        log_error("ADD_NOTE", traceback.format_exc())
        raise HTTPException(500, "Could not save note.")


# =========================================================
# GET NOTES
# =========================================================

@app.get("/api/notes")
def get_notes():
    try:
        with get_db() as db:
            rows = db.execute(
                """
                SELECT id, content, created_at
                FROM notes ORDER BY id DESC
                """
            ).fetchall()

        return [
            {
                "id": row[0],
                "content": row[1],
                "created_at": row[2]
            }
            for row in rows
        ]
    except Exception:
        log_error("GET_NOTES", traceback.format_exc())
        raise HTTPException(500, "Could not load notes.")


# =========================================================
# ADMIN DIAGNOSTICS
# =========================================================

@app.get("/api/admin/diagnostics")
def admin_diagnostics(
    x_admin_token: Optional[str] = Header(default=None)
):
    verify_admin(x_admin_token)

    database_status = "connected"
    try:
        with get_db() as db:
            db.execute("SELECT 1")
    except Exception:
        database_status = "error"

    return {
        "app": APP_NAME,
        "database": database_status,
        "gemini_configured": client is not None,
        "gemini_model": GEMINI_MODEL,
        "admin_token_configured": bool(ADMIN_PANEL_TOKEN),
        "python_version": os.sys.version.split()[0],
        "timestamp": now_utc()
    }


# =========================================================
# ADMIN ERROR LOGS
# =========================================================

@app.get("/api/admin/errors")
def admin_errors(
    x_admin_token: Optional[str] = Header(default=None)
):
    verify_admin(x_admin_token)

    try:
        with get_db() as db:
            rows = db.execute(
                """
                SELECT id, error_type, error_message, created_at
                FROM error_logs
                ORDER BY id DESC LIMIT 50
                """
            ).fetchall()

        return [
            {
                "id": row[0],
                "type": row[1],
                "message": row[2],
                "created_at": row[3]
            }
            for row in rows
        ]
    except Exception:
        logger.exception("Could not read error logs.")
        raise HTTPException(500, "Could not read error logs.")


# =========================================================
# ADMIN GEMINI TEST
# =========================================================

@app.post("/api/admin/test-gemini")
def admin_test_gemini(
    x_admin_token: Optional[str] = Header(default=None)
):
    verify_admin(x_admin_token)

    if client is None:
        raise HTTPException(
            503,
            "Gemini client is not configured. Check GEMINI_API_KEY."
        )

    try:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents="Reply with exactly: GEMINI CONNECTION OK"
        )

        if not response.text:
            raise RuntimeError("Gemini returned an empty test response.")

        return {
            "status": "success",
            "message": "Gemini connection test successful.",
            "model": GEMINI_MODEL
        }

    except Exception:
        log_error("GEMINI_ADMIN_TEST", traceback.format_exc())
        raise HTTPException(
            502,
            "Gemini test failed. Check Render logs and error panel."
        )


# =========================================================
# END
# =========================================================

