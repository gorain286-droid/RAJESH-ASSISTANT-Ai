"""
====================================================================
       RAJESH ASSISTANT INFINITY + SANIA
       10X SINGLE FILE MASTER BUILD
====================================================================

ONE FILE ONLY:
    rajesh_assistant.py

STACK:
    FastAPI + SQLite + Gemini REST API
    Embedded HTML + CSS + JavaScript

FEATURES:
    1. Owner Setup / Login / Logout
    2. Gemini AI Chat
    3. Hindi + English
    4. Sania AI Persona
    5. Voice Input (Microphone)
    6. Voice Output (Text-to-Speech)
    7. Chat History
    8. New / Delete Chats
    9. Notes Manager
   10. Task Manager
   11. Saved Memories
   12. Bhagavad Gita Learning Helper
   13. Ali Baba 40 Mission Progress
   14. Dashboard
   15. AI Connection Test
   16. Diagnostics
   17. SQLite Persistence
   18. Password Hashing
   19. Session Security
   20. Mobile Responsive UI

INSTALL:
    pip install fastapi uvicorn

ENVIRONMENT:
    GEMINI_API_KEY=your_api_key
    GEMINI_MODEL=gemini-2.5-flash
    RAJESH_SECRET=your_long_random_secret
    RAJESH_DB=rajesh_assistant.db

RUN:
    python rajesh_assistant.py

BROWSER:
    http://127.0.0.1:8000

RENDER START:
    uvicorn rajesh_assistant:app --host 0.0.0.0 --port $PORT
====================================================================
"""

import os
import re
import json
import time
import hmac
import base64
import hashlib
import secrets
import sqlite3
import logging
import urllib.request
import urllib.error

from datetime import datetime, timezone
from contextlib import contextmanager
from typing import Optional

from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field


# ================================================================
# 1. CONFIGURATION
# ================================================================

APP_NAME = "RAJESH ASSISTANT INFINITY"
APP_VERSION = "10X"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

DB_PATH = os.getenv("RAJESH_DB", "rajesh_assistant.db")
SECRET = os.getenv("RAJESH_SECRET", "")

COOKIE_NAME = "rajesh_session"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "0") == "1"

SESSION_DURATION = 7 * 24 * 60 * 60
MAX_MESSAGE_LENGTH = 12000

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("rajesh-infinity")


# ================================================================
# 2. DATABASE
# ================================================================

@contextmanager
def database():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row

    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def initialize_database():
    with database() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            salt TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token_hash TEXT UNIQUE NOT NULL,
            expires_at REAL NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(chat_id) REFERENCES chats(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            completed INTEGER DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS missions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            mission_number INTEGER NOT NULL,
            completed INTEGER DEFAULT 0,
            updated_at TEXT NOT NULL,
            UNIQUE(user_id, mission_number),
            FOREIGN KEY(user_id) REFERENCES users(id)
                ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS error_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_chats_user
        ON chats(user_id);

        CREATE INDEX IF NOT EXISTS idx_messages_chat
        ON messages(chat_id);

        CREATE INDEX IF NOT EXISTS idx_sessions_token
        ON sessions(token_hash);
        """)


initialize_database()


# ================================================================
# 3. PASSWORD SECURITY
# ================================================================

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(24)

    value = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        300000
    )

    return salt, base64.b64encode(value).decode()


def verify_password(password, salt, saved_hash):
    _, candidate = hash_password(password, salt)
    return hmac.compare_digest(candidate, saved_hash)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def owner_exists():
    with database() as conn:
        return conn.execute(
            "SELECT id FROM users LIMIT 1"
        ).fetchone() is not None


# ================================================================
# 4. SESSION MANAGEMENT
# ================================================================

def create_session(user_id):
    token = secrets.token_urlsafe(48)

    with database() as conn:
        conn.execute("""
            INSERT INTO sessions(
                user_id, token_hash, expires_at, created_at
            )
            VALUES(?,?,?,?)
        """, (
            user_id,
            token_hash(token),
            time.time() + SESSION_DURATION,
            timestamp()
        ))

    return token


def set_session_cookie(response, token):
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        max_age=SESSION_DURATION,
        path="/"
    )


def current_user(request):
    token = request.cookies.get(COOKIE_NAME)

    if not token:
        raise HTTPException(401, "Please login")

    with database() as conn:
        row = conn.execute("""
            SELECT users.id, users.username
            FROM sessions
            JOIN users ON users.id=sessions.user_id
            WHERE sessions.token_hash=?
            AND sessions.expires_at>?
        """, (token_hash(token), time.time())).fetchone()

    if not row:
        raise HTTPException(401, "Session expired")

    return dict(row)


def require_owner(request):
    return current_user(request)


# ================================================================
# 5. MODELS
# ================================================================

class SetupData(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    password: str = Field(min_length=10, max_length=128)


class LoginData(BaseModel):
    username: str
    password: str


class ChatData(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    chat_id: Optional[int] = None


class NoteData(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    content: str = Field(max_length=10000)


class TaskData(BaseModel):
    title: str = Field(min_length=1, max_length=300)


class MemoryData(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class MissionData(BaseModel):
    completed: bool


# ================================================================
# 6. APPLICATION
# ================================================================

app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "microphone=(self)"

    return response


# ================================================================
# 7. HEALTH AND STATE
# ================================================================

@app.get("/api/health")
def health():
    return {
        "status": "online",
        "app": APP_NAME,
        "version": APP_VERSION,
        "time": timestamp()
    }


@app.get("/api/state")
def get_state():
    return {
        "app": APP_NAME,
        "version": APP_VERSION,
        "setup_required": not owner_exists(),
        "gemini_configured": bool(GEMINI_API_KEY),
        "voice_input": True,
        "voice_output": True,
        "database": "SQLite"
    }


@app.get("/api/me")
def get_me(request: Request):
    return require_owner(request)


# ================================================================
# 8. OWNER SETUP
# ================================================================

@app.post("/api/setup")
def setup(data: SetupData, response: Response):
    if owner_exists():
        raise HTTPException(403, "Owner already configured")

    username = data.username.strip()

    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,40}", username):
        raise HTTPException(400, "Invalid username")

    salt, password_hash = hash_password(data.password)

    with database() as conn:
        cursor = conn.execute("""
            INSERT INTO users(
                username, salt, password_hash, created_at
            )
            VALUES(?,?,?,?)
        """, (username, salt, password_hash, timestamp()))

        user_id = cursor.lastrowid

    token = create_session(user_id)
    set_session_cookie(response, token)

    return {"ok": True, "username": username}


# ================================================================
# 9. LOGIN
# ================================================================

@app.post("/api/login")
def login(data: LoginData, response: Response):
    with database() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE username=?",
            (data.username.strip(),)
        ).fetchone()

    if not user or not verify_password(
        data.password,
        user["salt"],
        user["password_hash"]
    ):
        raise HTTPException(401, "Incorrect login")

    token = create_session(user["id"])
    set_session_cookie(response, token)

    return {"ok": True, "username": user["username"]}


# ================================================================
# 10. LOGOUT
# ================================================================

@app.post("/api/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(COOKIE_NAME)

    if token:
        with database() as conn:
            conn.execute(
                "DELETE FROM sessions WHERE token_hash=?",
                (token_hash(token),)
            )

    response.delete_cookie(COOKIE_NAME, path="/")

    return {"ok": True}


# ================================================================
# 11. SAVED MEMORIES
# ================================================================

def get_user_memories(user_id):
    with database() as conn:
        rows = conn.execute("""
            SELECT content FROM memories
            WHERE user_id=?
            ORDER BY id DESC LIMIT 20
        """, (user_id,)).fetchall()

    return [row["content"] for row in rows]


# ================================================================
# 12. GEMINI AI ENGINE
# ================================================================

def gemini_generate(message, history=None, memories=None):
    if not GEMINI_API_KEY:
        raise HTTPException(
            503,
            "GEMINI_API_KEY is not configured"
        )

    history = history or []
    memories = memories or []

    system_prompt = """
You are SANIA, the Hindi and English AI assistant of
RAJESH ASSISTANT INFINITY.

PERSONALITY:
- Helpful and clear.
- Practical and logical.
- Respectful and patient.
- Hindi and English support.
- Do not claim to be human.
- Do not pretend that unavailable tools are connected.

CAPABILITIES:
- General learning.
- Coding explanations.
- Writing assistance.
- Planning.
- Creative ideas.
- Bhagavad Gita learning.
- Project assistance.

ACCURACY:
- Never invent facts or sources.
- Distinguish verified quotations from explanations.
- Do not claim to read minds.
- Do not diagnose health conditions.
- Explain uncertainty when needed.

SAFETY:
- Provide defensive cybersecurity education.
- Do not assist real-world violence.
- Keep game adventures fictional and age-appropriate.
"""

    if memories:
        system_prompt += "\nUSER-SAVED CONTEXT:\n"
        system_prompt += "\n".join(
            "- " + str(item) for item in memories
        )

    contents = [{
        "role": "user",
        "parts": [{"text": system_prompt}]
    }]

    for item in history[-12:]:
        role = "model" if item["role"] == "assistant" else "user"

        contents.append({
            "role": role,
            "parts": [{"text": item["content"]}]
        })

    contents.append({
        "role": "user",
        "parts": [{"text": message}]
    })

    payload = json.dumps({
        "contents": contents,
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 2048
        }
    }).encode()

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        + GEMINI_MODEL
        + ":generateContent?key="
        + GEMINI_API_KEY
    )

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as result:
            data = json.loads(result.read().decode())

        candidates = data.get("candidates", [])

        if not candidates:
            raise HTTPException(502, "AI returned no answer")

        parts = candidates[0].get("content", {}).get("parts", [])

        answer = "\n".join(
            p.get("text", "")
            for p in parts
            if p.get("text")
        )

        if not answer:
            raise HTTPException(502, "AI returned empty answer")

        return answer

    except urllib.error.HTTPError as error:
        details = error.read().decode(
            errors="replace"
        )[:1000]

        logger.error("Gemini HTTP error: %s", details)

        raise HTTPException(
            502,
            "Gemini request failed. Check API key, model and quota."
        )

    except HTTPException:
        raise

    except Exception:
        logger.exception("Gemini request failed")
        raise HTTPException(502, "Gemini service unavailable")


# ================================================================
# 13. CHAT OWNERSHIP
# ================================================================

def verify_chat(chat_id, user_id):
    with database() as conn:
        row = conn.execute("""
            SELECT id FROM chats
            WHERE id=? AND user_id=?
        """, (chat_id, user_id)).fetchone()

    if not row:
        raise HTTPException(404, "Chat not found")


# ================================================================
# 14. AI CHAT
# ================================================================

@app.post("/api/chat")
def chat(data: ChatData, request: Request):
    user = require_owner(request)
    message = data.message.strip()

    if not message:
        raise HTTPException(400, "Message is empty")

    chat_id = data.chat_id

    with database() as conn:
        if chat_id is None:
            cursor = conn.execute("""
                INSERT INTO chats(
                    user_id, title, created_at, updated_at
                )
                VALUES(?,?,?,?)
            """, (
                user["id"],
                message[:55],
                timestamp(),
                timestamp()
            ))

            chat_id = cursor.lastrowid

        else:
            verify_chat(chat_id, user["id"])

        rows = conn.execute("""
            SELECT role, content FROM messages
            WHERE chat_id=?
            ORDER BY id ASC LIMIT 30
        """, (chat_id,)).fetchall()

        history = [dict(row) for row in rows]

    memories = get_user_memories(user["id"])

    answer = gemini_generate(
        message,
        history,
        memories
    )

    with database() as conn:
        conn.execute("""
            INSERT INTO messages(
                chat_id, role, content, created_at
            )
            VALUES(?,?,?,?)
        """, (chat_id, "user", message, timestamp()))

        conn.execute("""
            INSERT INTO messages(
                chat_id, role, content, created_at
            )
            VALUES(?,?,?,?)
        """, (chat_id, "assistant", answer, timestamp()))

        conn.execute(
            "UPDATE chats SET updated_at=? WHERE id=?",
            (timestamp(), chat_id)
        )

    return {
        "ok": True,
        "chat_id": chat_id,
        "reply": answer
    }


# ================================================================
# 15. CHAT HISTORY
# ================================================================

@app.get("/api/chats")
def list_chats(request: Request):
    user = require_owner(request)

    with database() as conn:
        rows = conn.execute("""
            SELECT id, title, created_at, updated_at
            FROM chats
            WHERE user_id=?
            ORDER BY updated_at DESC
            LIMIT 100
        """, (user["id"],)).fetchall()

    return [dict(row) for row in rows]


@app.get("/api/chats/{chat_id}")
def read_chat(chat_id: int, request: Request):
    user = require_owner(request)
    verify_chat(chat_id, user["id"])

    with database() as conn:
        rows = conn.execute("""
            SELECT id, role, content, created_at
            FROM messages
            WHERE chat_id=?
            ORDER BY id ASC
        """, (chat_id,)).fetchall()

    return [dict(row) for row in rows]


@app.delete("/api/chats/{chat_id}")
def remove_chat(chat_id: int, request: Request):
    user = require_owner(request)
    verify_chat(chat_id, user["id"])

    with database() as conn:
        conn.execute(
            "DELETE FROM chats WHERE id=? AND user_id=?",
            (chat_id, user["id"])
        )

    return {"ok": True}


@app.delete("/api/chats")
def remove_all_chats(request: Request):
    user = require_owner(request)

    with database() as conn:
        conn.execute(
            "DELETE FROM chats WHERE user_id=?",
            (user["id"],)
        )

    return {"ok": True}


# ================================================================
# 16. NOTES MANAGER
# ================================================================

@app.get("/api/notes")
def get_notes(request: Request):
    user = require_owner(request)

    with database() as conn:
        rows = conn.execute("""
            SELECT id, title, content, created_at
            FROM notes
            WHERE user_id=?
            ORDER BY id DESC
        """, (user["id"],)).fetchall()

    return [dict(row) for row in rows]


@app.post("/api/notes")
def create_note(data: NoteData, request: Request):
    user = require_owner(request)

    with database() as conn:
        cursor = conn.execute("""
            INSERT INTO notes(user_id, title, content, created_at)
            VALUES(?,?,?,?)
        """, (
            user["id"],
            data.title.strip(),
            data.content,
            timestamp()
        ))

    return {"ok": True, "id": cursor.lastrowid}


@app.delete("/api/notes/{note_id}")
def remove_note(note_id: int, request: Request):
    user = require_owner(request)

    with database() as conn:
        conn.execute(
            "DELETE FROM notes WHERE id=? AND user_id=?",
            (note_id, user["id"])
        )

    return {"ok": True}


# ================================================================
# 17. TASK MANAGER
# ================================================================

@app.get("/api/tasks")
def get_tasks(request: Request):
    user = require_owner(request)

    with database() as conn:
        rows = conn.execute("""
            SELECT id, title, completed, created_at
            FROM tasks
            WHERE user_id=?
            ORDER BY id DESC
        """, (user["id"],)).fetchall()

    return [dict(row) for row in rows]


@app.post("/api/tasks")
def create_task(data: TaskData, request: Request):
    user = require_owner(request)

    with database() as conn:
        cursor = conn.execute("""
            INSERT INTO tasks(user_id, title, created_at)
            VALUES(?,?,?)
        """, (
            user["id"],
            data.title.strip(),
            timestamp()
        ))

    return {"ok": True, "id": cursor.lastrowid}


@app.patch("/api/tasks/{task_id}")
def toggle_task(task_id: int, request: Request):
    user = require_owner(request)

    with database() as conn:
        row = conn.execute("""
            SELECT completed FROM tasks
            WHERE id=? AND user_id=?
        """, (task_id, user["id"])).fetchone()

        if not row:
            raise HTTPException(404, "Task not found")

        value = 0 if row["completed"] else 1

        conn.execute("""
            UPDATE tasks SET completed=?
            WHERE id=? AND user_id=?
        """, (value, task_id, user["id"]))

    return {"ok": True, "completed": bool(value)}


@app.delete("/api/tasks/{task_id}")
def remove_task(task_id: int, request: Request):
    user = require_owner(request)

    with database() as conn:
        conn.execute(
            "DELETE FROM tasks WHERE id=? AND user_id=?",
            (task_id, user["id"])
        )

    return {"ok": True}


# ================================================================
# 18. MEMORY MANAGER
# ================================================================

@app.get("/api/memories")
def list_memories(request: Request):
    user = require_owner(request)

    with database() as conn:
        rows = conn.execute("""
            SELECT id, content, created_at
            FROM memories
            WHERE user_id=?
            ORDER BY id DESC
        """, (user["id"],)).fetchall()

    return [dict(row) for row in rows]


@app.post("/api/memories")
def create_memory(data: MemoryData, request: Request):
    user = require_owner(request)

    with database() as conn:
        cursor = conn.execute("""
            INSERT INTO memories(user_id, content, created_at)
            VALUES(?,?,?)
        """, (
            user["id"],
            data.content.strip(),
            timestamp()
        ))

    return {"ok": True, "id": cursor.lastrowid}


@app.delete("/api/memories/{memory_id}")
def remove_memory(memory_id: int, request: Request):
    user = require_owner(request)

    with database() as conn:
        conn.execute(
            "DELETE FROM memories WHERE id=? AND user_id=?",
            (memory_id, user["id"])
        )

    return {"ok": True}


# ================================================================
# 19. BHAGAVAD GITA LEARNING HELPER
# ================================================================

@app.post("/api/gita")
def gita_helper(data: ChatData, request: Request):
    user = require_owner(request)

    prompt = """
You are a respectful Bhagavad Gita learning assistant.

Explain teachings in simple Hindi or English.
If the user provides a verse, explain the supplied text.
Do not invent exact Sanskrit quotations or verse numbers.
Clearly distinguish general explanation from verified quotation.

USER QUESTION:
""" + data.message

    answer = gemini_generate(
        prompt,
        [],
        get_user_memories(user["id"])
    )

    return {"answer": answer}


# ================================================================
# 20. ALI BABA GAME - 40 MISSIONS
# ================================================================

MISSION_NAMES = [
    "The Hidden Map",
    "The Desert Trail",
    "The Old Library",
    "The Lost Key",
    "The Secret Garden",
    "The Mountain Path",
    "The Merchant's Clue",
    "The Crystal Cave",
    "The Silent Village",
    "The Forgotten Bridge",
    "The Puzzle Room",
    "The Golden Compass",
    "The Forest Signal",
    "The Ancient Scroll",
    "The Moonlit Tower",
    "The Secret Workshop",
    "The River Crossing",
    "The Royal Archive",
    "The Clockwork Door",
    "The Star Map",
    "The Hidden Observatory",
    "The Desert Library",
    "The Silver Token",
    "The Puzzle Garden",
    "The Old Lighthouse",
    "The Crystal Hall",
    "The Lost Journal",
    "The Secret Passage",
    "The Mountain Observatory",
    "The Golden Library",
    "The Whispering Forest",
    "The Ancient Compass",
    "The Hidden Workshop",
    "The Royal Garden",
    "The Final Map",
    "The Hall of Riddles",
    "The Last Clue",
    "The Treasure Puzzle",
    "The Grand Discovery",
    "The Journey's End"
]


@app.get("/api/missions")
def get_missions(request: Request):
    user = require_owner(request)

    with database() as conn:
        rows = conn.execute("""
            SELECT mission_number, completed
            FROM missions
            WHERE user_id=?
        """, (user["id"],)).fetchall()

    progress = {
        row["mission_number"]: bool(row["completed"])
        for row in rows
    }

    return [
        {
            "number": number,
            "name": MISSION_NAMES[number - 1],
            "completed": progress.get(number, False)
        }
        for number in range(1, 41)
    ]


@app.post("/api/missions/{mission_number}")
def save_mission(
    mission_number: int,
    data: MissionData,
    request: Request
):
    user = require_owner(request)

    if not 1 <= mission_number <= 40:
        raise HTTPException(400, "Mission number must be 1 to 40")

    with database() as conn:
        conn.execute("""
            INSERT INTO missions(
                user_id, mission_number, completed, updated_at
            )
            VALUES(?,?,?,?)
            ON CONFLICT(user_id, mission_number)
            DO UPDATE SET
                completed=excluded.completed,
                updated_at=excluded.updated_at
        """, (
            user["id"],
            mission_number,
            int(data.completed),
            timestamp()
        ))

    return {"ok": True}


# ================================================================
# 21. AI STATUS AND CONNECTION TEST
# ================================================================

@app.get("/api/ai-status")
def ai_status(request: Request):
    require_owner(request)

    return {
        "provider": "Google Gemini",
        "model": GEMINI_MODEL,
        "configured": bool(GEMINI_API_KEY)
    }


@app.post("/api/test-ai")
def test_ai(request: Request):
    user = require_owner(request)

    answer = gemini_generate(
        "Reply briefly: Sania AI connection is working.",
        [],
        get_user_memories(user["id"])
    )

    return {"ok": True, "reply": answer}


# ================================================================
# 22. DIAGNOSTICS
# ================================================================

@app.get("/api/diagnostics")
def diagnostics(request: Request):
    user = require_owner(request)

    counts = {}

    with database() as conn:
        for table in (
            "chats",
            "notes",
            "tasks",
            "memories",
            "missions"
        ):
            counts[table] = conn.execute(
                f"SELECT COUNT(*) FROM {table} WHERE user_id=?",
                (user["id"],)
            ).fetchone()[0]

    return {
        "application": APP_NAME,
        "version": APP_VERSION,
        "database": "connected",
        "gemini_configured": bool(GEMINI_API_KEY),
        "records": counts,
        "timestamp": timestamp()
    }


# ================================================================
# 23. ERROR HANDLING
# ================================================================

@app.exception_handler(Exception)
async def error_handler(request: Request, exc: Exception):
    logger.exception("Application error")

    try:
        with database() as conn:
            conn.execute("""
                INSERT INTO error_logs(message, created_at)
                VALUES(?,?)
            """, (str(exc)[:1000], timestamp()))
    except Exception:
        pass

    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"}
    )


# ================================================================
# 24. EMBEDDED FRONTEND
# ================================================================

HTML = r"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rajesh Assistant Infinity</title>

<style>
:root {
    --bg:#070b16;
    --panel:#101a30;
    --panel2:#172743;
    --blue:#16bfff;
    --cyan:#43eaff;
    --text:#edf7ff;
    --muted:#9aafc9;
    --border:#29405f;
    --green:#35d399;
    --red:#fb7185;
}

* {
    box-sizing:border-box;
}

body {
    margin:0;
    background:
      radial-gradient(circle at top right,#173d65,transparent 38%),
      var(--bg);
    color:var(--text);
    font-family:Arial,sans-serif;
    min-height:100vh;
}

button,input,textarea {
    font:inherit;
}

button {
    cursor:pointer;
}

.topbar {
    display:flex;
    justify-content:space-between;
    align-items:center;
    gap:10px;
    padding:15px;
    position:sticky;
    top:0;
    z-index:10;
    background:#091426;
    border-bottom:1px solid var(--border);
}

.logo {
    color:var(--cyan);
    font-weight:900;
    letter-spacing:1px;
    font-size:17px;
}

.subtitle {
    font-size:11px;
    color:var(--muted);
    margin-top:4px;
}

.layout {
    max-width:1250px;
    margin:auto;
    padding:15px;
    display:grid;
    grid-template-columns:220px minmax(0,1fr);
    gap:15px;
}

.panel {
    background:rgba(16,26,48,.96);
    border:1px solid var(--border);
    border-radius:16px;
    padding:15px;
}

.sidebar {
    position:sticky;
    top:80px;
    height:max-content;
}

.nav {
    display:block;
    width:100%;
    background:transparent;
    color:var(--text);
    border:1px solid transparent;
    padding:12px;
    text-align:left;
    border-radius:10px;
    margin:4px 0;
}

.nav:hover,.nav.active {
    background:var(--panel2);
    border-color:var(--blue);
}

.title {
    color:var(--cyan);
    font-weight:bold;
    font-size:18px;
    margin-bottom:15px;
}

input,textarea {
    width:100%;
    background:#081326;
    color:var(--text);
    border:1px solid var(--border);
    border-radius:10px;
    padding:12px;
    margin:7px 0 12px;
    outline:none;
}

textarea {
    min-height:95px;
    resize:vertical;
}

.primary {
    background:linear-gradient(110deg,#087fd1,#0ec9e9);
    color:white;
    border:0;
    padding:11px 15px;
    border-radius:10px;
    font-weight:bold;
}

.secondary {
    background:var(--panel2);
    border:1px solid var(--border);
    color:var(--text);
    padding:10px 13px;
    border-radius:10px;
}

.danger {
    background:#421c2c;
    border:1px solid #80354c;
    color:#ffd2dc;
    padding:8px 10px;
    border-radius:9px;
}

.row {
    display:flex;
    align-items:center;
    gap:8px;
    flex-wrap:wrap;
}

.grid {
    display:grid;
    grid-template-columns:repeat(auto-fit,minmax(145px,1fr));
    gap:10px;
}

.stat {
    padding:17px;
    background:#09162b;
    border:1px solid var(--border);
    border-radius:12px;
}

.stat strong {
    display:block;
    color:var(--cyan);
    font-size:24px;
}

.small {
    font-size:12px;
    color:var(--muted);
}

.chatbox {
    background:#071326;
    border:1px solid var(--border);
    border-radius:13px;
    min-height:380px;
    max-height:55vh;
    overflow-y:auto;
    padding:10px;
    margin:12px 0;
}

.message {
    padding:12px;
    border-radius:12px;
    margin:9px 0;
    white-space:pre-wrap;
    overflow-wrap:anywhere;
    line-height:1.55;
}

.user {
    background:#123b60;
    margin-left:12%;
}

.assistant {
    background:#172943;
    margin-right:7%;
    border-left:3px solid var(--cyan);
}

.item {
    background:#0a172c;
    border:1px solid var(--border);
    border-radius:10px;
    padding:12px;
    margin:9px 0;
    overflow-wrap:anywhere;
}

.hidden {
    display:none!important;
}

#auth {
    max-width:430px;
    margin:55px auto;
}

#toast {
    display:none;
    position:fixed;
    bottom:15px;
    left:50%;
    transform:translateX(-50%);
    background:#142d4c;
    border:1px solid var(--blue);
    padding:12px 16px;
    border-radius:10px;
    z-index:50;
    max-width:90%;
}

.mic-active {
    background:#9d1c36!important;
    border-color:#ff6383!important;
}

@media(max-width:750px) {
    .layout {
        grid-template-columns:1fr;
    }

    .sidebar {
        position:static;
        display:flex;
        overflow-x:auto;
        gap:5px;
        padding:8px;
    }

    .nav {
        width:auto;
        flex-shrink:0;
        white-space:nowrap;
    }

    .chatbox {
        min-height:330px;
    }

    .topbar {
        padding:12px;
    }
}
</style>
</head>

<body>

<header class="topbar">
    <div>
        <div class="logo">✦ RAJESH ASSISTANT INFINITY</div>
        <div class="subtitle">SANIA AI • 10X MASTER BUILD</div>
    </div>
    <div class="row">
        <span class="small" id="serverStatus">Checking...</span>
        <button class="secondary" onclick="logout()">Logout</button>
    </div>
</header>

<section id="auth" class="panel hidden">
    <div class="title" id="authTitle">Owner Setup</div>
    <p class="small" id="authText">Create your private account.</p>

    <label>Username</label>
    <input id="authUser" autocomplete="username">

    <label>Password</label>
    <input id="authPass" type="password"
           autocomplete="current-password">

    <button class="primary" style="width:100%"
            onclick="authenticate()">Continue</button>

    <p class="small">
      First setup requires a password of at least 10 characters.
    </p>
</section>

<div id="app" class="layout hidden">

<aside class="panel sidebar">
    <button class="nav active" onclick="page('home',this)">⌂ Dashboard</button>
    <button class="nav" onclick="page('chat',this)">✦ Sania Chat</button>
    <button class="nav" onclick="page('notes',this)">▤ Notes</button>
    <button class="nav" onclick="page('tasks',this)">✓ Tasks</button>
    <button class="nav" onclick="page('memories',this)">◈ Memories</button>
    <button class="nav" onclick="page('gita',this)">ॐ Gita Wisdom</button>
    <button class="nav" onclick="page('game',this)">♜ Ali Baba</button>
    <button class="nav" onclick="page('settings',this)">⚙ Settings</button>
</aside>

<main>

<section id="page-home" class="panel page">
    <div class="title">Welcome to Sania AI</div>
    <p>One unified personal AI workspace.</p>

    <div class="grid">
        <div class="stat">
            <strong>AI</strong>
            <span class="small">Gemini Engine</span>
        </div>
        <div class="stat">
            <strong>Voice</strong>
            <span class="small">Mic + Speech</span>
        </div>
        <div class="stat">
            <strong>40</strong>
            <span class="small">Game Missions</span>
        </div>
        <div class="stat">
            <strong>∞</strong>
            <span class="small">Learning Workspace</span>
        </div>
    </div>

    <br>
    <button class="primary" onclick="page('chat')">
        Start Sania AI
    </button>
</section>

<section id="page-chat" class="panel page hidden">
    <div class="title">✦ Sania AI Chat</div>

    <div class="row">
        <button class="secondary" onclick="newChat()">＋ New Chat</button>
        <button class="secondary" onclick="loadChats()">History</button>
        <button class="secondary" onclick="toggleVoice()" id="voiceToggle">
            🔊 Voice ON
        </button>
    </div>

    <div id="historyList"></div>

    <div class="chatbox" id="chatbox">
        <div class="message assistant">
            Namaste! Main Sania hoon. Aap Hindi ya English mein baat kar sakte hain.
        </div>
    </div>

    <textarea id="chatInput"
      placeholder="Type your message or press microphone..."></textarea>

    <div class="row">
        <button class="primary" onclick="sendMessage()">Send ➤</button>
        <button class="secondary" id="micButton"
                onclick="startMic()">🎙 MIC</button>
        <button class="secondary" onclick="stopVoice()">■ Stop</button>
    </div>

    <p class="small" id="voiceStatus">
        Microphone ready. Browser permission required.
    </p>
</section>

<section id="page-notes" class="panel page hidden">
    <div class="title">Notes Manager</div>
    <input id="noteTitle" placeholder="Note title">
    <textarea id="noteContent" placeholder="Write your note"></textarea>
    <button class="primary" onclick="addNote()">Save Note</button>
    <div id="notesList"></div>
</section>

<section id="page-tasks" class="panel page hidden">
    <div class="title">Task Manager</div>
    <input id="taskTitle" placeholder="New task">
    <button class="primary" onclick="addTask()">Add Task</button>
    <div id="tasksList"></div>
</section>

<section id="page-memories" class="panel page hidden">
    <div class="title">Memory System</div>
    <p class="small">Save information that Sania may use in future chats.</p>
    <textarea id="memoryText" placeholder="Write a memory"></textarea>
    <button class="primary" onclick="addMemory()">Save Memory</button>
    <div id="memoriesList"></div>
</section>

<section id="page-gita" class="panel page hidden">
    <div class="title">ॐ Bhagavad Gita Wisdom</div>
    <textarea id="gitaQuestion"
      placeholder="Ask about a Gita teaching or a verse..."></textarea>
    <button class="primary" onclick="askGita()">Ask Sania</button>
    <div id="gitaAnswer" class="item hidden"></div>
</section>

<section id="page-game" class="panel page hidden">
    <div class="title">Ali Baba — 40 Missions</div>
    <p class="small">
      Fictional puzzle and discovery adventure.
    </p>
    <div id="missionsList"></div>
</section>

<section id="page-settings" class="panel page hidden">
    <div class="title">System Settings</div>

    <button class="secondary" onclick="testAI()">
      Test Gemini Connection
    </button>

    <button class="secondary" onclick="diagnostics()">
      Diagnostics
    </button>

    <div id="settingsResult" class="item"></div>
</section>

</main>
</div>

<div id="toast"></div>

<script>
"use strict";

let chatId = null;
let voiceEnabled = true;
let recognition = null;
let isListening = false;

const $ = id => document.getElementById(id);

function notify(message) {
    const el = $("toast");
    el.textContent = message;
    el.style.display = "block";
    setTimeout(() => el.style.display = "none", 3000);
}

async function api(url, options={}) {
    const response = await fetch(url, {
        credentials:"same-origin",
        ...options,
        headers:{
            "Content-Type":"application/json",
            ...(options.headers || {})
        }
    });

    let data = {};

    try {
        data = await response.json();
    } catch(e) {}

    if (!response.ok) {
        throw new Error(data.detail || "Request failed");
    }

    return data;
}

async function initialize() {
    try {
        const state = await api("/api/state");

        if (state.setup_required) {
            $("authTitle").textContent = "Create Owner Account";
            $("authText").textContent =
                "First-time setup. Create your owner login.";
            $("auth").classList.remove("hidden");
        } else {
            try {
                await api("/api/me");
                showApp();
            } catch(e) {
                $("authTitle").textContent = "Owner Login";
                $("authText").textContent = "Login to continue.";
                $("auth").classList.remove("hidden");
            }
        }

        const health = await api("/api/health");
        $("serverStatus").textContent = health.status;

    } catch(e) {
        $("serverStatus").textContent = "Offline";
        notify(e.message);
    }
}

async function authenticate() {
    const username = $("authUser").value.trim();
    const password = $("authPass").value;

    try {
        const state = await api("/api/state");

        const endpoint = state.setup_required
            ? "/api/setup"
            : "/api/login";

        await api(endpoint, {
            method:"POST",
            body:JSON.stringify({username,password})
        });

        showApp();
        notify("Welcome!");

    } catch(e) {
        notify(e.message);
    }
}

function showApp() {
    $("auth").classList.add("hidden");
    $("app").classList.remove("hidden");
    page("home");
    loadChats();
}

async function logout() {
    try {
        await api("/api/logout",{method:"POST"});
    } catch(e) {}

    location.reload();
}

function page(name, button) {
    document.querySelectorAll(".page").forEach(el => {
        el.classList.add("hidden");
    });

    $("page-" + name).classList.remove("hidden");

    document.querySelectorAll(".nav").forEach(el => {
        el.classList.remove("active");
    });

    if (button) button.classList.add("active");

    if (name === "notes") loadNotes();
    if (name === "tasks") loadTasks();
    if (name === "memories") loadMemories();
    if (name === "game") loadMissions();
}

function addMessage(role, text) {
    const element = document.createElement("div");
    element.className = "message " + role;
    element.textContent = text;

    $("chatbox").appendChild(element);
    $("chatbox").scrollTop = $("chatbox").scrollHeight;
}

function newChat() {
    chatId = null;
    $("chatbox").innerHTML = "";
    addMessage(
        "assistant",
        "Namaste! Main Sania hoon. Kaise madad kar sakti hoon?"
    );
}

async function sendMessage() {
    const input = $("chatInput");
    const message = input.value.trim();

    if (!message) return;

    input.value = "";
    addMessage("user",message);

    const loading = document.createElement("div");
    loading.className = "message assistant";
    loading.textContent = "Sania is thinking...";
    $("chatbox").appendChild(loading);

    try {
        const result = await api("/api/chat",{
            method:"POST",
            body:JSON.stringify({
                message,
                chat_id:chatId
            })
        });

        chatId = result.chat_id;
        loading.textContent = result.reply;

        if (voiceEnabled) speak(result.reply);

        loadChats();

    } catch(e) {
        loading.textContent = "Error: " + e.message;
    }
}

async function loadChats() {
    try {
        const chats = await api("/api/chats");
        const area = $("historyList");
        area.innerHTML = "";

        chats.forEach(item => {
            const row = document.createElement("div");
            row.className = "item";

            const open = document.createElement("button");
            open.className = "secondary";
            open.textContent = item.title;
            open.onclick = () => openChat(item.id);

            const del = document.createElement("button");
            del.className = "danger";
            del.textContent = "Delete";
            del.onclick = () => deleteChat(item.id);

            row.append(open,del);
            area.appendChild(row);
        });

    } catch(e) {}
}

async function openChat(id) {
    try {
        const messages = await api("/api/chats/" + id);

        chatId = id;
        $("chatbox").innerHTML = "";

        messages.forEach(message => {
            addMessage(
                message.role === "assistant" ? "assistant" : "user",
                message.content
            );
        });

    } catch(e) {
        notify(e.message);
    }
}

async function deleteChat(id) {
    if (!confirm("Delete this conversation?")) return;

    try {
        await api("/api/chats/" + id,{method:"DELETE"});

        if (chatId === id) newChat();

        loadChats();
    } catch(e) {
        notify(e.message);
    }
}

// ============================================================
// VOICE INPUT
// ============================================================

function startMic() {
    const SpeechRecognition =
        window.SpeechRecognition ||
        window.webkitSpeechRecognition;

    if (!SpeechRecognition) {
        notify("Speech recognition is not supported in this browser.");
        return;
    }

    if (isListening && recognition) {
        recognition.stop();
        return;
    }

    recognition = new SpeechRecognition();

    recognition.lang = "hi-IN";
    recognition.continuous = false;
    recognition.interimResults = true;

    recognition.onstart = () => {
        isListening = true;
        $("micButton").textContent = "🔴 LISTENING";
        $("micButton").classList.add("mic-active");
        $("voiceStatus").textContent = "Listening...";
    };

    recognition.onresult = event => {
        let result = "";

        for (let i=event.resultIndex;i<event.results.length;i++) {
            result += event.results[i][0].transcript;
        }

        $("chatInput").value = result.trim();
    };

    recognition.onerror = event => {
        notify("Microphone error: " + event.error);
    };

    recognition.onend = () => {
        isListening = false;
        $("micButton").textContent = "🎙 MIC";
        $("micButton").classList.remove("mic-active");
        $("voiceStatus").textContent = "Microphone ready";
    };

    try {
        recognition.start();
    } catch(e) {
        notify("Could not start microphone");
    }
}

// ============================================================
// VOICE OUTPUT
// ============================================================

function speak(text) {
    if (!("speechSynthesis" in window)) {
        notify("Speech output not supported");
        return;
    }

    speechSynthesis.cancel();

    const utterance = new SpeechSynthesisUtterance(text);

    utterance.lang =
        /[\u0900-\u097F]/.test(text)
        ? "hi-IN"
        : "en-IN";

    utterance.rate = 1;
    utterance.pitch = 1;
    utterance.volume = 1;

    speechSynthesis.speak(utterance);
}

function stopVoice() {
    if ("speechSynthesis" in window) {
        speechSynthesis.cancel();
    }

    if (recognition && isListening) {
        recognition.stop();
    }
}

function toggleVoice() {
    voiceEnabled = !voiceEnabled;

    $("voiceToggle").textContent =
        voiceEnabled ? "🔊 Voice ON" : "🔇 Voice OFF";

    notify(voiceEnabled ? "Voice enabled" : "Voice disabled");
}

// ============================================================
// NOTES
// ============================================================

async function loadNotes() {
    try {
        const notes = await api("/api/notes");
        const area = $("notesList");
        area.innerHTML = "";

        notes.forEach(note => {
            const item = document.createElement("div");
            item.className = "item";

            const title = document.createElement("strong");
            title.textContent = note.title;

            const content = document.createElement("p");
            content.textContent = note.content;

            const del = document.createElement("button");
            del.className = "danger";
            del.textContent = "Delete";

            del.onclick = async () => {
                await api("/api/notes/" + note.id,{
                    method:"DELETE"
                });
                loadNotes();
            };

            item.append(title,content,del);
            area.appendChild(item);
        });

    } catch(e) {
        notify(e.message);
    }
}

async function addNote() {
    try {
        await api("/api/notes",{
            method:"POST",
            body:JSON.stringify({
                title:$("noteTitle").value,
                content:$("noteContent").value
            })
        });

        $("noteTitle").value = "";
        $("noteContent").value = "";

        loadNotes();
        notify("Note saved");

    } catch(e) {
        notify(e.message);
    }
}

// ============================================================
// TASKS
// ============================================================

async function loadTasks() {
    try {
        const tasks = await api("/api/tasks");
        const area = $("tasksList");
        area.innerHTML = "";

        tasks.forEach(task => {
            const item = document.createElement("div");
            item.className = "item";

            const title = document.createElement("span");
            title.textContent =
                (task.completed ? "✓ " : "○ ") + task.title;

            const toggle = document.createElement("button");
            toggle.className = "secondary";
            toggle.textContent = "Toggle";

            toggle.onclick = async () => {
                await api("/api/tasks/" + task.id,{
                    method:"PATCH"
                });
                loadTasks();
            };

            const del = document.createElement("button");
            del.className = "danger";
            del.textContent = "Delete";

            del.onclick = async () => {
                await api("/api/tasks/" + task.id,{
                    method:"DELETE"
                });
                loadTasks();
            };

            item.append(title,toggle,del);
            area.appendChild(item);
        });

    } catch(e) {
        notify(e.message);
    }
}

async function addTask() {
    try {
        await api("/api/tasks",{
            method:"POST",
            body:JSON.stringify({
                title:$("taskTitle").value
            })
        });

        $("taskTitle").value = "";
        loadTasks();

    } catch(e) {
        notify(e.message);
    }
}

// ============================================================
// MEMORIES
// ============================================================

async function loadMemories() {
    try {
        const memories = await api("/api/memories");
        const area = $("memoriesList");
        area.innerHTML = "";

        memories.forEach(memory => {
            const item = document.createElement("div");
            item.className = "item";

            const content = document.createElement("p");
            content.textContent = memory.content;

            const del = document.createElement("button");
            del.className = "danger";
            del.textContent = "Delete";

            del.onclick = async () => {
                await api("/api/memories/" + memory.id,{
                    method:"DELETE"
                });
                loadMemories();
            };

            item.append(content,del);
            area.appendChild(item);
        });

    } catch(e) {
        notify(e.message);
    }
}

async function addMemory() {
    try {
        await api("/api/memories",{
            method:"POST",
            body:JSON.stringify({
                content:$("memoryText").value
            })
        });

        $("memoryText").value = "";
        loadMemories();
        notify("Memory saved");

    } catch(e) {
        notify(e.message);
    }
}

// ============================================================
// BHAGAVAD GITA
// ============================================================

async function askGita() {
    const question = $("gitaQuestion").value.trim();

    if (!question) return;

    const area = $("gitaAnswer");
    area.classList.remove("hidden");
    area.textContent = "Sania is preparing an explanation...";

    try {
        const result = await api("/api/gita",{
            method:"POST",
            body:JSON.stringify({message:question})
        });

        area.textContent = result.answer;

        if (voiceEnabled) speak(result.answer);

    } catch(e) {
        area.textContent = e.message;
    }
}

// ============================================================
// ALI BABA GAME
// ============================================================

async function loadMissions() {
    try {
        const missions = await api("/api/missions");
        const area = $("missionsList");
        area.innerHTML = "";

        missions.forEach(mission => {
            const item = document.createElement("div");
            item.className = "item";

            const title = document.createElement("span");
            title.textContent =
                "Mission " + mission.number + ": " +
                mission.name +
                (mission.completed ? " ✓" : " — Pending");

            const button = document.createElement("button");
            button.className = "secondary";
            button.textContent =
                mission.completed ? "Undo" : "Complete";

            button.onclick = async () => {
                await api(
                    "/api/missions/" + mission.number,
                    {
                        method:"POST",
                        body:JSON.stringify({
                            completed:!mission.completed
                        })
                    }
                );

                loadMissions();
            };

            item.append(title,button);
            area.appendChild(item);
        });

    } catch(e) {
        notify(e.message);
    }
}

// ============================================================
// SETTINGS
// ============================================================

async function testAI() {
    $("settingsResult").textContent =
        "Testing Gemini connection...";

    try {
        const result = await api("/api/test-ai",{
            method:"POST"
        });

        $("settingsResult").textContent = result.reply;

    } catch(e) {
        $("settingsResult").textContent = e.message;
    }
}

async function diagnostics() {
    try {
        const result = await api("/api/diagnostics");

        $("settingsResult").textContent =
            JSON.stringify(result,null,2);

    } catch(e) {
        $("settingsResult").textContent = e.message;
    }
}

// ============================================================
// KEYBOARD SUPPORT
// ============================================================

$("chatInput").addEventListener("keydown",event => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendMessage();
    }
});

initialize();

</script>
</body>
</html>
"""


# ================================================================
# 25. HOME PAGE
# ================================================================

@app.get("/", response_class=HTMLResponse)
def homepage():
    return HTML


# ================================================================
# 26. START SERVER
# ================================================================

if __name__ == "__main__":
    import uvicorn

    if not SECRET or SECRET == "CHANGE_THIS_SECRET_BEFORE_DEPLOYMENT":
        logger.warning(
            "Set a strong RAJESH_SECRET before production deployment."
        )

    uvicorn.run(2
        app,
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000"))
    )
