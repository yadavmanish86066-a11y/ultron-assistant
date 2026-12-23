"""ULTRON — Personal AI Voice Assistant (FastAPI Backend + PWA Server).

Run locally with one command:
    python main.py
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict, List, Optional

import uvicorn
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from config import (
    BASE_DIR,
    get_gemini_api_key,
    get_settings,
    update_env_values,
)
from core.brain import UltronBrain
from core.memory import MemoryStore
from core.tasks import TasksManager
from core.tools import (
    build_whatsapp_link,
    calendar_list_today,
    fetch_stock_quote,
    fetch_weather,
    fetch_youtube_stats,
    finish_google_oauth,
    get_google_auth_status,
    gmail_list_latest,
    start_google_oauth_url,
)
from core.voice import synthesize_speech, transcribe_audio

logging.basicConfig(level=logging.INFO, format="[ULTRON] %(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("ultron")

STATIC_DIR = BASE_DIR / "static"

tasks_manager = TasksManager()
memory_store = MemoryStore()
brain = UltronBrain(memory_store, tasks_manager)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task_info = tasks_manager.get_all()
    memory_store.load()
    logger.info(
        "ONLINE // Loaded %s (%d pending / %d total tasks) | Gemini key: %s",
        task_info["file"],
        task_info["pending_count"],
        task_info["total_count"],
        "SET" if get_gemini_api_key() else "MISSING (set in .env or Settings)",
    )
    yield


app = FastAPI(title="ULTRON AI Voice Assistant", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)


class SpeakRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2500)
    voice_name: Optional[str] = None


class TaskCreateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=500)


class TasksRawRequest(BaseModel):
    raw: str


class MemoryAddRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=500)
    category: str = "note"


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    city: Optional[str] = None
    likes: Optional[List[str]] = None


class SettingsUpdateRequest(BaseModel):
    GEMINI_API_KEY: Optional[str] = None
    VOICE_NAME: Optional[str] = None
    DEFAULT_CITY: Optional[str] = None
    DEFAULT_STOCKS: Optional[str] = None
    YOUTUBE_API_KEY: Optional[str] = None
    YOUTUBE_CHANNEL_ID: Optional[str] = None


class WhatsAppRequest(BaseModel):
    phone: str
    message: str


# ---------------------------------------------------------------------------
# Health & Status
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    task_info = tasks_manager.get_all()
    settings = get_settings()
    return {
        "status": "ONLINE",
        "assistant": "ULTRON",
        "model": settings["gemini_model"],
        "voice_name": settings["voice_name"],
        "gemini_configured": settings["gemini_configured"],
        "tasks_file": task_info["file"],
        "pending_tasks": task_info["pending_count"],
        "memory_count": len(memory_store.data.get("facts", [])),  # type: ignore[arg-type]
        "google_auth": get_google_auth_status(),
    }


# ---------------------------------------------------------------------------
# Brain Chat
# ---------------------------------------------------------------------------
@app.post("/api/chat")
def chat_endpoint(req: ChatRequest):
    try:
        result = brain.chat(req.message)
        return result
    except Exception as exc:
        logger.exception("Chat error")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/chat/reset")
def reset_chat():
    brain.reset_history()
    return {"ok": True, "message": "Chat history cleared, boss."}


# ---------------------------------------------------------------------------
# Voice: Gemini TTS & STT Fallback
# ---------------------------------------------------------------------------
@app.post("/api/tts")
def tts_endpoint(req: SpeakRequest):
    try:
        audio_bytes, mime_type = synthesize_speech(req.text, voice_name=req.voice_name)
        return Response(content=audio_bytes, media_type=mime_type)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("TTS error")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/stt")
async def stt_endpoint(audio: UploadFile = File(...)):
    try:
        data = await audio.read()
        mime = audio.content_type or "audio/webm"
        text = transcribe_audio(data, mime_type=mime)
        return {"ok": True, "text": text}
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("STT error")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Tasks (tasks.nd)
# ---------------------------------------------------------------------------
@app.get("/api/tasks")
def get_tasks():
    return tasks_manager.get_all()


@app.post("/api/tasks")
def add_task(req: TaskCreateRequest):
    item = tasks_manager.add_task(req.text)
    return {"ok": True, "item": item, "tasks": tasks_manager.get_all()}


@app.post("/api/tasks/{task_id}/toggle")
def toggle_task(task_id: int):
    try:
        item = tasks_manager.toggle_task(task_id)
        return {"ok": True, "item": item, "tasks": tasks_manager.get_all()}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.put("/api/tasks/raw")
def save_tasks_raw(req: TasksRawRequest):
    return {"ok": True, "tasks": tasks_manager.save_raw(req.raw)}


# ---------------------------------------------------------------------------
# Memory (memory.json)
# ---------------------------------------------------------------------------
@app.get("/api/memory")
def get_memory():
    return memory_store.load()


@app.post("/api/memory")
def add_memory(req: MemoryAddRequest):
    entry = memory_store.add_fact(req.text, category=req.category)
    return {"ok": True, "entry": entry, "memory": memory_store.load()}


@app.delete("/api/memory/{fact_id}")
def delete_memory(fact_id: str):
    deleted = memory_store.delete_fact(fact_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory not found")
    return {"ok": True, "memory": memory_store.load()}


@app.put("/api/memory/profile")
def update_profile(req: ProfileUpdateRequest):
    updated = memory_store.update_profile(name=req.name, city=req.city, likes=req.likes)
    return {"ok": True, "memory": updated}


# ---------------------------------------------------------------------------
# Tools & Morning Briefing
# ---------------------------------------------------------------------------
@app.get("/api/briefing")
def morning_briefing(city: Optional[str] = None):
    try:
        return brain.generate_morning_briefing(city=city)
    except Exception as exc:
        logger.exception("Briefing error")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/tools/weather")
def tool_weather(city: Optional[str] = None):
    return fetch_weather(city)


@app.get("/api/tools/stock/{ticker}")
def tool_stock(ticker: str):
    return fetch_stock_quote(ticker)


@app.get("/api/tools/youtube")
def tool_youtube(channel_id: Optional[str] = None):
    return fetch_youtube_stats(channel_id)


@app.post("/api/tools/whatsapp")
def tool_whatsapp(req: WhatsAppRequest):
    return build_whatsapp_link(req.phone, req.message)


@app.get("/api/tools/gmail")
def tool_gmail(max_results: int = 5):
    return gmail_list_latest(max_results=max_results)


@app.get("/api/tools/calendar")
def tool_calendar():
    return calendar_list_today()


# ---------------------------------------------------------------------------
# Google OAuth (Gmail + Calendar)
# ---------------------------------------------------------------------------
@app.get("/api/auth/google/status")
def google_status():
    return get_google_auth_status()


@app.get("/api/auth/google/start")
def google_start(request: Request):
    redirect_uri = str(request.url_for("google_callback"))
    res = start_google_oauth_url(redirect_uri)
    if not res.get("ok"):
        return JSONResponse(status_code=400, content=res)
    return res


@app.get("/api/auth/google/callback", name="google_callback")
def google_callback(request: Request):
    os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")
    redirect_uri = str(request.url_for("google_callback"))
    try:
        finish_google_oauth(redirect_uri, str(request.url))
        return JSONResponse({"ok": True, "message": "Google connected! Close this tab and return to ULTRON."})
    except Exception as exc:
        return JSONResponse(status_code=400, content={"ok": False, "error": str(exc)})


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
@app.get("/api/settings")
def read_settings():
    return get_settings()


@app.post("/api/settings")
def save_settings(req: SettingsUpdateRequest):
    updates: Dict[str, str] = {}
    for key, val in req.model_dump(exclude_none=True).items():
        # Ignore empty API key fields so users can update voice without wiping their key
        if key in ("GEMINI_API_KEY", "YOUTUBE_API_KEY") and not str(val).strip():
            continue
        updates[key] = str(val)
    update_env_values(updates)
    return {"ok": True, "settings": get_settings()}


# ---------------------------------------------------------------------------
# PWA Assets & Frontend
# ---------------------------------------------------------------------------
@app.get("/manifest.json")
def serve_manifest():
    return FileResponse(STATIC_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js")
def serve_sw():
    return FileResponse(
        STATIC_DIR / "sw.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/"},
    )


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_index():
    return FileResponse(STATIC_DIR / "index.html")


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    print(f"\n  ⚡ ULTRON // ONLINE  ->  http://localhost:{port}\n")
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
