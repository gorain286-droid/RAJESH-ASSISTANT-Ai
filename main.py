
import os
import sys
import sqlite3
import secrets
import logging
import traceback

from pathlib import Path
from datetime import datetime, timezone
from contextlib import asynccontextmanager, contextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field
from google import genai


# ============================================================
# RAJESH ASSISTANT INFINITY 100.0
# SINGLE FILE: FRONTEND + BACKEND + SANIA + DIAGNOSTICS
# ============================================================

APP_NAME = "RAJESH ASSISTANT INFINITY 100.0"
APP_VERSION = "100.0"

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = Path(
    os.getenv(
        "DT_DB_PATH",
        str(BASE_DIR / "rajesh_assistant.db")
    )
)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-2.5-flash"
).strip()

ADMIN_PANEL_TOKEN = os.getenv("ADMIN_PANEL_TOKEN", "").strip()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)

logger = logging.getLogger("rajesh_assistant")

client = None

if GEMINI_API_KEY:
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        logger.info("Gemini client initialized.")
    except Exception:
        logger.exception("Gemini client initialization failed.")


# ============================================================
# DATABASE
# ============================================================

@contextmanager
def get_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    db = sqlite3.connect(
        str(DB_PATH),
        timeout=30
    )

    try:
        db.execute("PRAGMA foreign_keys = ON")
        yield db
        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def now_utc():
    return datetime.now(timezone.utc).isoformat()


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


def safe_error_text(value):
    text = str(value)

    if GEMINI_API_KEY:
        text = text.replace(GEMINI_API_KEY, "[REDACTED]")

    return text[:5000]


def log_error(error_type, details):
    message = safe_error_text(details)

    logger.error("%s: %s", error_type, message)

    try:
        with get_db() as db:
            db.execute(
                """
                INSERT INTO error_logs
                (error_type, error_message, created_at)
                VALUES (?, ?, ?)
                """,
                (str(error_type)[:150], message, now_utc())
            )
    except Exception:
        logger.exception("Could not save error log to database.")


# ============================================================
# APPLICATION LIFESPAN
# ============================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_db()
        logger.info("%s database initialized.", APP_NAME)
    except Exception:
        logger.exception("Database initialization failed.")
        raise

    yield

    logger.info("%s shutting down.", APP_NAME)


# ============================================================
# FASTAPI APPLICATION
# ============================================================

app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="Unified SANIA AI Assistant and Diagnostic Dashboard",
    lifespan=lifespan
)


# ============================================================
# CORS
# ============================================================

cors_origins = [
    item.strip()
    for item in os.getenv("CORS_ORIGINS", "*").split(",")
    if item.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ============================================================
# REQUEST MODELS
# ============================================================

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)


class NoteRequest(BaseModel):
    content: str = Field(min_length=1, max_length=10000)


# ============================================================
# ADMIN AUTHENTICATION
# ============================================================

def verify_admin(token: Optional[str]):
    if not ADMIN_PANEL_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="Admin panel is not configured. Set ADMIN_PANEL_TOKEN."
        )

    if not token or not secrets.compare_digest(
        token,
        ADMIN_PANEL_TOKEN
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid admin token."
        )


# ============================================================
# FRONTEND HTML
# ============================================================

HTML_PAGE = r"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RAJESH ASSISTANT INFINITY</title>

<style>
* {
    box-sizing: border-box;
}

body {
    margin: 0;
    padding: 16px;
    background: #08111f;
    color: #eaf2ff;
    font-family: Arial, sans-serif;
}

.container {
    max-width: 900px;
    margin: auto;
}

header, .panel {
    background: #111f35;
    border: 1px solid #263b59;
    border-radius: 14px;
    padding: 16px;
    margin-bottom: 14px;
}

h1 {
    font-size: 22px;
    margin: 0 0 8px;
}

h2, h3 {
    margin-top: 5px;
}

.subtitle, .small {
    color: #9bb1cc;
    font-size: 13px;
}

.tabs {
    display: flex;
    gap: 8px;
    margin: 12px 0;
}

button {
    background: #1677e8;
    color: white;
    border: 0;
    border-radius: 9px;
    padding: 11px 15px;
    cursor: pointer;
    font-weight: bold;
    margin: 4px 2px;
}

button:disabled {
    opacity: .5;
    cursor: not-allowed;
}

.secondary {
    background: #263b59;
}

input, textarea {
    width: 100%;
    padding: 12px;
    margin: 7px 0;
    border-radius: 9px;
    border: 1px solid #344b6b;
    background: #0c192a;
    color: white;
    font-size: 15px;
}

textarea {
    min-height: 85px;
    resize: vertical;
}

#chatlog {
    height: 330px;
    overflow-y: auto;
    background: #091525;
    border-radius: 10px;
    padding: 10px;
}

.msg {
    padding: 11px;
    margin: 8px 0;
    border-radius: 9px;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}

.user {
    background: #173b65;
}

.ai {
    background: #1b3045;
}

.status {
    padding: 10px;
    background: #091525;
    border-radius: 8px;
    margin: 7px 0;
    overflow-wrap: anywhere;
}

.hidden {
    display: none;
}

pre {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    font-size: 12px;
    color: #c8ddff;
}

.online {
    color: #55e69a;
}

.error {
    color: #ff8b8b;
}
</style>
</head>

<body>
<div class="container">

<header>
    <h1>RAJESH ASSISTANT INFINITY 100.0</h1>
    <div class="subtitle">
        SANIA AI | Backend | Frontend | System Diagnostics
    </div>
    <div class="small">Unified Assistant Dashboard</div>
</header>

<div class="tabs">
    <button onclick="showTab('chat')">SANIA CHAT</button>
    <button class="secondary" onclick="showTab('admin')">
        DIAGNOSTICS
    </button>
</div>

<!-- CHAT SECTION -->

<section id="chat">

<div class="panel">
    <h3>SANIA AI CHAT</h3>

    <div id="chatlog">
        <div class="msg ai">
            नमस्ते! मैं SANIA हूँ। अपना सवाल लिखिए।
        </div>
    </div>

    <textarea
        id="message"
        placeholder="अपना सवाल लिखें..."
    ></textarea>

    <button id="sendBtn" onclick="sendMessage()">
        Send Message
    </button>

    <button class="secondary" onclick="loadHistory()">
        Load History
    </button>

    <div id="chatStatus" class="small"></div>
</div>

<div class="panel">
    <h3>NOTES</h3>

    <textarea
        id="noteText"
        placeholder="अपना नोट लिखें..."
    ></textarea>

    <button onclick="saveNote()">Save Note</button>
    <button class="secondary" onclick="loadNotes()">
        Load Notes
    </button>

    <div id="notes"></div>
</div>

</section>


<!-- DIAGNOSTIC SECTION -->

<section id="admin" class="hidden">

<div class="panel">
    <h3>ADMIN AUTHENTICATION</h3>

    <input
        id="adminToken"
        type="password"
        placeholder="ADMIN_PANEL_TOKEN"
        autocomplete="off"
    >

    <button onclick="runDiagnostics()">
        Check System
    </button>

    <button class="secondary" onclick="testGemini()">
        Test Gemini
    </button>

    <div id="adminStatus" class="small"></div>
</div>

<div class="panel">
    <h3>SYSTEM DIAGNOSTICS</h3>
    <div id="diagnostics" class="status">
        Press Check System.
    </div>
</div>

<div class="panel">
    <h3>RECENT ERROR LOGS</h3>

    <button class="secondary" onclick="loadErrors()">
        Refresh Errors
    </button>

    <div id="errors"></div>
</div>

</section>
</div>


<script>
function showTab(tab) {
    document.getElementById("chat").classList.toggle(
        "hidden", tab !== "chat"
    );

    document.getElementById("admin").classList.toggle(
        "hidden", tab !== "admin"
    );
}


function addMessage(text, type) {
    const log = document.getElementById("chatlog");
    const div = document.createElement("div");

    div.className = "msg " + type;
    div.textContent = text;

    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
}


async function sendMessage() {
    const input = document.getElementById("message");
    const button = document.getElementById("sendBtn");
    const status = document.getElementById("chatStatus");

    const message = input.value.trim();

    if (!message) {
        status.textContent = "Please enter a message.";
        return;
    }

    input.value = "";
    addMessage(message, "user");

    button.disabled = true;
    status.textContent = "SANIA is thinking...";

    try {
        const response = await fetch("/api/chat", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                message: message
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || "Chat request failed."
            );
        }

        addMessage(data.reply || "No response received.", "ai");
        status.textContent = "Connected";

    } catch (error) {
        addMessage("Error: " + error.message, "ai");
        status.textContent = "Chat request failed.";

    } finally {
        button.disabled = false;
    }
}


async function loadHistory() {
    try {
        const response = await fetch("/api/history");
        const rows = await response.json();

        if (!response.ok) {
            throw new Error("History request failed.");
        }

        const log = document.getElementById("chatlog");
        log.innerHTML = "";

        rows.reverse().forEach(row => {
            addMessage(row.message, "user");
            addMessage(row.reply, "ai");
        });

    } catch (error) {
        alert(error.message);
    }
}


async function saveNote() {
    const input = document.getElementById("noteText");
    const content = input.value.trim();

    if (!content) {
        alert("Please write a note.");
        return;
    }

    try {
        const response = await fetch("/api/notes", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                content: content
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Save failed.");
        }

        input.value = "";
        await loadNotes();

    } catch (error) {
        alert(error.message);
    }
}


async function loadNotes() {
    try {
        const response = await fetch("/api/notes");
        const rows = await response.json();

        if (!response.ok) {
            throw new Error("Could not load notes.");
        }

        const area = document.getElementById("notes");
        area.innerHTML = "";

        rows.forEach(row => {
            const div = document.createElement("div");
            div.className = "status";

            div.textContent =
                row.content + " — " + row.created_at;

            area.appendChild(div);
        });

    } catch (error) {
        document.getElementById("notes").textContent =
            error.message;
    }
}


function adminHeaders() {
    return {
        "X-Admin-Token":
            document.getElementById("adminToken").value
    };
}


async function runDiagnostics() {
    const output = document.getElementById("diagnostics");
    const status = document.getElementById("adminStatus");

    output.textContent = "Checking system...";

    try {
        const response = await fetch(
            "/api/admin/diagnostics",
            {
                headers: adminHeaders()
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Admin request failed.");
        }

        output.textContent = JSON.stringify(data, null, 2);
        status.textContent = "Diagnostics loaded.";

        await loadErrors();

    } catch (error) {
        status.textContent = error.message;
        output.textContent = "Unable to load diagnostics.";
    }
}


async function testGemini() {
    const status = document.getElementById("adminStatus");

    status.textContent = "Testing Gemini connection...";

    try {
        const response = await fetch(
            "/api/admin/test-gemini",
            {
                method: "POST",
                headers: adminHeaders()
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Gemini test failed.");
        }

        status.textContent = data.message;

    } catch (error) {
        status.textContent = error.message;
    }
}


async function loadErrors() {
    const output = document.getElementById("errors");

    try {
        const response = await fetch(
            "/api/admin/errors",
            {
                headers: adminHeaders()
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Could not load errors.");
        }

        output.textContent = JSON.stringify(data, null, 2);

    } catch (error) {
        output.textContent = error.message;
    }
}


loadNotes();
</script>

</body>
</html>
"""


# ============================================================
# HOME PAGE: GET + HEAD
# ============================================================

@app.api_route(
    "/",
    methods=["GET", "HEAD"],
    response_class=HTMLResponse
)
def home():
    return HTMLResponse(content=HTML_PAGE, status_code=200)


# ============================================================
# FAVICON
# ============================================================

@app.get("/favicon.ico")
def favicon():
    return Response(status_code=204)


# ============================================================
# HEALTH CHECK
# ============================================================

@app.api_route(
    "/api/health",
    methods=["GET", "HEAD"]
)
def health():

    database_status = "connected"

    try:
        with get_db() as db:
            db.execute("SELECT 1")

    except Exception as exc:
        database_status = "error"
        log_error("DATABASE_HEALTH", traceback.format_exc())

    overall_status = (
        "healthy"
        if database_status == "connected"
        else "degraded"
    )

    return {
        "app": APP_NAME,
        "version": APP_VERSION,
        "status": overall_status,
        "database": database_status,
        "gemini_configured": client is not None,
        "gemini_model": GEMINI_MODEL,
        "admin_configured": bool(ADMIN_PANEL_TOKEN),
        "timestamp": now_utc()
    }


# ============================================================
# SANIA AI CHAT
# ============================================================

@app.post("/api/chat")
def chat(data: ChatRequest):

    message = data.message.strip()

    if not message:
        raise HTTPException(
            status_code=400,
            detail="Message is required."
        )

    if client is None:
        log_error(
            "GEMINI_CONFIGURATION",
            "Gemini API client is not configured."
        )

        raise HTTPException(
            status_code=503,
            detail="Gemini API key is not configured. Check Render Environment."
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
            raise RuntimeError(
                "Gemini returned an empty response."
            )

    except Exception:
        error_id = secrets.token_hex(4)

        log_error(
            "GEMINI_CHAT_" + error_id,
            traceback.format_exc()
        )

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

    except Exception:
        log_error(
            "CHAT_DATABASE_SAVE",
            traceback.format_exc()
        )

        raise HTTPException(
            status_code=500,
            detail="AI replied, but chat history could not be saved."
        )

    return {
        "reply": reply,
        "persona": "SANIA"
    }


# ============================================================
# CHAT HISTORY
# ============================================================

@app.get("/api/history")
def history():

    try:
        with get_db() as db:
            rows = db.execute(
                """
                SELECT id, user_message, assistant_reply, created_at
                FROM chat_history
                ORDER BY id DESC
                LIMIT 50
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
        log_error(
            "CHAT_HISTORY",
            traceback.format_exc()
        )

        raise HTTPException(
            status_code=500,
            detail="Could not load chat history."
        )


# ============================================================
# ADD NOTE
# ============================================================

@app.post("/api/notes")
def add_note(data: NoteRequest):

    content = data.content.strip()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Note cannot be empty."
        )

    try:
        with get_db() as db:
            cursor = db.execute(
                """
                INSERT INTO notes (content, created_at)
                VALUES (?, ?)
                """,
                (content, now_utc())
            )

            note_id = cursor.lastrowid

        return {
            "id": note_id,
            "message": "Note saved."
        }

    except Exception:
        log_error(
            "ADD_NOTE",
            traceback.format_exc()
        )

        raise HTTPException(
            status_code=500,
            detail="Could not save note."
        )


# ============================================================
# GET NOTES
# ============================================================

@app.get("/api/notes")
def get_notes():

    try:
        with get_db() as db:
            rows = db.execute(
                """
                SELECT id, content, created_at
                FROM notes
                ORDER BY id DESC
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
        log_error(
            "GET_NOTES",
            traceback.format_exc()
        )

        raise HTTPException(
            status_code=500,
            detail="Could not load notes."
        )


# ============================================================
# ADMIN DIAGNOSTICS
# ============================================================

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
        "version": APP_VERSION,
        "database": database_status,
        "gemini_configured": client is not None,
        "gemini_model": GEMINI_MODEL,
        "admin_configured": bool(ADMIN_PANEL_TOKEN),
        "python_version": sys.version.split()[0],
        "timestamp": now_utc()
    }


# ============================================================
# ADMIN ERROR LOGS
# ============================================================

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
                ORDER BY id DESC
                LIMIT 50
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

        raise HTTPException(
            status_code=500,
            detail="Could not read error logs."
        )


# ============================================================
# ADMIN GEMINI CONNECTION TEST
# ============================================================

@app.post("/api/admin/test-gemini")
def admin_test_gemini(
    x_admin_token: Optional[str] = Header(default=None)
):

    verify_admin(x_admin_token)

    if client is None:
        raise HTTPException(
            status_code=503,
            detail="Gemini client is not configured. Check GEMINI_API_KEY."
        )

    try:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents="Reply with exactly: GEMINI CONNECTION OK"
        )

        if not response.text:
            raise RuntimeError(
                "Gemini returned an empty test response."
            )

        return {
            "status": "success",
            "message": "Gemini connection test successful.",
            "model": GEMINI_MODEL
        }

    except Exception:
        log_error(
            "GEMINI_ADMIN_TEST",
            traceback.format_exc()
        )

        raise HTTPException(
            status_code=502,
            detail="Gemini test failed. Check Render logs and error panel."
        )


# ============================================================
# ROOT APPLICATION END
# ============================================================
