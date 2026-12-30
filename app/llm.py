"""The only file that talks to Groq: speech to text, chat that returns JSON, and text to speech."""
import json
import os

import httpx

BASE = "https://api.groq.com/openai/v1"


class LLMError(Exception):
    """A failure with a message that is safe to show the user."""


def _post(path: str, **kwargs) -> httpx.Response:
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise LLMError("GROQ_API_KEY is not set. Add it to the .env file.")
    try:
        r = httpx.post(BASE + path, headers={"Authorization": f"Bearer {key}"}, timeout=40, **kwargs)
    except httpx.HTTPError as e:
        raise LLMError("Could not reach Groq. Check the internet connection.") from e
    if r.status_code == 429:
        raise LLMError("The free Groq limit was reached. Wait a minute and try again.")
    if r.status_code >= 400:
        print("Groq error", r.status_code, r.text[:500])  # details go to the terminal only
        raise LLMError(f"Groq returned an error ({r.status_code}).")
    return r


def transcribe(audio: bytes, filename: str, content_type: str) -> str:
    data = _post("/audio/transcriptions",
                 files={"file": (filename, audio, content_type)},
                 data={"model": os.getenv("STT_MODEL", "whisper-large-v3-turbo"), "temperature": "0",
                       # The prompt nudges spelling of technical words in mixed Hindi-English speech.
                       "prompt": "Placement interview: DSA, DBMS, OOP, SQL, linked list, normalization, HR round."}).json()
    return data.get("text", "").strip()


def chat_json(system: str, messages: list[dict]) -> dict:
    data = _post("/chat/completions", json={
        "model": os.getenv("CHAT_MODEL", "openai/gpt-oss-120b"),
        "messages": [{"role": "system", "content": system}, *messages],
        "response_format": {"type": "json_object"},
        "temperature": 0.4,
    }).json()
    try:
        result = json.loads(data["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError, ValueError) as e:
        raise LLMError("The model gave an unreadable answer. Please try again.") from e
    if not isinstance(result, dict):
        raise LLMError("The model gave an unreadable answer. Please try again.")
    return result


def speak(text: str) -> bytes:
    """English only, 200 characters at most. The browser's own voice covers everything else."""
    return _post("/audio/speech", json={
        "model": os.getenv("TTS_MODEL", "canopylabs/orpheus-v1-english"),
        "voice": os.getenv("TTS_VOICE", "austin"),
        "input": text, "response_format": "wav"}).content
