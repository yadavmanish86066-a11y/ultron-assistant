# ⚡ ULTRON — Tumhara Personal AI Voice Assistant

Jarvis jaisa, par Hinglish mein aur zyada smart!  
**ULTRON** ek mobile-first **PWA (Progressive Web App)** hai jise tum Android ya iPhone par app ki tarah install kar sakte ho.

---

## ✨ Features

1. **Tasks (`tasks.nd`)**: Startup par `tasks.nd` padhta hai aur UI se add/tick/edit bhi kar sakte ho.
2. **Voice (STT + Gemini TTS)**: Push-to-talk mic button + Gemini Text-to-Speech (`VOICE_NAME=Kore`, configurable).
3. **Gemini -3.5 Flash Brain**: Smart, witty Hinglish replies — tumhe hamesha `"boss"` bulata hai!
4. **Wake Word (`"Hey Ultron"`)**: Toggle ON karo, phir `"Hey Ultron"` bolo → reply: *"Haan boss, boliye?"*
5. **Smart Tools (Function Calling)**:
   - 📧 **Gmail**: Latest emails padhna, summarise karna, reply draft banana (Google Auth)
   - 📅 **Google Calendar**: Aaj ki meetings dekhna aur nayi meeting add karna
   - 📺 **YouTube**: Channel stats (subscribers, views, videos) via YouTube Data API
   - 💬 **WhatsApp**: Prefilled message ke saath direct `wa.me` link button
   - 📈 **Stocks**: Live price aur day change (`AAPL`, `NVDA`, `RELIANCE.NS`, `TCS.NS`, etc.)
   - ☀️ **Morning Briefing**: Weather + Meetings + Emails + Stocks + Top Tasks ek hi spoken summary mein
6. **Memory (`memory.json`)**: `"Yaad rakhna..."` bolo aur ULTRON tumhara naam, likes, aur meetings hamesha yaad rakhega!

---

## 🔑 Step 1: Free Gemini API Key lo (Google AI Studio)

1. Browser mein kholo: **[https://aistudio.google.com/apikey](https://aistudio.google.com/apikey)**
2. Apne Google account se sign in karo.
3. **"Create API key"** par click karo.
4. Generated key copy kar lo (kabhi kisi code file mein hardcode mat karna!).

---

## ⚙️ Step 2: `.env` File Setup karo

1. `.env.example` ko copy karke `.env` banao:
   ```bash
   cp .env.example .env
   ```
2. `.env` kholo aur apni key daalo:
   ```env
   GEMINI_API_KEY=AQ.Ab8RN6J6iPeP0FAvqQIGzt88PBuzghB07QCHiPnRD34uAo0V4Q
   VOICE_NAME=Kore
   DEFAULT_CITY=Ganga Ganj 
   DEFAULT_STOCKS=RELIANCE.NS,TCS.NS,AAPL
   ```
   *(Optional)* YouTube stats ke liye `YOUTUBE_API_KEY` aur `YOUTUBE_CHANNEL_ID` bhi daal sakte ho.  
   *(Optional)* Ye sab tum app ke **Settings (⚙️)** panel se bhi update kar sakte ho!

### Optional: Gmail & Google Calendar Connect (OAuth)
1. [Google Cloud Console](https://console.cloud.google.com/) mein ek project banao.
2. **Gmail API** aur **Google Calendar API** enable karo.
3. **APIs & Services → Credentials → Create Credentials → OAuth Client ID (Web Application)** banao.
4. Authorized Redirect URI mein add karo: `http://localhost:8000/api/auth/google/callback` (aur deploy karne ke baad apna live Render/Railway URL bhi).
5. JSON download karke `ultron/` folder mein **`credentials.json`** naam se rakho.
6. App kholo → **Settings → Connect Google Account** click karo!

---

## 🚀 Step 3: Local par Run karo (Sirf 1 Command!)

Dependencies install karo (pehli baar):
```bash
pip install -r requirements.txt
```

Ab bas ek command chalao:
```bash
python main.py
```

Browser mein kholo: **[http://localhost:8000](http://localhost:8000)**  
*(Phone par same Wi-Fi se open karne ke liye apne computer ka local IP use karo — ya neeche free cloud deploy kar lo!)*

> **Note:** Voice mic aur wake word ke liye modern Chrome/Edge/Safari use karo. Cloud HTTPS URL par phone mic sabse best kaam karta hai.

---

## ☁️ Step 4: Free Deploy karo (Render ya Railway)

### Option A: Render (Free & Easiest)
1. Is `ultron/` folder ko ek **GitHub repo** par push karo (`.env` aur `credentials.json` auto-ignore hain `.gitignore` mein).
2. [render.com](https://render.com) par jao aur GitHub se login karo.
3. **New → Web Service** (ya **Blueprint**, kyunki `render.yaml` pehle se ready hai!).
4. Settings check karo:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `python main.py`
   - **Instance Type:** `Free`
5. **Environment Variables** mein add karo:
   - `GEMINI_API_KEY` = tumhari Google AI Studio key
   - `VOICE_NAME` = `Kore` (ya `Puck`, `Charon`, `Fenrir`, `Aoede`, `Zephyr`)
   - `DEFAULT_CITY` = `Mumbai` (ya apna shehar)
   - `DEFAULT_STOCKS` = `RELIANCE.NS,TCS.NS,AAPL`
6. **Deploy** dabao! 2 minute mein tumhara live HTTPS link mil jayega: `https://ultron-xxxx.onrender.com`

### Option B: Railway
1. [railway.app](https://railway.app) par GitHub repo connect karo (`railway.json` & `Procfile` ready hain).
2. **Variables** tab mein `GEMINI_API_KEY`, `VOICE_NAME`, `DEFAULT_CITY`, `DEFAULT_STOCKS` add karo.
3. Railway automatically deploy karke HTTPS URL de dega.

---

## 📱 Step 5: Phone par App ki tarah Install karo (PWA)

Deploy hone ke baad apne live **HTTPS** URL ko phone par kholo:

- **Android (Chrome):** URL kholo → top-right **⋮ (3 dots)** → **"Install app"** / **"Add to Home screen"** (ya Settings drawer mein **Install App** button dabao).
- **iPhone (Safari):** URL kholo → neeche **Share** icon dabao → **"Add to Home Screen"** → **Add**.

Ab home screen par glowing blue **ULTRON** icon aa jayega — full-screen futuristic HUD app, bilkul native jaisa!

---

## 🧪 Tests Chalane ke Liye

```bash
pytest -v
```
