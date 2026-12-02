import re
import unittest

from thread_ui import (
    CHIP_ASK,
    CHIP_CHANGE,
    CHIP_KEEP,
    CLARIFY_LINE,
    EMPTY_LINE,
    GemmaReplies,
    LOOKUP_FAILED_LINE,
    NOTHING_SAVED_LINE,
    UNSURE_LINE,
    chip_reply,
    handle_message,
)

_QUESTION_LEAD = re.compile(
    r"^(what|who|when|where|why|how|which|whose|whats|whos|wheres|whens|whys|hows)\b",
    re.IGNORECASE,
)
_RECALL_LEAD = re.compile(
    r"^(do|does|did|is|are|was|were|am|can|could|would|will|should)\b",
    re.IGNORECASE,
)
_STATEMENT = re.compile(
    r"\b(is|are|was|were|am|have|has|had|like|likes|liked|love|loves|named|called)\b",
    re.IGNORECASE,
)

_MODEL_LINES = {
    "saved": "I'll remember this: {fact}",
    "duplicate": "I already know that: {fact}",
    "crowd": "That crowds what I remember: {fact} Should I change it, or keep both?",
    "changed": "I'll remember the new version: {fact}",
    "unchanged": "That's already what I remember: {fact}",
    "kept_both": "Okay. I'll keep both: {fact}",
    "answer": "Here's what I remember: {fact}",
}


class ScriptedReplies:
    """Stand-in for GemmaReplies. Tests never call Ollama or conversation.py."""

    def __init__(self, support=True):
        self.support = support
        self.writes = []
        self.prepares = []

    def prepare(self, message):
        self.prepares.append(message)
        folded = message.strip()
        if folded.endswith("?") or _QUESTION_LEAD.search(folded) or _RECALL_LEAD.search(folded):
            return {"intent": "recall", "proposals": []}
        if not _STATEMENT.search(folded):
            return {"intent": "clarify", "proposals": []}
        return {"intent": "add", "proposals": []}

    def supports(self, question, fact):
        if isinstance(self.support, Exception):
            raise self.support
        return bool(self.support)

    def write(self, kind, fact, user_message):
        if not str(fact or "").strip():
            raise ValueError("A model reply needs an accepted saved fact.")
        self.writes.append({"kind": kind, "fact": fact, "user_message": user_message})
        return _MODEL_LINES[kind].format(fact=fact)


class FakeBackend:
    def __init__(self):
        self.facts = []
        self.search_result = None
        self.search_error = None
        self.searches = []
        self.updates = []
        self.fail_add = False

    def add_fact(self, fact):
        if self.fail_add:
            raise RuntimeError("disk full")
        item = {"id": f"id-{len(self.facts) + 1}", "fact": fact}
        self.facts.append(item)
        return dict(item)

    def confirm_update(self, proposal):
        self.updates.append(proposal)
        for item in self.facts:
            if item["id"] == proposal["id"] and item["fact"] == proposal["old_fact"]:
                item["fact"] = proposal["new_fact"]
                return dict(item)
        return None

    def search_facts(self, question):
        self.searches.append(question)
        if self.search_error is not None:
            raise self.search_error
        return self.search_result


def send(text, backend, replies=None, **kwargs):
    replies = replies or ScriptedReplies()
    facts = kwargs.pop("facts", backend.facts)
    return handle_message(text, facts=facts, backend=backend, replies=replies, **kwargs)


def tap(chip, message, backend, replies=None):
    replies = replies or ScriptedReplies()
    return chip_reply(chip, message, facts=backend.facts, backend=backend, replies=replies)


def _quoted_only(reply, fact):
    return reply.replace(fact, "", 1).strip()


class ConversationTests(unittest.TestCase):
    def test_routing_question_statement_and_fragment(self):
        replies = ScriptedReplies()
        self.assertEqual(replies.prepare("What do I like to drink?")["intent"], "recall")
        self.assertEqual(replies.prepare("What is my favorite drink")["intent"], "recall")
        self.assertEqual(replies.prepare("My favorite drink is matcha.")["intent"], "add")
        self.assertEqual(replies.prepare("favorite drink")["intent"], "clarify")
        backend = FakeBackend()
        empty = send("", backend, replies)
        blank = send("???", backend, replies)
        self.assertEqual(empty.text, EMPTY_LINE)
        self.assertEqual(blank.text, EMPTY_LINE)
        self.assertEqual(replies.writes, [])

    def test_new_fact_sends_the_saved_text_to_the_writer(self):
        backend = FakeBackend()
        replies = ScriptedReplies()
        reply = send("My favorite drink is matcha.", backend, replies)
        self.assertEqual(reply.kind, "saved")
        self.assertEqual(reply.chips, ())
        self.assertEqual(replies.writes[-1]["fact"], "My favorite drink is matcha.")
        self.assertIn("My favorite drink is matcha.", reply.text)
        self.assertEqual(len(backend.facts), 1)
        self.assertNotIn("id-", reply.text)

    def test_same_fact_sends_the_saved_copy(self):
        backend = FakeBackend()
        replies = ScriptedReplies()
        send("My favorite drink is matcha.", backend, replies)
        reply = send("my favorite drink is matcha!", backend, replies)
        self.assertEqual(reply.kind, "duplicate")
        self.assertEqual(replies.writes[-1]["fact"], backend.facts[0]["fact"])
        self.assertIn(backend.facts[0]["fact"], reply.text)
        self.assertEqual(len(backend.facts), 1)
        self.assertEqual(reply.chips, ())

    def test_crowd_offers_change_and_keep_without_saving(self):
        backend = FakeBackend()
        replies = ScriptedReplies()
        send("My favorite drink is matcha.", backend, replies)
        reply = send("My favorite drink is matcha latte.", backend, replies)
        self.assertEqual(reply.chips, (CHIP_CHANGE, CHIP_KEEP))
        self.assertEqual(replies.writes[-1]["kind"], "crowd")
        self.assertEqual(replies.writes[-1]["fact"], "My favorite drink is matcha.")
        self.assertIn("My favorite drink is matcha.", reply.text)
        self.assertNotIn("latte", reply.text)
        self.assertEqual(len(backend.facts), 1)
        self.assertIn("change it", reply.text.casefold())
        self.assertIn("keep both", reply.text.casefold())

    def test_update_proposal_uses_the_saved_fact(self):
        class UpdateReplies(ScriptedReplies):
            def prepare(self, message):
                return {
                    "intent": "update",
                    "proposals": [
                        {
                            "id": "a",
                            "old_fact": "I walk my dog every morning.",
                            "new_fact": message,
                        }
                    ],
                }

        backend = FakeBackend()
        backend.facts.append({"id": "a", "fact": "I walk my dog every morning."})
        replies = UpdateReplies()
        reply = send("I walk my dog every evening now.", backend, replies)
        self.assertEqual(reply.chips, (CHIP_CHANGE, CHIP_KEEP))
        self.assertEqual(replies.writes[-1]["fact"], "I walk my dog every morning.")
        self.assertNotIn("evening", reply.text)
        self.assertEqual(len(backend.facts), 1)
        self.assertEqual(backend.updates, [])

    def test_change_it_confirms_the_new_fact(self):
        backend = FakeBackend()
        replies = ScriptedReplies()
        send("My favorite drink is matcha.", backend, replies)
        crowd = send("My favorite drink is matcha latte.", backend, replies)
        reply = tap(CHIP_CHANGE, {"pending_crowd": crowd.pending_crowd}, backend, replies)
        self.assertEqual(reply.kind, "changed")
        self.assertEqual(len(backend.facts), 1)
        self.assertEqual(backend.facts[0]["fact"], "My favorite drink is matcha latte.")
        self.assertEqual(replies.writes[-1]["fact"], "My favorite drink is matcha latte.")
        self.assertIn("My favorite drink is matcha latte.", reply.text)
        self.assertIn("new version", reply.text.casefold())
        self.assertEqual(reply.chips, ())
        self.assertEqual(backend.updates[0]["old_fact"], "My favorite drink is matcha.")

    def test_keep_both_saves_the_second_fact(self):
        backend = FakeBackend()
        replies = ScriptedReplies()
        send("My favorite drink is matcha.", backend, replies)
        crowd = send("My favorite drink is matcha latte.", backend, replies)
        reply = tap(CHIP_KEEP, {"pending_crowd": crowd.pending_crowd}, backend, replies)
        self.assertEqual(reply.kind, "kept_both")
        self.assertEqual(len(backend.facts), 2)
        self.assertEqual(replies.writes[-1]["kind"], "kept_both")
        self.assertEqual(replies.writes[-1]["fact"], "My favorite drink is matcha latte.")
        self.assertIn("keep both", reply.text.casefold())

    def test_unchanged_text_sends_the_current_fact(self):
        backend = FakeBackend()
        backend.facts.append({"id": "id-1", "fact": "My favorite drink is matcha."})
        replies = ScriptedReplies()
        reply = tap(
            CHIP_CHANGE,
            {
                "pending_crowd": {
                    "id": "id-1",
                    "new_text": "my favorite drink is matcha",
                    "old_fact": "My favorite drink is matcha.",
                }
            },
            backend,
            replies,
        )
        self.assertEqual(reply.kind, "unchanged")
        self.assertIn("already what I remember", reply.text)
        self.assertEqual(replies.writes[-1]["fact"], "My favorite drink is matcha.")
        self.assertEqual(backend.facts[0]["fact"], "My favorite drink is matcha.")
        self.assertEqual(backend.updates, [])

    def test_empty_line(self):
        backend = FakeBackend()
        replies = ScriptedReplies()
        for text in ("", "   ", "???"):
            reply = send(text, backend, replies)
            self.assertEqual(reply.text, EMPTY_LINE)
            self.assertEqual(reply.chips, ())
        self.assertEqual(backend.facts, [])
        self.assertEqual(replies.prepares, [])

    def test_reversed_subjects_can_be_kept_as_distinct_memories(self):
        backend = FakeBackend()
        replies = ScriptedReplies()
        send("Luna likes Astro.", backend, replies)
        crowd = send("Astro likes Luna.", backend, replies)
        self.assertEqual(crowd.kind, "crowd")
        kept = tap(CHIP_KEEP, {"pending_crowd": crowd.pending_crowd}, backend, replies)
        self.assertEqual(kept.kind, "kept_both")
        self.assertEqual([fact["fact"] for fact in backend.facts],
                         ["Luna likes Astro.", "Astro likes Luna."])

    def test_stale_confirmation_does_not_overwrite_a_newer_edit(self):
        backend = FakeBackend()
        backend.facts.append({"id": "a", "fact": "My favorite drink is coffee."})
        replies = ScriptedReplies()
        reply = tap(CHIP_CHANGE, {"pending_crowd": {
            "id": "a", "old_fact": "My favorite drink is matcha.",
            "new_text": "My favorite drink is tea.",
        }}, backend, replies)
        self.assertEqual(reply.kind, "lookup_failed")
        self.assertEqual(backend.updates, [])
        self.assertEqual(backend.facts[0]["fact"], "My favorite drink is coffee.")

    def test_ambiguous_line_asks_once_then_remember_or_ask(self):
        backend = FakeBackend()
        replies = ScriptedReplies()
        reply = send("favorite drink", backend, replies)
        self.assertEqual(reply.text, CLARIFY_LINE)
        self.assertEqual(reply.pending_clarify, "favorite drink")
        self.assertEqual(backend.facts, [])
        self.assertEqual(replies.writes, [])

        remembered = send("remember", backend, replies, pending_clarify=reply.pending_clarify)
        self.assertEqual(remembered.kind, "saved")
        self.assertEqual(backend.facts[0]["fact"], "favorite drink")

        backend.search_result = {
            "id": "id-1",
            "fact": "favorite drink",
            "distance": 0.2,
        }
        asked = send("asking", backend, replies, pending_clarify="favorite drink")
        self.assertEqual(asked.kind, "answer")
        self.assertEqual(backend.searches, ["favorite drink"])
        self.assertEqual(replies.writes[-1]["fact"], "favorite drink")

    def test_nothing_saved_does_not_search_or_offer_ask_again(self):
        backend = FakeBackend()
        replies = ScriptedReplies()
        reply = send("What do I like to drink?", backend, replies)
        self.assertEqual(reply.text, NOTHING_SAVED_LINE)
        self.assertEqual(reply.chips, ())
        self.assertEqual(backend.searches, [])
        self.assertEqual(replies.writes, [])

    def test_agreed_answer_writes_only_the_saved_fact(self):
        fact = "My favorite drink is matcha."
        backend = FakeBackend()
        backend.facts.append({"id": "a", "fact": fact})
        backend.search_result = {"id": "a", "fact": fact, "distance": 0.21}
        replies = ScriptedReplies()
        reply = send("What is my favorite drink?", backend, replies)
        self.assertEqual(reply.kind, "answer")
        self.assertEqual(reply.status, "accepted")
        self.assertEqual(reply.chips, (CHIP_ASK,))
        self.assertEqual(replies.writes[-1], {
            "kind": "answer",
            "fact": fact,
            "user_message": "What is my favorite drink?",
        })
        self.assertIn(fact, reply.text)
        self.assertNotIn("0.21", reply.text)
        self.assertIn(
            _quoted_only(reply.text, fact),
            {"Here's what I remember:", "I remember this:"},
        )

    def test_keyword_tie_still_uses_the_fact_search_accepted(self):
        hat = "My hat is green."
        color = "My favorite color is blue."
        backend = FakeBackend()
        backend.facts.extend(
            [
                {"id": "a-color", "fact": color},
                {"id": "b-hat", "fact": hat},
            ]
        )
        backend.search_result = {"id": "b-hat", "fact": hat, "distance": 0.483}
        replies = ScriptedReplies()
        reply = send("What color is my hat?", backend, replies)
        self.assertEqual(reply.kind, "answer")
        self.assertEqual(replies.writes[-1]["fact"], hat)
        self.assertIn(hat, reply.text)
        self.assertNotIn(color, reply.text)

    def test_disagreement_uses_the_fact_search_accepted(self):
        drink = "My favorite drink is matcha."
        music = "My dog likes listening to rock music."
        backend = FakeBackend()
        backend.facts.extend(
            [
                {"id": "a", "fact": drink},
                {"id": "b", "fact": music},
            ]
        )
        backend.search_result = {"id": "a", "fact": drink, "distance": 0.4}
        replies = ScriptedReplies()
        reply = send("What music does my dog like?", backend, replies)
        self.assertEqual(reply.kind, "answer")
        self.assertEqual(replies.writes[-1]["fact"], drink)
        self.assertIn(drink, reply.text)
        self.assertNotIn(music, reply.text)

    def test_rejected_support_and_none_stay_unsure(self):
        fact = "My favorite drink is matcha."
        backend = FakeBackend()
        backend.facts.append({"id": "a", "fact": fact})
        backend.search_result = {"id": "a", "fact": fact, "distance": 0.05}
        replies = ScriptedReplies(support=False)
        rejected = send("What is my favorite drink?", backend, replies)
        self.assertEqual(rejected.text, UNSURE_LINE)
        self.assertEqual(replies.writes, [])
        self.assertNotIn(fact, rejected.text)

        replies = ScriptedReplies()
        backend.search_result = None
        missing = send("What is my favorite drink?", backend, replies)
        self.assertEqual(missing.text, UNSURE_LINE)
        self.assertEqual(replies.writes, [])
        self.assertNotIn("matcha", missing.text.casefold())

    def test_model_down_offers_ask_again_for_the_same_line(self):
        class Down(ScriptedReplies):
            def prepare(self, message):
                self.prepares.append(message)
                raise ConnectionError("connection refused")

        backend = FakeBackend()
        replies = Down()
        reply = send("My favorite drink is matcha.", backend, replies)
        self.assertEqual(reply.text, LOOKUP_FAILED_LINE)
        self.assertEqual(reply.chips, (CHIP_ASK,))
        self.assertNotIn("matcha", reply.text.casefold())
        again = tap(
            CHIP_ASK,
            {
                "ask_again_text": reply.ask_again_text,
                "retry_message": reply.retry_message,
            },
            backend,
            replies,
        )
        self.assertEqual(again.text, LOOKUP_FAILED_LINE)
        self.assertEqual(replies.prepares, [
            "My favorite drink is matcha.",
            "My favorite drink is matcha.",
        ])
        self.assertEqual(backend.facts, [])

    def test_lookup_failure_offers_ask_again(self):
        backend = FakeBackend()
        backend.facts.append({"id": "a", "fact": "My favorite drink is matcha."})
        backend.search_error = RuntimeError("chroma down")
        replies = ScriptedReplies()
        reply = send("What is my favorite drink?", backend, replies)
        self.assertEqual(reply.text, LOOKUP_FAILED_LINE)
        self.assertEqual(reply.chips, (CHIP_ASK,))
        self.assertEqual(reply.error, "chroma down")
        self.assertEqual(replies.writes, [])
        self.assertNotIn("matcha", reply.text.casefold())

    def test_ask_again_sends_the_same_question(self):
        fact = "My favorite drink is matcha."
        backend = FakeBackend()
        backend.facts.append({"id": "a", "fact": fact})
        backend.search_result = {"id": "a", "fact": fact, "distance": 0.2}
        replies = ScriptedReplies()
        first = send("What is my favorite drink?", backend, replies)
        again = tap(CHIP_ASK, {"ask_again_text": first.ask_again_text}, backend, replies)
        self.assertEqual(backend.searches, [
            "What is my favorite drink?",
            "What is my favorite drink?",
        ])
        self.assertEqual(again.kind, "answer")
        self.assertEqual(replies.writes[-1]["fact"], fact)

    def test_writer_refuses_without_a_fact(self):
        replies = GemmaReplies()
        with self.assertRaises(ValueError):
            replies.write("answer", None, "What is my favorite drink?")
        with self.assertRaises(ValueError):
            replies.write("saved", "", "My favorite drink is matcha.")

    def test_store_unavailable_does_not_call_the_writer(self):
        backend = FakeBackend()
        replies = ScriptedReplies()
        reply = send("My favorite drink is matcha.", backend, replies, facts=None)
        self.assertEqual(reply.text, LOOKUP_FAILED_LINE)
        self.assertEqual(backend.facts, [])
        self.assertEqual(replies.prepares, [])
        self.assertEqual(replies.writes, [])
        self.assertNotIn("matcha", reply.text.casefold())


if __name__ == "__main__":
    unittest.main()
