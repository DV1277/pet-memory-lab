"""Server-side ElevenLabs speech with a bounded in-memory audio cache."""

from dataclasses import dataclass, field
from functools import lru_cache
import json
import os
import re
import ssl
import certifi
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_VOICE = "cgSgspJ2msm6clMCkdW9"  # Jessica — Playful, Bright, Warm
MAX_AUDIO_BYTES = 2_000_000


class SpeechError(Exception):
    """A safe, user-facing speech error without credentials or provider bodies."""


@dataclass(frozen=True)
class SpeechConfig:
    api_key: str = field(repr=False)
    voice_id: str = DEFAULT_VOICE
    model_id: str = "eleven_flash_v2_5"


def speech_config(secrets=None):
    secrets = secrets or {}
    def setting(name, default=""):
        return str(os.environ.get(name) or secrets.get(name) or default).strip()
    return SpeechConfig(
        api_key=setting("ELEVENLABS_API_KEY"),
        voice_id=setting("ELEVENLABS_VOICE_ID", DEFAULT_VOICE),
        model_id=setting("ELEVENLABS_MODEL_ID", "eleven_flash_v2_5"),
    )


@lru_cache(maxsize=32)
def synthesize(text, config):
    """Generate MP3 only for an explicit playback request; cache successful clips."""
    if not config.api_key:
        raise SpeechError("ElevenLabs is not configured. Using the browser voice.")
    if not isinstance(text, str) or not text.strip() or len(text) > 4000:
        raise SpeechError("This reply cannot be spoken. You can still read it.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", config.voice_id):
        raise SpeechError("Check the configured ElevenLabs voice ID.")
    request = Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{config.voice_id}?output_format=mp3_44100_128",
        data=json.dumps({
            "text": text.strip(),
            "model_id": config.model_id,
            "voice_settings": {
                "stability": 0.4,
                "similarity_boost": 0.75,
                "style": 0.0,
                "use_speaker_boost": True,
                "speed": 1.02,
            },
        }).encode(),
        headers={"xi-api-key": config.api_key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=15, context=ssl.create_default_context(cafile=certifi.where())) as response:
            if not response.headers.get("Content-Type", "").lower().startswith("audio/"):
                raise SpeechError("ElevenLabs did not return audio. Using the browser voice.")
            data = response.read(MAX_AUDIO_BYTES + 1)
    except HTTPError as exc:
        messages = {
            401: "Check the ElevenLabs API key and its permissions.",
            403: "This key or voice does not allow speech generation.",
            404: "The selected ElevenLabs voice is unavailable. Check its voice ID.",
            429: "ElevenLabs is busy or the account's speech allowance is exhausted.",
        }
        raise SpeechError(messages.get(exc.code, "ElevenLabs could not generate this reply.")) from None
    except (URLError, TimeoutError, OSError):
        raise SpeechError("ElevenLabs could not connect in time. Using the browser voice.") from None
    if not data or len(data) > MAX_AUDIO_BYTES:
        raise SpeechError("The audio reply was empty or too large. Using the browser voice.")
    return data


def validate_speech_event(event, reply, handled_ids=(), busy=False):
    """Only speak the server's current reply; never trust browser-supplied text."""
    if busy or not isinstance(event, dict) or not isinstance(reply, dict):
        return None
    if type(event.get("protocol")) is not int or event["protocol"] != 1 or event.get("type") != "speak":
        return None
    event_id = event.get("event_id")
    if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 128 or event_id in handled_ids:
        return None
    if type(event.get("reply_id")) is not int or event["reply_id"] != reply.get("id"):
        return None
    text = reply.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 4000:
        return None
    return {"event_id": event_id, "reply_id": reply["id"], "text": text}
