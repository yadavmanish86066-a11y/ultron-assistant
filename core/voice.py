"""Gemini Text-to-Speech (TTS) and Speech-to-Text (STT) fallback engine."""

from __future__ import annotations

import base64
import io
import re
import wave
from typing import Optional, Tuple

from google import genai
from google.genai import types

from config import get_gemini_api_key, get_gemini_model, get_tts_model, get_voice_name


def pcm_to_wav(pcm_bytes: bytes, sample_rate: int = 24000, channels: int = 1, sample_width: int = 2) -> bytes:
    """Wrap raw linear PCM audio bytes in a standard RIFF WAV container."""
    if len(pcm_bytes) >= 12 and pcm_bytes[:4] == b"RIFF" and pcm_bytes[8:12] == b"WAVE":
        return pcm_bytes
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def _parse_sample_rate(mime_type: str, default: int = 24000) -> int:
    match = re.search(r"rate=(\d+)", mime_type or "")
    if match:
        try:
            return int(match.group(1))
        except ValueError:
            pass
    return default


def synthesize_speech(text: str, voice_name: Optional[str] = None) -> Tuple[bytes, str]:
    """Generate spoken audio using Gemini TTS and return (audio_bytes, mime_type).

    Uses VOICE_NAME from env (default 'Kore'). Returns WAV audio ready for HTML5 Audio.
    """
    api_key = get_gemini_api_key()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY missing. Set it in .env or Settings panel.")

    clean_text = re.sub(r"https?://\S+", "", text).strip()
    clean_text = re.sub(r"[*_`#]+", "", clean_text).strip()
    if not clean_text:
        raise ValueError("Nothing to speak.")

    selected_voice = (voice_name or get_voice_name() or "Kore").strip()
    tts_model = get_tts_model()

    client = genai.Client(api_key=api_key)
    prompt = f"Speak naturally in a smart, witty, friendly Hinglish assistant tone:\n{clean_text}"

    # Try configured TTS model first, then safe fallback model names if unavailable.
    candidate_models = [tts_model]
    for fallback in ("gemini-2.5-flash-preview-tts", "gemini-2.5-flash-tts"):
        if fallback not in candidate_models:
            candidate_models.append(fallback)

    last_err: Optional[Exception] = None
    for model_name in candidate_models:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                voice_name=selected_voice
                            )
                        )
                    ),
                ),
            )
            audio_part = None
            for cand in response.candidates or []:
                content = getattr(cand, "content", None)
                if not content:
                    continue
                for part in content.parts or []:
                    inline = getattr(part, "inline_data", None)
                    if inline and inline.data:
                        audio_part = inline
                        break
                if audio_part:
                    break

            if not audio_part:
                raise RuntimeError(f"No audio returned by {model_name}")

            raw_data = audio_part.data
            if isinstance(raw_data, str):
                raw_bytes = base64.b64decode(raw_data)
            else:
                raw_bytes = bytes(raw_data)

            mime_type = getattr(audio_part, "mime_type", "") or "audio/L16;rate=24000"
            if "wav" in mime_type.lower() or (len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF"):
                return raw_bytes, "audio/wav"
            if "mp3" in mime_type.lower() or "mpeg" in mime_type.lower():
                return raw_bytes, "audio/mpeg"
            if "ogg" in mime_type.lower():
                return raw_bytes, "audio/ogg"

            sr = _parse_sample_rate(mime_type, default=24000)
            wav_bytes = pcm_to_wav(raw_bytes, sample_rate=sr, channels=1, sample_width=2)
            return wav_bytes, "audio/wav"
        except Exception as exc:
            last_err = exc
            continue

    raise RuntimeError(f"Gemini TTS failed: {last_err}")


def transcribe_audio(audio_bytes: bytes, mime_type: str = "audio/webm") -> str:
    """Fallback Speech-to-Text using Gemini multimodal audio understanding."""
    api_key = get_gemini_api_key()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY missing. Set it in .env or Settings panel.")
    if not audio_bytes:
        raise ValueError("Empty audio data received.")

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=get_gemini_model(),
        contents=[
            types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
            (
                "Transcribe this voice message accurately. The speaker may use Hinglish "
                "(Hindi + English mix). Return ONLY the transcribed text in Latin script "
                "or English/Hindi words without commentary."
            ),
        ],
    )
    return (response.text or "").strip()
