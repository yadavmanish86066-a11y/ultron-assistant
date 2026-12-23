"""Persistent memory store backed by memory.json with 'yaad rakhna' trigger detection."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from config import MEMORY_FILE

DEFAULT_MEMORY: Dict[str, object] = {
    "profile": {
        "name": "Boss",
        "preferred_language": "Hinglish",
        "city": "Mumbai",
        "likes": [],
    },
    "upcoming_meetings": [],
    "facts": [],
    "updated_at": "",
}

# Patterns that explicitly tell Ultron to remember something in Hinglish or English
MEMORY_PATTERNS = [
    re.compile(r"(?:hey\s+ultron[,!\s]*)?(?:ultron[,!\s]*)?yaad\s+rakhn[ae](?:\s+ki)?[\s,:\-]+(.+)", re.IGNORECASE),
    re.compile(r"(?:hey\s+ultron[,!\s]*)?(?:ultron[,!\s]*)?remember(?:\s+that)?[\s,:\-]+(.+)", re.IGNORECASE),
    re.compile(r"(?:please\s+)?note\s+kar\s+lo(?:\s+ki)?[\s,:\-]+(.+)", re.IGNORECASE),
    re.compile(r"save\s+(?:this\s+)?memory[\s,:\-]+(.+)", re.IGNORECASE),
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def extract_memory_trigger(text: str) -> Optional[str]:
    """Extract the fact string if user says 'yaad rakhna...' or 'remember...'."""
    cleaned = text.strip()
    for pat in MEMORY_PATTERNS:
        m = pat.search(cleaned)
        if m:
            fact = m.group(1).strip().strip(".")
            if len(fact) >= 2:
                return fact
    return None


class MemoryStore:
    """Thread-safe JSON memory store for user facts, preferences, and meetings."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or MEMORY_FILE
        self.data: Dict[str, object] = {}
        self.load()

    def load(self) -> Dict[str, object]:
        if not self.path.exists():
            self.data = json.loads(json.dumps(DEFAULT_MEMORY))
            self.data["updated_at"] = _now_iso()
            self.save()
            return self.data
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(loaded, dict):
                raise ValueError("memory.json must contain a JSON object")
        except (json.JSONDecodeError, ValueError):
            loaded = json.loads(json.dumps(DEFAULT_MEMORY))

        # Ensure required keys exist
        loaded.setdefault("profile", {"name": "Boss", "preferred_language": "Hinglish", "likes": []})
        loaded.setdefault("upcoming_meetings", [])
        loaded.setdefault("facts", [])
        self.data = loaded
        return self.data

    def save(self) -> None:
        self.data["updated_at"] = _now_iso()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def add_fact(self, text: str, category: str = "note") -> Dict[str, object]:
        self.load()
        clean = text.strip()
        if not clean:
            raise ValueError("Memory text cannot be empty")

        # Update smart profile fields if mentioned explicitly
        profile = self.data.setdefault("profile", {})
        if isinstance(profile, dict):
            name_match = re.search(
                r"(?:mera\s+naam|my\s+name\s+is)\s+([A-Za-z][A-Za-z\s]{1,30}?)(?:\s+(?:hai|hoon|he)\b|[.,!]|$)",
                clean,
                re.IGNORECASE,
            )
            if name_match:
                profile["name"] = name_match.group(1).strip().title()
                category = "profile"

            city_match = re.search(r"(?:main|i\s+live\s+in)\s+([A-Za-z\s]{2,25})\s+(?:mein\s+rehta|me\s+rehta|se\s+hoon)?", clean, re.IGNORECASE)
            if city_match and ("rehta" in clean.lower() or "live in" in clean.lower() or "se hoon" in clean.lower()):
                profile["city"] = city_match.group(1).strip().title()
                category = "profile"

            like_match = re.search(r"(?:mujhe|i\s+like|i\s+love)\s+(.+?)(?:\s+pasand\s+hai)?$", clean, re.IGNORECASE)
            if like_match and ("pasand" in clean.lower() or "i like" in clean.lower() or "i love" in clean.lower()):
                item = like_match.group(1).strip().strip(".")
                likes = profile.setdefault("likes", [])
                if isinstance(likes, list) and item and item not in likes:
                    likes.append(item)
                    category = "preference"

        lower_clean = clean.lower()
        if any(kw in lower_clean for kw in ("meeting", "call at", "appointment", "sync")):
            meetings = self.data.setdefault("upcoming_meetings", [])
            if isinstance(meetings, list) and clean not in meetings:
                meetings.append(clean)
                category = "meeting"

        facts: List[Dict[str, str]] = self.data.setdefault("facts", [])  # type: ignore[assignment]
        # Avoid exact duplicate
        for existing in facts:
            if isinstance(existing, dict) and existing.get("text", "").lower() == clean.lower():
                return existing

        entry = {
            "id": f"mem_{uuid.uuid4().hex[:8]}",
            "text": clean,
            "category": category,
            "created_at": _now_iso(),
        }
        facts.append(entry)
        self.save()
        return entry

    def add_meeting(self, title: str, when: str = "") -> None:
        self.load()
        meetings = self.data.setdefault("upcoming_meetings", [])
        label = f"{title} ({when})" if when else title
        if isinstance(meetings, list) and label not in meetings:
            meetings.append(label)
            self.save()

    def delete_fact(self, fact_id: str) -> bool:
        self.load()
        facts = self.data.get("facts", [])
        if not isinstance(facts, list):
            return False
        new_facts = [f for f in facts if not (isinstance(f, dict) and f.get("id") == fact_id)]
        if len(new_facts) == len(facts):
            return False
        self.data["facts"] = new_facts
        self.save()
        return True

    def update_profile(self, name: Optional[str] = None, city: Optional[str] = None, likes: Optional[List[str]] = None) -> Dict[str, object]:
        self.load()
        profile = self.data.setdefault("profile", {})
        if isinstance(profile, dict):
            if name is not None and name.strip():
                profile["name"] = name.strip()
            if city is not None and city.strip():
                profile["city"] = city.strip()
            if likes is not None:
                profile["likes"] = [x.strip() for x in likes if x.strip()]
        self.save()
        return self.data

    def format_for_prompt(self) -> str:
        self.load()
        lines: List[str] = []
        profile = self.data.get("profile", {})
        if isinstance(profile, dict):
            if profile.get("name"):
                lines.append(f"User's name: {profile['name']} (still call them 'boss').")
            if profile.get("city"):
                lines.append(f"User's city: {profile['city']}")
            likes = profile.get("likes", [])
            if likes:
                lines.append(f"User likes: {', '.join(str(x) for x in likes)}")

        meetings = self.data.get("upcoming_meetings", [])
        if isinstance(meetings, list) and meetings:
            lines.append("Upcoming meetings noted: " + "; ".join(str(m) for m in meetings[-8:]))

        facts = self.data.get("facts", [])
        if isinstance(facts, list) and facts:
            lines.append("Saved memories:")
            for f in facts[-20:]:
                if isinstance(f, dict) and f.get("text"):
                    lines.append(f"- {f['text']}")

        return "\n".join(lines) if lines else "No memories saved yet."
