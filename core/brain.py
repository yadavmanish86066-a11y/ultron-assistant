"""ULTRON Gemini Brain — gemini-2.5-flash chat with Hinglish persona, memory, tasks, and tools."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types

from config import get_gemini_api_key, get_gemini_model
from core.memory import MemoryStore, extract_memory_trigger
from core.tasks import TasksManager
from core.tools import build_gemini_tools, build_morning_briefing_data

BASE_SYSTEM_PROMPT = "You are ULTRON, a smart, witty personal assistant. Call the user 'boss'. Keep answers short."

WAKE_PATTERNS = [
    re.compile(
        r"^\s*(?:hey|hi|ok|okay|hello|yo|arey|sun|हे|हाय|हेलो|अरे|ओके|सुन)?\s*(?:ultron|altron|electron|ultorn|अल्ट्रॉन)\s*[!?. ,]*$",
        re.IGNORECASE,
    ),
]


def is_wake_only(text: str) -> bool:
    """Return True if the utterance is only the wake phrase 'Hey Ultron'."""
    return any(p.match(text.strip()) for p in WAKE_PATTERNS)


def build_system_instruction(memory: MemoryStore, tasks: TasksManager) -> str:
    now_str = datetime.now().astimezone().strftime("%A, %d %B %Y, %I:%M %p %Z")
    mem_block = memory.format_for_prompt()
    tasks_block = tasks.format_for_prompt()

    return (
        f"{BASE_SYSTEM_PROMPT}\n"
        "Respond in natural, friendly Hinglish (Hindi + English mix in Latin script) — crisp, witty, and spoken-friendly.\n"
        "Avoid markdown tables, heavy formatting, or long essays because your reply will be read aloud by TTS.\n"
        "If a tool returns setup_needed=true, politely tell boss in one short line how to connect it in Settings.\n"
        "Whenever the user says 'yaad rakhna' or shares a personal detail/meeting to remember, call remember_fact.\n\n"
        f"Current local time: {now_str}\n\n"
        f"### USER MEMORY (memory.json)\n{mem_block}\n\n"
        f"### ACTIVE TASKS (tasks.nd)\n{tasks_block}\n"
    )


class UltronBrain:
    """Manages Gemini 2.5 Flash conversations with rolling history, memory, tasks, and tools."""

    def __init__(self, memory: MemoryStore, tasks: TasksManager) -> None:
        self.memory = memory
        self.tasks = tasks
        self.history: List[Dict[str, str]] = []

    def reset_history(self) -> None:
        self.history.clear()

    def _build_contents(self, user_message: str) -> List[types.Content]:
        contents: List[types.Content] = []
        # Keep last 12 turns for snappy, focused context
        for turn in self.history[-12:]:
            role = "user" if turn["role"] == "user" else "model"
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=turn["text"])]))
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))
        return contents

    def chat(self, message: str) -> Dict[str, Any]:
        clean = (message or "").strip()
        if not clean:
            return {
                "reply": "Haan boss, boliye? Kuch suna nahi maine.",
                "tools_used": [],
                "actions": [],
                "memory_saved": None,
            }

        # Instant wake-word reply
        if is_wake_only(clean):
            reply = "Haan boss, boliye?"
            return {
                "reply": reply,
                "tools_used": [],
                "actions": [],
                "memory_saved": None,
                "wake_reply": True,
            }

        # Reliable deterministic capture for "yaad rakhna..." phrases
        memory_saved: Optional[Dict[str, Any]] = None
        extracted = extract_memory_trigger(clean)
        if extracted:
            memory_saved = self.memory.add_fact(extracted)

        api_key = get_gemini_api_key()
        if not api_key:
            if memory_saved:
                reply = f"Done boss! Yaad rakh liya: '{memory_saved['text']}'. (Gemini key abhi .env me add karo for full AI chat!)"
            else:
                reply = (
                    "Boss, GEMINI_API_KEY abhi set nahi hai. "
                    "Settings panel ya .env file me apni free Google AI Studio key daalo, phir shuru karte hain!"
                )
            self.history.append({"role": "user", "text": clean})
            self.history.append({"role": "assistant", "text": reply})
            return {
                "reply": reply,
                "tools_used": ["remember_fact"] if memory_saved else [],
                "actions": [],
                "memory_saved": memory_saved,
                "demo_mode": True,
            }

        tool_events: List[Dict[str, Any]] = []
        ui_actions: List[Dict[str, Any]] = []
        tools = build_gemini_tools(self.memory, self.tasks, tool_events, ui_actions)

        client = genai.Client(api_key=api_key)
        config = types.GenerateContentConfig(
            system_instruction=build_system_instruction(self.memory, self.tasks),
            tools=tools,
            temperature=0.7,
        )

        # Using chats.create enables automatic function execution in google-genai SDK
        chat_session = client.chats.create(
            model=get_gemini_model(),
            config=config,
            history=[
                types.Content(
                    role="user" if t["role"] == "user" else "model",
                    parts=[types.Part.from_text(text=t["text"])],
                )
                for t in self.history[-12:]
            ],
        )

        prompt_text = clean
        if memory_saved:
            prompt_text = (
                f"{clean}\n[System note: Memory already saved to memory.json as '{memory_saved['text']}'. "
                "Confirm briefly and wittily to boss.]"
            )

        response = chat_session.send_message(prompt_text)
        reply_text = (response.text or "").strip() or "Ho gaya boss!"

        self.history.append({"role": "user", "text": clean})
        self.history.append({"role": "assistant", "text": reply_text})
        # Cap history
        if len(self.history) > 30:
            self.history = self.history[-30:]

        return {
            "reply": reply_text,
            "tools_used": tool_events,
            "actions": ui_actions,
            "memory_saved": memory_saved,
        }

    def generate_morning_briefing(self, city: Optional[str] = None) -> Dict[str, Any]:
        """Build a live morning briefing and summarise it in short spoken Hinglish."""
        data = build_morning_briefing_data(self.memory, self.tasks, city=city)
        api_key = get_gemini_api_key()

        if api_key:
            client = genai.Client(api_key=api_key)
            prompt = (
                "Give boss a crisp, energetic, friendly Hinglish morning briefing (3 to 5 short spoken sentences max) "
                "using this real-time JSON data. Mention weather, meetings, emails (or briefly note if Gmail/Calendar "
                "needs connecting), stock moves, and 1-2 top pending tasks from tasks.nd. No bullet points or markdown.\n\n"
                f"DATA: {data}"
            )
            resp = client.models.generate_content(
                model=get_gemini_model(),
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=build_system_instruction(self.memory, self.tasks),
                    temperature=0.6,
                ),
            )
            summary = (resp.text or "").strip()
        else:
            # Smart offline summary when Gemini key isn't configured yet
            parts = ["Good morning boss!"]
            wx = data.get("weather", {})
            if wx.get("ok"):
                parts.append(f"{wx['city']} mein aaj {wx['temperature_c']}°C aur {wx['condition']} hai.")
            mt = data.get("meetings", {})
            if mt.get("ok"):
                parts.append(f"Aaj aapki {mt['count']} meetings scheduled hain.")
            else:
                parts.append("Calendar connect karne ke baad meetings bhi bataunga.")
            em = data.get("emails", {})
            if em.get("ok"):
                parts.append(f"{em['count']} latest emails ready hain.")
            quotes = [q for q in data.get("stocks", []) if q.get("ok")]
            if quotes:
                q = quotes[0]
                sign = "+" if q["change_percent"] >= 0 else ""
                parts.append(f"{q['ticker']} chal raha hai {q['price']} ({sign}{q['change_percent']}%).")
            pending = data.get("pending_tasks", [])
            if pending:
                parts.append(f"Top task: {pending[0]}.")
            summary = " ".join(parts)

        return {"summary": summary, "data": data}
