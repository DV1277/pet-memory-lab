"""Boundary checks for browser events before they can invoke the memory backend."""

import unittest

from ui_events import remember_event_id, validate_submit_event


def event(**overrides):
    value = {
        "protocol": 1,
        "type": "submit",
        "event_id": "event-1",
        "source": "text",
        "text": "When do I walk my dog?",
    }
    value.update(overrides)
    return value


class SubmitEventTests(unittest.TestCase):
    def test_text_and_reviewed_speech_share_the_same_submit_path(self):
        for source in ("text", "speech"):
            with self.subTest(source=source):
                accepted = validate_submit_event(event(source=source, text="  Hello Pip!  "))
                self.assertIsNotNone(accepted)
                self.assertEqual(accepted["text"], "Hello Pip!")
                self.assertEqual(accepted["source"], source)
                self.assertEqual(accepted["event_id"], "event-1")

    def test_replayed_event_cannot_submit_a_second_turn(self):
        handled = remember_event_id("event-1", [])
        self.assertIsNone(validate_submit_event(event(), handled_ids=handled))
        self.assertIsNotNone(validate_submit_event(event(event_id="event-2"), handled_ids=handled))

    def test_busy_backend_rejects_new_input(self):
        self.assertIsNone(validate_submit_event(event(), busy=True))

    def test_browser_local_actions_cannot_invoke_backend(self):
        for action in ("listen", "speak", "stop", "pet", "draft", "navigate"):
            with self.subTest(action=action):
                self.assertIsNone(validate_submit_event(event(type=action)))

    def test_missing_or_malformed_event_is_rejected(self):
        for value in (None, "submit", 1, [], {}, {"protocol": 1}, False):
            with self.subTest(value=value):
                self.assertIsNone(validate_submit_event(value))
        for field in event():
            value = event()
            del value[field]
            with self.subTest(missing=field):
                self.assertIsNone(validate_submit_event(value))

    def test_invalid_field_types_are_not_coerced(self):
        bad_fields = (
            {"protocol": True}, {"protocol": "1"}, {"protocol": 2},
            {"event_id": 123}, {"event_id": None},
            {"text": ["hello"]}, {"text": 42}, {"text": None},
            {"source": None}, {"source": "microphone"}, {"source": []},
            {"source": {}}, {"type": None},
        )
        for fields in bad_fields:
            with self.subTest(fields=fields):
                self.assertIsNone(validate_submit_event(event(**fields)))

    def test_empty_and_overlong_payloads_are_rejected(self):
        for fields in ({"text": ""}, {"text": " \n\t "}, {"event_id": ""},
                       {"event_id": "   "}, {"text": "x" * 4001},
                       {"event_id": "e" * 129}):
            with self.subTest(field=next(iter(fields))):
                self.assertIsNone(validate_submit_event(event(**fields)))
        self.assertIsNotNone(validate_submit_event(event(text="x" * 4000, event_id="e" * 128)))

    def test_history_is_bounded_and_does_not_mutate_the_input(self):
        prior = ["a", "b", "c"]
        updated = remember_event_id("d", prior, limit=3)
        self.assertEqual(updated, ["b", "c", "d"])
        self.assertEqual(prior, ["a", "b", "c"])
        self.assertEqual(len(remember_event_id("d", updated, limit=3)), 3)


if __name__ == "__main__":
    unittest.main()
