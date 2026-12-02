"""Bounded, local transcription for the pet console's recorded audio."""
import base64
import io
from functools import lru_cache
from pathlib import Path

MODEL_PATH = Path(__file__).parent / 'models' / 'whisper-base.en'
MAX_AUDIO_BYTES = 2_000_000


def decode_audio_event(event):
    if not isinstance(event, dict) or type(event.get('protocol')) is not int or event['protocol'] != 1:
        raise ValueError('Invalid audio event')
    if event.get('type') != 'transcribe':
        raise ValueError('Invalid audio event')
    event_id = event.get('event_id')
    payload = event.get('audio')
    if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 128:
        raise ValueError('Invalid audio ID')
    if not isinstance(payload, str) or len(payload) > 4 * ((MAX_AUDIO_BYTES + 2) // 3):
        raise ValueError('Recording is too large. Record up to 30 seconds.')
    data = base64.b64decode(payload, validate=True)
    if not data or len(data) > MAX_AUDIO_BYTES:
        raise ValueError('Empty or oversized recording')
    return data


@lru_cache(maxsize=1)
def speech_model():
    from faster_whisper import WhisperModel
    return WhisperModel(str(MODEL_PATH), device='cpu', compute_type='int8', local_files_only=True)


def transcribe_audio(data):
    from faster_whisper.audio import decode_audio
    audio = decode_audio(io.BytesIO(data), sampling_rate=16000)
    if len(audio) > 32 * 16000:
        raise ValueError('Please record no more than 30 seconds.')
    segments, _ = speech_model().transcribe(audio, language='en', beam_size=3, vad_filter=True,
                                           condition_on_previous_text=False)
    return ' '.join(segment.text.strip() for segment in segments).strip()[:4000]
