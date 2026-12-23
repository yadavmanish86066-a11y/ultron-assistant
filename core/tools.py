"""Function-calling tools for ULTRON: Gmail, Calendar, YouTube, WhatsApp, Stocks, Weather, Briefing."""

from __future__ import annotations

import base64
import re
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import quote

import httpx

from config import (
    get_default_city,
    get_default_stocks,
    get_google_credentials_path,
    get_google_token_path,
    get_youtube_api_key,
    get_youtube_channel_id,
)
from core.memory import MemoryStore
from core.tasks import TasksManager

GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/calendar",
]

WEATHER_CODES = {
    0: "clear sky",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "foggy",
    48: "depositing rime fog",
    51: "light drizzle",
    53: "drizzle",
    55: "dense drizzle",
    61: "light rain",
    63: "moderate rain",
    65: "heavy rain",
    71: "light snow",
    80: "rain showers",
    81: "moderate showers",
    82: "violent showers",
    95: "thunderstorm",
}


# ---------------------------------------------------------------------------
# Google OAuth helper (Gmail + Calendar)
# ---------------------------------------------------------------------------
def get_google_auth_status() -> Dict[str, Any]:
    creds_path = get_google_credentials_path()
    token_path = get_google_token_path()
    return {
        "credentials_file_exists": creds_path.exists(),
        "token_file_exists": token_path.exists(),
        "connected": token_path.exists(),
        "scopes": GOOGLE_SCOPES,
    }


def _load_google_creds():
    token_path = get_google_token_path()
    if not token_path.exists():
        return None
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = Credentials.from_authorized_user_file(str(token_path), GOOGLE_SCOPES)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_path.write_text(creds.to_json(), encoding="utf-8")
    return creds if creds and creds.valid else None


def start_google_oauth_url(redirect_uri: str) -> Dict[str, Any]:
    creds_path = get_google_credentials_path()
    if not creds_path.exists():
        return {
            "ok": False,
            "error": (
                "credentials.json nahi mila boss. Google Cloud Console se OAuth Client ID "
                "(Web/Desktop) download karke project folder me credentials.json naam se save karo."
            ),
        }
    from google_auth_oauthlib.flow import Flow

    flow = Flow.from_client_secrets_file(
        str(creds_path), scopes=GOOGLE_SCOPES, redirect_uri=redirect_uri
    )
    auth_url, state = flow.authorization_url(
        access_type="offline", include_granted_scopes="true", prompt="consent"
    )
    return {"ok": True, "auth_url": auth_url, "state": state}


def finish_google_oauth(redirect_uri: str, authorization_response: str) -> Dict[str, Any]:
    creds_path = get_google_credentials_path()
    if not creds_path.exists():
        raise FileNotFoundError("credentials.json missing")
    from google_auth_oauthlib.flow import Flow

    flow = Flow.from_client_secrets_file(
        str(creds_path), scopes=GOOGLE_SCOPES, redirect_uri=redirect_uri
    )
    flow.fetch_token(authorization_response=authorization_response)
    creds = flow.credentials
    token_path = get_google_token_path()
    token_path.write_text(creds.to_json(), encoding="utf-8")
    return {"ok": True, "connected": True}


# ---------------------------------------------------------------------------
# Pure utility helpers
# ---------------------------------------------------------------------------
def build_whatsapp_link(phone: str, message: str) -> Dict[str, Any]:
    """Generate a wa.me link with prefilled URL-encoded message."""
    digits = re.sub(r"\D", "", phone or "")
    # If user passed a 10-digit Indian number without country code, prefix 91
    if len(digits) == 10:
        digits = "91" + digits
    encoded = quote(message.strip())
    url = f"https://wa.me/{digits}?text={encoded}" if digits else f"https://wa.me/?text={encoded}"
    return {
        "ok": True,
        "phone": digits,
        "message": message.strip(),
        "url": url,
    }


def fetch_stock_quote(ticker: str) -> Dict[str, Any]:
    """Fetch latest price and day change for a stock ticker via yfinance."""
    symbol = ticker.strip().upper()
    if not symbol:
        return {"ok": False, "error": "Ticker symbol empty hai."}
    try:
        import yfinance as yf

        tk = yf.Ticker(symbol)
        hist = tk.history(period="5d")
        if hist is None or hist.empty:
            return {"ok": False, "ticker": symbol, "error": f"{symbol} ka data nahi mila."}

        closes = hist["Close"].dropna()
        if len(closes) == 0:
            return {"ok": False, "ticker": symbol, "error": f"{symbol} ka price unavailable hai."}

        last_price = float(closes.iloc[-1])
        prev_close = float(closes.iloc[-2]) if len(closes) >= 2 else float(hist["Open"].iloc[-1])
        change = last_price - prev_close
        change_pct = (change / prev_close * 100.0) if prev_close else 0.0

        currency = "INR" if symbol.endswith((".NS", ".BO")) else "USD"
        try:
            fast = tk.fast_info
            if fast and fast.get("currency"):
                currency = str(fast.get("currency"))
        except Exception:
            pass

        return {
            "ok": True,
            "ticker": symbol,
            "price": round(last_price, 2),
            "previous_close": round(prev_close, 2),
            "change": round(change, 2),
            "change_percent": round(change_pct, 2),
            "currency": currency,
        }
    except Exception as exc:
        return {"ok": False, "ticker": symbol, "error": str(exc)}


def fetch_weather(city: Optional[str] = None) -> Dict[str, Any]:
    """Fetch live current weather via Open-Meteo (free, no API key required)."""
    target_city = (city or get_default_city() or "Mumbai").strip()
    try:
        with httpx.Client(timeout=8.0) as client:
            geo = client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": target_city, "count": 1, "language": "en", "format": "json"},
            )
            geo.raise_for_status()
            results = geo.json().get("results") or []
            if not results:
                return {"ok": False, "city": target_city, "error": f"{target_city} nahi mila."}

            place = results[0]
            lat, lon = place["latitude"], place["longitude"]
            resolved_name = place.get("name", target_city)

            wx = client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
                    "daily": "temperature_2m_max,temperature_2m_min",
                    "timezone": "auto",
                    "forecast_days": 1,
                },
            )
            wx.raise_for_status()
            data = wx.json()
            curr = data.get("current", {})
            daily = data.get("daily", {})
            code = int(curr.get("weather_code", 0))
            return {
                "ok": True,
                "city": resolved_name,
                "temperature_c": curr.get("temperature_2m"),
                "humidity": curr.get("relative_humidity_2m"),
                "wind_kmh": curr.get("wind_speed_10m"),
                "condition": WEATHER_CODES.get(code, "variable weather"),
                "max_c": (daily.get("temperature_2m_max") or [None])[0],
                "min_c": (daily.get("temperature_2m_min") or [None])[0],
            }
    except Exception as exc:
        return {"ok": False, "city": target_city, "error": str(exc)}


def fetch_youtube_stats(channel_id: Optional[str] = None) -> Dict[str, Any]:
    """Fetch channel statistics via YouTube Data API v3."""
    api_key = get_youtube_api_key()
    cid = (channel_id or get_youtube_channel_id()).strip()
    if not api_key:
        return {
            "ok": False,
            "setup_needed": True,
            "error": "YOUTUBE_API_KEY set nahi hai. .env ya Settings panel me add karo boss.",
        }
    if not cid:
        return {
            "ok": False,
            "setup_needed": True,
            "error": "YOUTUBE_CHANNEL_ID set nahi hai. .env ya Settings panel me add karo boss.",
        }
    try:
        params: Dict[str, str] = {"part": "snippet,statistics", "key": api_key}
        if cid.startswith("@"):
            params["forHandle"] = cid
        else:
            params["id"] = cid
        with httpx.Client(timeout=8.0) as client:
            resp = client.get("https://www.googleapis.com/youtube/v3/channels", params=params)
            resp.raise_for_status()
            items = resp.json().get("items") or []
            if not items:
                return {"ok": False, "error": f"Channel '{cid}' nahi mila."}
            ch = items[0]
            stats = ch.get("statistics", {})
            snippet = ch.get("snippet", {})
            return {
                "ok": True,
                "channel_id": ch.get("id"),
                "title": snippet.get("title"),
                "subscribers": int(stats.get("subscriberCount", 0)),
                "views": int(stats.get("viewCount", 0)),
                "videos": int(stats.get("videoCount", 0)),
            }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def gmail_list_latest(max_results: int = 5) -> Dict[str, Any]:
    creds = _load_google_creds()
    if not creds:
        return {
            "ok": False,
            "setup_needed": True,
            "error": "Gmail connected nahi hai. Settings -> Google Auth se connect karo boss (credentials.json required).",
        }
    try:
        from googleapiclient.discovery import build

        service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        res = service.users().messages().list(userId="me", maxResults=max(1, min(max_results, 10))).execute()
        messages = res.get("messages", [])
        emails: List[Dict[str, str]] = []
        for msg in messages:
            detail = service.users().messages().get(
                userId="me",
                id=msg["id"],
                format="metadata",
                metadataHeaders=["From", "Subject", "Date"],
            ).execute()
            headers = {h["name"]: h["value"] for h in detail.get("payload", {}).get("headers", [])}
            emails.append(
                {
                    "id": msg["id"],
                    "from": headers.get("From", "Unknown"),
                    "subject": headers.get("Subject", "(No Subject)"),
                    "date": headers.get("Date", ""),
                    "snippet": detail.get("snippet", ""),
                }
            )
        return {"ok": True, "count": len(emails), "emails": emails}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def gmail_create_draft(to_email: str, subject: str, body: str) -> Dict[str, Any]:
    creds = _load_google_creds()
    if not creds:
        return {
            "ok": False,
            "setup_needed": True,
            "error": "Gmail connected nahi hai. Pehle Google Auth connect karo boss.",
        }
    try:
        from googleapiclient.discovery import build

        service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        msg = EmailMessage()
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)
        encoded = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
        draft = (
            service.users()
            .drafts()
            .create(userId="me", body={"message": {"raw": encoded}})
            .execute()
        )
        return {
            "ok": True,
            "draft_id": draft.get("id"),
            "to": to_email,
            "subject": subject,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def calendar_list_today() -> Dict[str, Any]:
    creds = _load_google_creds()
    if not creds:
        return {
            "ok": False,
            "setup_needed": True,
            "error": "Google Calendar connected nahi hai. Settings -> Google Auth se connect karo boss.",
        }
    try:
        from googleapiclient.discovery import build

        service = build("calendar", "v3", credentials=creds, cache_discovery=False)
        now = datetime.now(timezone.utc)
        start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        end_of_day = (now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).isoformat()
        events_result = (
            service.events()
            .list(
                calendarId="primary",
                timeMin=start_of_day,
                timeMax=end_of_day,
                singleEvents=True,
                orderBy="startTime",
                maxResults=15,
            )
            .execute()
        )
        events = []
        for ev in events_result.get("items", []):
            events.append(
                {
                    "id": ev.get("id"),
                    "title": ev.get("summary", "Untitled"),
                    "start": ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date"),
                    "end": ev.get("end", {}).get("dateTime") or ev.get("end", {}).get("date"),
                    "location": ev.get("location", ""),
                }
            )
        return {"ok": True, "count": len(events), "events": events}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def calendar_create_event(
    title: str, start_iso: str, duration_minutes: int = 30, description: str = ""
) -> Dict[str, Any]:
    creds = _load_google_creds()
    if not creds:
        return {
            "ok": False,
            "setup_needed": True,
            "error": "Google Calendar connected nahi hai. Pehle Google Auth connect karo boss.",
        }
    try:
        from googleapiclient.discovery import build

        service = build("calendar", "v3", credentials=creds, cache_discovery=False)
        start_dt = datetime.fromisoformat(start_iso.replace("Z", "+00:00"))
        if start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)
        end_dt = start_dt + timedelta(minutes=max(5, int(duration_minutes)))
        body = {
            "summary": title,
            "description": description,
            "start": {"dateTime": start_dt.isoformat()},
            "end": {"dateTime": end_dt.isoformat()},
        }
        created = service.events().insert(calendarId="primary", body=body).execute()
        return {
            "ok": True,
            "event_id": created.get("id"),
            "title": created.get("summary"),
            "start": created.get("start", {}).get("dateTime"),
            "link": created.get("htmlLink"),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def build_morning_briefing_data(
    memory: MemoryStore,
    tasks: TasksManager,
    city: Optional[str] = None,
    stocks: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Aggregate weather, meetings, emails, stocks, and pending tasks for morning briefing."""
    profile = memory.data.get("profile", {}) if isinstance(memory.data, dict) else {}
    target_city = city or (profile.get("city") if isinstance(profile, dict) else None) or get_default_city()
    tickers = stocks or get_default_stocks()

    weather = fetch_weather(str(target_city))
    meetings = calendar_list_today()
    emails = gmail_list_latest(max_results=5)
    stock_quotes = [fetch_stock_quote(t) for t in tickers[:4]]
    task_data = tasks.get_all()
    pending_tasks = [t["text"] for t in task_data["items"] if not t["done"]][:5]  # type: ignore[index]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "city": target_city,
        "weather": weather,
        "meetings": meetings,
        "memory_meetings": memory.data.get("upcoming_meetings", []),
        "emails": emails,
        "stocks": stock_quotes,
        "pending_tasks": pending_tasks,
    }


# ---------------------------------------------------------------------------
# Toolset factory bound to MemoryStore, TasksManager, and per-turn event collector
# ---------------------------------------------------------------------------
def build_gemini_tools(
    memory: MemoryStore,
    tasks: TasksManager,
    tool_events: List[Dict[str, Any]],
    ui_actions: List[Dict[str, Any]],
) -> List[Callable[..., Dict[str, Any]]]:
    """Return Python callables with docstrings & type hints for Gemini automatic function calling."""

    def _log(name: str, args: Dict[str, Any], result: Dict[str, Any]) -> Dict[str, Any]:
        tool_events.append({"tool": name, "args": args, "ok": bool(result.get("ok", True))})
        return result

    def gmail_read_latest(max_results: int = 5) -> Dict[str, Any]:
        """Read the user's latest Gmail messages to summarise or check urgent emails.

        Args:
            max_results: Number of latest emails to fetch (1 to 10).
        """
        return _log("gmail_read_latest", {"max_results": max_results}, gmail_list_latest(max_results))

    def gmail_draft_reply(to_email: str, subject: str, body: str) -> Dict[str, Any]:
        """Create a draft email reply in Gmail (does not send immediately).

        Args:
            to_email: Recipient email address.
            subject: Email subject line (e.g. 'Re: Project Update').
            body: Plain-text email body.
        """
        res = gmail_create_draft(to_email, subject, body)
        return _log("gmail_draft_reply", {"to_email": to_email, "subject": subject}, res)

    def calendar_get_today() -> Dict[str, Any]:
        """Fetch today's meetings from Google Calendar."""
        return _log("calendar_get_today", {}, calendar_list_today())

    def calendar_add_meeting(
        title: str, start_iso: str, duration_minutes: int = 30, description: str = ""
    ) -> Dict[str, Any]:
        """Add a new meeting to Google Calendar and also note it in memory.json.

        Args:
            title: Title or topic of the meeting.
            start_iso: Start datetime in ISO-8601 format (e.g. '2026-12-23T15:00:00+05:30').
            duration_minutes: Length of meeting in minutes (default 30).
            description: Optional meeting notes.
        """
        memory.add_meeting(title, start_iso)
        res = calendar_create_event(title, start_iso, duration_minutes, description)
        return _log(
            "calendar_add_meeting",
            {"title": title, "start_iso": start_iso, "duration_minutes": duration_minutes},
            res,
        )

    def youtube_channel_stats(channel_id: str = "") -> Dict[str, Any]:
        """Get YouTube channel statistics (subscribers, views, video count) via YouTube Data API.

        Args:
            channel_id: Optional channel ID or @handle. Defaults to YOUTUBE_CHANNEL_ID from env.
        """
        return _log("youtube_channel_stats", {"channel_id": channel_id}, fetch_youtube_stats(channel_id))

    def whatsapp_open_chat(phone: str, message: str) -> Dict[str, Any]:
        """Generate a WhatsApp wa.me link to open a chat with a prefilled message.

        Args:
            phone: Phone number with or without country code (e.g. '9876543210' or '919876543210').
            message: Prefilled message text to send.
        """
        res = build_whatsapp_link(phone, message)
        ui_actions.append(
            {
                "type": "whatsapp",
                "label": f"Open WhatsApp ({res['phone'] or 'chat'})",
                "url": res["url"],
                "message": res["message"],
            }
        )
        return _log("whatsapp_open_chat", {"phone": phone}, res)

    def stock_price_change(ticker: str) -> Dict[str, Any]:
        """Get live stock price and day change for a ticker (e.g. AAPL, NVDA, RELIANCE.NS, TCS.NS).

        Args:
            ticker: Stock ticker symbol. Add .NS for NSE India stocks.
        """
        return _log("stock_price_change", {"ticker": ticker}, fetch_stock_quote(ticker))

    def get_weather(city: str = "") -> Dict[str, Any]:
        """Get current weather for a city using Open-Meteo.

        Args:
            city: City name. Defaults to user's saved city or DEFAULT_CITY.
        """
        return _log("get_weather", {"city": city}, fetch_weather(city))

    def morning_briefing(city: str = "") -> Dict[str, Any]:
        """Gather weather, today's meetings, latest emails, stocks, and tasks for a daily morning briefing.

        Args:
            city: Optional city override for weather.
        """
        res = build_morning_briefing_data(memory, tasks, city=city or None)
        return _log("morning_briefing", {"city": city}, {"ok": True, **res})

    def remember_fact(fact: str) -> Dict[str, Any]:
        """Save a personal fact, preference, name, or upcoming meeting into memory.json.

        Args:
            fact: Clear sentence describing what to remember about the user.
        """
        entry = memory.add_fact(fact)
        return _log("remember_fact", {"fact": fact}, {"ok": True, "memory": entry})

    def list_tasks() -> Dict[str, Any]:
        """Read the user's current tasks from tasks.nd."""
        data = tasks.get_all()
        return _log("list_tasks", {}, {"ok": True, "items": data["items"], "pending_count": data["pending_count"]})

    def add_task(text: str) -> Dict[str, Any]:
        """Add a new task to tasks.nd.

        Args:
            text: Short task description to append to tasks.nd.
        """
        item = tasks.add_task(text)
        return _log("add_task", {"text": text}, {"ok": True, "task": item})

    return [
        gmail_read_latest,
        gmail_draft_reply,
        calendar_get_today,
        calendar_add_meeting,
        youtube_channel_stats,
        whatsapp_open_chat,
        stock_price_change,
        get_weather,
        morning_briefing,
        remember_fact,
        list_tasks,
        add_task,
    ]
