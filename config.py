"""Configuration loader for ULTRON. Reads secrets strictly from environment / .env."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"
TASKS_FILE = BASE_DIR / "tasks.nd"
TASKS_FALLBACK_FILE = BASE_DIR / "tasks.md"
MEMORY_FILE = BASE_DIR / "memory.json"

load_dotenv(dotenv_path=ENV_FILE, override=False)

# Valid Gemini prebuilt voices for TTS
AVAILABLE_VOICES: List[str] = [
    "Kore",
    "Puck",
    "Charon",
    "Fenrir",
    "Aoede",
    "Zephyr",
    "Leda",
    "Orus",
]


def _get(key: str, default: str = "") -> str:
    return os.getenv(key, default).strip()


def get_settings() -> Dict[str, object]:
    """Return current runtime settings with secrets masked."""
    gemini_key = _get("GEMINI_API_KEY")
    youtube_key = _get("YOUTUBE_API_KEY")
    return {
        "gemini_configured": bool(gemini_key and gemini_key != "your_gemini_api_key_here"),
        "gemini_key_hint": f"••••{gemini_key[-4:]}" if len(gemini_key) >= 4 else "",
        "gemini_model": _get("GEMINI_MODEL", "gemini-2.5-flash"),
        "tts_model": _get("TTS_MODEL", "gemini-2.5-flash-preview-tts"),
        "voice_name": _get("VOICE_NAME", "Kore") or "Kore",
        "available_voices": AVAILABLE_VOICES,
        "default_city": _get("DEFAULT_CITY", "Mumbai"),
        "default_stocks": [
            s.strip().upper()
            for s in _get("DEFAULT_STOCKS", "RELIANCE.NS,TCS.NS,AAPL").split(",")
            if s.strip()
        ],
        "youtube_configured": bool(youtube_key),
        "youtube_channel_id": _get("YOUTUBE_CHANNEL_ID"),
        "google_credentials_exists": get_google_credentials_path().exists(),
        "google_token_exists": get_google_token_path().exists(),
        "port": int(_get("PORT", "8000") or "8000"),
    }


def get_gemini_api_key() -> str:
    key = _get("GEMINI_API_KEY")
    if key == "your_gemini_api_key_here":
        return ""
    return key


def get_gemini_model() -> str:
    return _get("GEMINI_MODEL", "gemini-2.5-flash") or "gemini-2.5-flash"


def get_tts_model() -> str:
    return _get("TTS_MODEL", "gemini-2.5-flash-preview-tts") or "gemini-2.5-flash-preview-tts"


def get_voice_name() -> str:
    return _get("VOICE_NAME", "Kore") or "Kore"


def get_default_city() -> str:
    return _get("DEFAULT_CITY", "Mumbai") or "Mumbai"


def get_default_stocks() -> List[str]:
    return [
        s.strip().upper()
        for s in _get("DEFAULT_STOCKS", "RELIANCE.NS,TCS.NS,AAPL").split(",")
        if s.strip()
    ]


def get_youtube_api_key() -> str:
    return _get("YOUTUBE_API_KEY")


def get_youtube_channel_id() -> str:
    return _get("YOUTUBE_CHANNEL_ID")


def get_google_credentials_path() -> Path:
    raw = _get("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    path = Path(raw)
    return path if path.is_absolute() else BASE_DIR / path


def get_google_token_path() -> Path:
    raw = _get("GOOGLE_TOKEN_FILE", "token.json")
    path = Path(raw)
    return path if path.is_absolute() else BASE_DIR / path


def update_env_values(updates: Dict[str, str]) -> None:
    """Update os.environ and persist allowed keys into .env cleanly."""
    allowed = {
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "TTS_MODEL",
        "VOICE_NAME",
        "DEFAULT_CITY",
        "DEFAULT_STOCKS",
        "YOUTUBE_API_KEY",
        "YOUTUBE_CHANNEL_ID",
    }
    filtered = {k: str(v).strip() for k, v in updates.items() if k in allowed and v is not None}
    if not filtered:
        return

    for k, v in filtered.items():
        os.environ[k] = v

    existing_lines: List[str] = []
    if ENV_FILE.exists():
        existing_lines = ENV_FILE.read_text(encoding="utf-8").splitlines()

    seen = set()
    new_lines: List[str] = []
    for line in existing_lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in line:
            key = line.split("=", 1)[0].strip()
            if key in filtered:
                new_lines.append(f"{key}={filtered[key]}")
                seen.add(key)
                continue
        new_lines.append(line)

    for key, val in filtered.items():
        if key not in seen:
            new_lines.append(f"{key}={val}")

    ENV_FILE.write_text("\n".join(new_lines).rstrip() + "\n", encoding="utf-8")
