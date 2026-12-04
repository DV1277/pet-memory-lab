"""Speech boundary, provider failure and credit-preserving cache checks."""

from io import BytesIO
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from tts import SpeechConfig, SpeechError, speech_config, synthesize, validate_speech_event


class AudioResponse(BytesIO):
    headers = {"Content-Type": "audio/mpeg"}


class SpeechTests(unittest.TestCase):
    def setUp(self):
        synthesize.cache_clear()
        self.config = SpeechConfig("test-secret", "test-voice")

    def test_key_is_not_in_config_repr(self):
        self.assertNotIn("test-secret", repr(self.config))

    def test_only_current_server_reply_can_be_requested_once(self):
        event = {"protocol": 1, "type": "speak", "event_id": "speech-1", "reply_id": 3, "text": "Injected text"}
        reply = {"id": 3, "text": "Actual reply"}
        self.assertEqual(validate_speech_event(event, reply)["text"], "Actual reply")
        self.assertIsNone(validate_speech_event(event, reply, ["speech-1"]))
        self.assertIsNone(validate_speech_event(event, reply, busy=True))
        self.assertIsNone(validate_speech_event(dict(event, reply_id=4), reply))
        self.assertIsNone(validate_speech_event(dict(event, reply_id=True), {"id": 1, "text": "Reply"}))
        self.assertIsNone(validate_speech_event(dict(event, protocol=True), reply))

    @patch("tts.urlopen")
    def test_playing_again_does_not_spend_credits_again(self, request):
        request.return_value = AudioResponse(b"mp3-data")
        self.assertEqual(synthesize("Hello Pip", self.config), b"mp3-data")
        self.assertEqual(synthesize("Hello Pip", self.config), b"mp3-data")
        self.assertEqual(request.call_count, 1)
        wire = request.call_args.args[0]
        self.assertEqual(wire.get_header("Xi-api-key"), "test-secret")
        self.assertNotIn(b"test-secret", wire.data)

    @patch("tts.urlopen")
    def test_missing_key_and_invalid_voice_never_make_requests(self, request):
        for config in (SpeechConfig(""), SpeechConfig("key", "../invalid")):
            with self.assertRaises(SpeechError):
                synthesize("Hello", config)
        request.assert_not_called()

    @patch("tts.urlopen")
    def test_timeout_and_provider_error_do_not_expose_provider_details(self, request):
        for error in (URLError("private details"), HTTPError("https://example", 401, "test-secret", {}, None)):
            request.side_effect = error
            with self.assertRaises(SpeechError) as caught:
                synthesize("Hello", self.config)
            self.assertNotIn("test-secret", str(caught.exception))
            self.assertNotIn("private details", str(caught.exception))

    @patch("tts.urlopen")
    def test_non_audio_or_oversized_response_is_rejected(self, request):
        bad = AudioResponse(b"not-audio")
        bad.headers = {"Content-Type": "application/json"}
        request.return_value = bad
        with self.assertRaises(SpeechError):
            synthesize("Hello", self.config)
        request.return_value = AudioResponse(b"x" * 2_000_001)
        with self.assertRaises(SpeechError):
            synthesize("Hello", self.config)


if __name__ == "__main__":
    unittest.main()
