"""Comprehensive tests for all 6 ULTRON features and FastAPI PWA routes."""

from __future__ import annotations

import io
import wave
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import main as ultron_main
from core.brain import BASE_SYSTEM_PROMPT, UltronBrain, build_system_instruction, is_wake_only
from core.memory import MemoryStore, extract_memory_trigger
from core.tasks import TasksManager, parse_tasks_text
from core.tools import build_whatsapp_link, fetch_youtube_stats, gmail_list_latest, calendar_list_today
from core.voice import pcm_to_wav


# ---------------------------------------------------------------------------
# 1. Tasks (tasks.nd)
# ---------------------------------------------------------------------------
def test_tasks_parse_and_manage(tmp_path: Path):
    tf = tmp_path / "tasks.nd"
    tf.write_text(
        "# ULTRON Tasks\n\n## Daily\n- [ ] Morning briefing\n- [x] Setup HUD\n- Check emails\n",
        encoding="utf-8",
    )
    mgr = TasksManager(path=tf)
    info = mgr.get_all()
    assert info["file"] == "tasks.nd"
    assert info["total_count"] == 3
    assert info["pending_count"] == 2

    added = mgr.add_task("Call Rahul at 5pm")
    assert added["text"] == "Call Rahul at 5pm"
    assert mgr.get_all()["total_count"] == 4

    toggled = mgr.toggle_task(1)
    assert toggled["done"] is True
    prompt_str = mgr.format_for_prompt()
    assert "Morning briefing" in prompt_str
    assert "DONE" in prompt_str


def test_parse_tasks_handles_numbered_and_bullets():
    items = parse_tasks_text("## Work\n1. Ship app\n* Review PR\n")
    assert [i["text"] for i in items] == ["Ship app", "Review PR"]


# ---------------------------------------------------------------------------
# 2. Voice (TTS PCM -> WAV)
# ---------------------------------------------------------------------------
def test_pcm_to_wav_produces_valid_wav():
    # 0.1s of silence at 24kHz mono 16-bit PCM
    pcm = b"\x00\x00" * 2400
    wav_bytes = pcm_to_wav(pcm, sample_rate=24000, channels=1, sample_width=2)
    assert wav_bytes[:4] == b"RIFF"
    assert wav_bytes[8:12] == b"WAVE"
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 24000
        assert wf.getsampwidth() == 2
        assert wf.getnframes() == 2400

    # Idempotent if already WAV
    assert pcm_to_wav(wav_bytes) == wav_bytes


# ---------------------------------------------------------------------------
# 3. Brain & System Prompt
# ---------------------------------------------------------------------------
def test_system_prompt_contains_required_persona_and_context(tmp_path: Path):
    mem = MemoryStore(path=tmp_path / "memory.json")
    mem.add_fact("Mujhe masala chai pasand hai")
    tasks = TasksManager(path=tmp_path / "tasks.nd")
    tasks.add_task("Finish pitch deck")

    instruction = build_system_instruction(mem, tasks)
    assert BASE_SYSTEM_PROMPT in instruction
    assert "masala chai" in instruction
    assert "Finish pitch deck" in instruction
    assert "Hinglish" in instruction


# ---------------------------------------------------------------------------
# 4. Wake Word
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "phrase",
    ["Hey Ultron", "hey ultron!", "ultron", "ok altron", "Hello electron", "हे अल्ट्रॉन"],
)
def test_wake_word_detection(phrase: str):
    assert is_wake_only(phrase) is True


def test_wake_word_not_triggered_on_normal_sentence():
    assert is_wake_only("Aaj ka weather kaisa hai?") is False


def test_brain_wake_reply_exact(tmp_path: Path):
    mem = MemoryStore(path=tmp_path / "memory.json")
    tasks = TasksManager(path=tmp_path / "tasks.nd")
    brain = UltronBrain(mem, tasks)
    res = brain.chat("Hey Ultron")
    assert res["reply"] == "Haan boss, boliye?"
    assert res["wake_reply"] is True


# ---------------------------------------------------------------------------
# 5. Tools
# ---------------------------------------------------------------------------
def test_whatsapp_link_builder_indian_and_intl():
    r1 = build_whatsapp_link("9876543210", "Hey bhai, chai pe milte hain!")
    assert r1["ok"] is True
    assert r1["phone"] == "919876543210"
    assert r1["url"].startswith("https://wa.me/919876543210?text=")
    assert "chai" in r1["url"]

    r2 = build_whatsapp_link("+1 415 555 0199", "Meeting at 3 PM")
    assert r2["phone"] == "14155550199"


def test_optional_tools_report_setup_needed(monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    monkeypatch.delenv("YOUTUBE_CHANNEL_ID", raising=False)
    yt = fetch_youtube_stats()
    assert yt["ok"] is False
    assert yt.get("setup_needed") is True

    with patch("core.tools._load_google_creds", return_value=None):
        assert gmail_list_latest()["setup_needed"] is True
        assert calendar_list_today()["setup_needed"] is True


# ---------------------------------------------------------------------------
# 6. Memory ("yaad rakhna...")
# ---------------------------------------------------------------------------
def test_memory_trigger_and_persistence(tmp_path: Path):
    fact = extract_memory_trigger("Yaad rakhna mera naam Aarav hai")
    assert fact == "mera naam Aarav hai"

    fact2 = extract_memory_trigger("Hey Ultron, yaad rakhna ki kal 4 baje client meeting hai")
    assert fact2 == "kal 4 baje client meeting hai"

    mem_path = tmp_path / "memory.json"
    store = MemoryStore(path=mem_path)
    store.add_fact("mera naam Aarav hai")
    store.add_fact("mujhe coffee pasand hai")
    store.add_fact("kal 4 baje client meeting hai")

    reloaded = MemoryStore(path=mem_path)
    assert reloaded.data["profile"]["name"] == "Aarav"
    assert "coffee" in reloaded.data["profile"]["likes"]
    assert len(reloaded.data["upcoming_meetings"]) == 1

    # Delete a fact
    first_id = reloaded.data["facts"][0]["id"]
    assert reloaded.delete_fact(first_id) is True
    assert reloaded.delete_fact("does_not_exist") is False


def test_brain_yaad_rakhna_without_api_key(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    mem = MemoryStore(path=tmp_path / "memory.json")
    tasks = TasksManager(path=tmp_path / "tasks.nd")
    brain = UltronBrain(mem, tasks)
    res = brain.chat("Yaad rakhna mujhe dark roast pasand hai")
    assert res["memory_saved"] is not None
    assert "dark roast" in res["reply"].lower()


# ---------------------------------------------------------------------------
# 7. FastAPI Endpoints & PWA Shell
# ---------------------------------------------------------------------------
def test_fastapi_routes_and_pwa():
    client = TestClient(ultron_main.app)

    r_index = client.get("/")
    assert r_index.status_code == 200
    assert "ULTRON // ONLINE" in r_index.text

    r_manifest = client.get("/manifest.json")
    assert r_manifest.status_code == 200
    assert r_manifest.json()["short_name"] == "ULTRON"

    r_sw = client.get("/sw.js")
    assert r_sw.status_code == 200
    assert "ultron-hud-v2" in r_sw.text

    r_icon = client.get("/static/icons/icon-192.png")
    assert r_icon.status_code == 200
    assert r_icon.headers["content-type"] == "image/png"

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ONLINE"
    assert r_health.json()["tasks_file"] == "tasks.nd"

    r_settings = client.get("/api/settings")
    assert r_settings.status_code == 200
    # Ensure secret key is never exposed raw
    assert "GEMINI_API_KEY" not in r_settings.json()
    assert r_settings.json()["voice_name"] == "Kore"

    r_wa = client.post("/api/tools/whatsapp", json={"phone": "9876543210", "message": "Hello boss"})
    assert r_wa.status_code == 200
    assert r_wa.json()["url"].startswith("https://wa.me/919876543210")

    r_wake = client.post("/api/chat", json={"message": "Hey Ultron"})
    assert r_wake.status_code == 200
    assert r_wake.json()["reply"] == "Haan boss, boliye?"
