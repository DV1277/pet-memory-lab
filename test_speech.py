import base64
import io
import unittest
import wave
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import speech


def recording(seconds=0.25):
    output = io.BytesIO()
    with wave.open(output, 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b'\x01\x00' * int(16000 * seconds))
    return output.getvalue()


class Response(io.BytesIO):
    pass


class SpeechTests(unittest.TestCase):
    def test_decode_event_bounds_and_protocol(self):
        audio = recording()
        event = {'protocol': 1, 'type': 'transcribe', 'event_id': 'recording-1',
                 'audio': base64.b64encode(audio).decode()}
        self.assertEqual(speech.decode_audio_event(event), audio)
        for invalid in ({**event, 'protocol': True}, {**event, 'audio': '!invalid!'},
                        {**event, 'event_id': ''}, {**event, 'audio': 'A' * 2_700_000}):
            with self.subTest(event_id=invalid.get('event_id')):
                with self.assertRaises(ValueError):
                    speech.decode_audio_event(invalid)

    def test_pcm_decode_and_duration_limits(self):
        self.assertEqual(speech.decode_pcm(recording()), b'\x01\x00' * 4000)
        for seconds in (0.01, 33):
            with self.subTest(seconds=seconds):
                with self.assertRaises(ValueError):
                    speech.decode_pcm(recording(seconds))

    def test_scribe_request_and_editable_text(self):
        with patch('speech.urlopen', return_value=Response(b'{"text":"  My dog is named Luna.  "}')) as provider:
            text = speech.transcribe_audio(recording(), api_key='private-key')
        self.assertEqual(text, 'My dog is named Luna.')
        request = provider.call_args.args[0]
        self.assertEqual(request.get_header('Xi-api-key'), 'private-key')
        self.assertIn(b'scribe_v3', request.data)
        self.assertIn(b'pcm_s16le_16', request.data)
        self.assertNotIn(b'private-key', request.data)
        self.assertNotIn(b'language_code', request.data)
        self.assertEqual(provider.call_args.kwargs['timeout'], 20)

    def test_silent_recording_never_calls_provider(self):
        with patch('speech.decode_pcm', return_value=b'\x00' * 32000), patch('speech.urlopen') as provider:
            self.assertEqual(speech.transcribe_audio(recording(), api_key='private-key'), '')
        provider.assert_not_called()

    def test_missing_key_never_sends_audio(self):
        with patch('speech.urlopen') as provider:
            with self.assertRaises(speech.TranscriptionError):
                speech.transcribe_audio(recording())
        provider.assert_not_called()

    def test_safe_provider_errors(self):
        for error in (HTTPError('url', 403, 'private-key', {}, None),
                      HTTPError('url', 429, 'private-key', {}, None), URLError('private-key')):
            with self.subTest(error=type(error).__name__):
                with patch('speech.urlopen', side_effect=error):
                    with self.assertRaises(speech.TranscriptionError) as raised:
                        speech.transcribe_audio(recording(), api_key='private-key')
                self.assertNotIn('private-key', str(raised.exception))

    def test_invalid_empty_and_large_responses(self):
        for payload in (b'not-json', b'{}', b'[]', b'{"text":42}', b'x' * 256001):
            with patch('speech.urlopen', return_value=Response(payload)):
                with self.assertRaises(speech.TranscriptionError):
                    speech.transcribe_audio(recording(), api_key='private-key')
        with patch('speech.urlopen', return_value=Response(b'{"text":""}')):
            self.assertEqual(speech.transcribe_audio(recording(), api_key='private-key'), '')


if __name__ == '__main__':
    unittest.main()
