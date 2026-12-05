
import os
import sqlite3
from pathlib import Path
from datetime import datetime
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from google import genai


# ==========================================
# RAJESH ASSISTANT INFINITY 100.0
# ==========================================

APP_NAME = "RAJESH ASSISTANT INFINITY 100.0"

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = os.getenv(
    "DT_DB_PATH",
    str(BASE_DIR / "rajesh_assistant.db")
)

INDEX_FILE = BASE_DIR / "index.html"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-2.5-flash"
)

client = (
    genai.Client(api_key=GEMINI_API_KEY)
    if GEMINI_API_KEY
    else None
)


# ==========================================
# DATABASE
# ==========================================

def init_db():

    with sqlite3.connect(DB_PATH) as db:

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


# ==========================================
# FASTAPI LIFESPAN
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    init_db()

    yield


# ==========================================
# FASTAPI APPLICATION
# ==========================================

app = FastAPI(
    title=APP_NAME,
    version="100.0",
    lifespan=lifespan
)


# ==========================================
# CORS
# ==========================================

app.add_middleware(
    CORSMiddleware,

    allow_origins=os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000"
    ).split(","),

    allow_credentials=True,

    allow_methods=["GET", "POST"],

    allow_headers=[
        "Content-Type",
        "Authorization"
    ],
)


# ==========================================
# REQUEST MODELS
# ==========================================

class ChatRequest(BaseModel):
    message: str


class NoteRequest(BaseModel):
    content: str


# ==========================================
# HOME
# ==========================================

@app.get("/")
def home():

    if not INDEX_FILE.exists():

        raise HTTPException(
            status_code=500,
            detail="index.html file not found"
        )

    return FileResponse(INDEX_FILE)


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/api/health")
def health():

    return {
        "app": APP_NAME,
        "status": "healthy",
        "gemini_configured": client is not None
    }


# ==========================================
# SANIA AI CHAT
# ==========================================

@app.post("/api/chat")
def chat(data: ChatRequest):

    message = data.message.strip()

    if not message:

        raise HTTPException(
            status_code=400,
            detail="Message is required"
        )

    if client is None:

        raise HTTPException(
            status_code=503,
            detail="Gemini API key is not configured"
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

        reply = (
            response.text
            or "माफ़ कीजिए, जवाब नहीं मिल पाया।"
        )

        with sqlite3.connect(DB_PATH) as db:

            db.execute(
                """
                INSERT INTO chat_history
                (user_message, assistant_reply, created_at)
                VALUES (?, ?, ?)
                """,
                (
                    message,
                    reply,
                    datetime.now().isoformat()
                )
            )

        return {
            "reply": reply,
            "persona": "SANIA"
        }

    except HTTPException:
        raise

    except Exception:

        raise HTTPException(
            status_code=502,
            detail="AI service request failed"
        )


# ==========================================
# CHAT HISTORY
# ==========================================

@app.get("/api/history")
def history():

    with sqlite3.connect(DB_PATH) as db:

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


# ==========================================
# ADD NOTE
# ==========================================

@app.post("/api/notes")
def add_note(data: NoteRequest):

    content = data.content.strip()

    if not content:

        raise HTTPException(
            status_code=400,
            detail="Note cannot be empty"
        )

    with sqlite3.connect(DB_PATH) as db:

        cursor = db.execute(
            """
            INSERT INTO notes (content, created_at)
            VALUES (?, ?)
            """,
            (
                content,
                datetime.now().isoformat()
            )
        )

    return {
        "id": cursor.lastrowid,
        "message": "Note saved"
    }


# ==========================================
# GET NOTES
# ==========================================

@app.get("/api/notes")
def get_notes():

    with sqlite3.connect(DB_PATH) as db:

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


# ==========================================
# END OF APPLICATION
# ==========================================
