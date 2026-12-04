"""Bounded, server-side ElevenLabs Scribe transcription for recorded audio."""
import base64
import io
import json
import ssl
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import certifi

MODEL_ID = 'scribe_v3'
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


class TranscriptionError(Exception):
    """Safe error message; never includes provider bodies or credentials."""


def decode_pcm(data):
    """Decode browser containers to mono 16kHz PCM without loading Whisper."""
    import av
    if not isinstance(data, bytes) or not data or len(data) > MAX_AUDIO_BYTES:
        raise ValueError('Empty or oversized recording')
    chunks = []
    samples = 0
    resampler = av.AudioResampler(format='s16', layout='mono', rate=16000)
    with av.open(io.BytesIO(data)) as container:
        for frame in container.decode(audio=0):
            for output in resampler.resample(frame):
                samples += output.samples
                if samples > 32 * 16000:
                    raise ValueError('Please record no more than 30 seconds.')
                chunks.append(output.to_ndarray().tobytes())
        for output in resampler.resample(None):
            samples += output.samples
            chunks.append(output.to_ndarray().tobytes())
    if samples > 32 * 16000:
        raise ValueError('Please record no more than 30 seconds.')
    if samples < 1600:
        raise ValueError('Record at least a moment of speech before stopping.')
    return b''.join(chunks)


def transcribe_audio(data, *, api_key=''):
    if not api_key:
        raise TranscriptionError('Voice input needs the ElevenLabs API key. You can still type.')
    pcm = decode_pcm(data)
    if not any(pcm):
        return ''
    boundary = uuid.uuid4().hex
    fields = {'model_id': MODEL_ID, 'file_format': 'pcm_s16le_16',
              'tag_audio_events': 'false', 'diarize': 'false',
              'timestamps_granularity': 'none'}
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in fields.items()
    ]
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="recording.pcm"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode()
        + pcm + f'\r\n--{boundary}--\r\n'.encode()
    )
    request = Request(
        'https://api.elevenlabs.io/v1/speech-to-text', data=b''.join(parts),
        headers={'xi-api-key': api_key, 'Content-Type': f'multipart/form-data; boundary={boundary}',
                 'Accept': 'application/json'}, method='POST',
    )
    try:
        with urlopen(request, timeout=20, context=ssl.create_default_context(cafile=certifi.where())) as response:
            payload = response.read(256_001)
        if len(payload) > 256_000:
            raise TranscriptionError('Transcription response was too large. Try a shorter recording.')
        result = json.loads(payload)
    except HTTPError as exc:
        messages = {
            401: 'Check the ElevenLabs API key and enable Speech to Text access.',
            403: 'Enable Speech to Text access for this ElevenLabs API key.',
            429: 'ElevenLabs is busy or the transcription allowance is exhausted. Try again shortly.',
        }
        raise TranscriptionError(messages.get(exc.code, 'ElevenLabs could not transcribe this recording. Try again.')) from None
    except (URLError, TimeoutError, OSError):
        raise TranscriptionError('Transcription could not connect in time. Check your internet or type your message.') from None
    except (ValueError, TypeError):
        raise TranscriptionError('ElevenLabs returned an invalid transcript. Try again.') from None
    text = result.get('text') if isinstance(result, dict) else None
    if not isinstance(text, str):
        raise TranscriptionError('ElevenLabs did not return a transcript. Try again.')
    return text.strip()[:4000]
