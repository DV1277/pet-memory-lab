"""Pet thread for the approved conversation screen.

This module does not change Carlos's retrieval or model code. It calls
``prepare_turn``, ``supports_answer``, and ``ask_gemma`` in ``conversation.py``
(Ollama ``gemma3:4b``) and ``search_facts``, ``find_candidates``,
``add_fact``, and ``confirm_update`` in ``memory.py``.

The unsure line is fixed. A weak match, a rejected match, or a keyword and
embedding disagreement is that line, and the nearest fact is not sent to Gemma.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from matching import (
    LINK_STOPWORDS,
    closest_overlap,
    duplicate_of,
    keyword_match,
    normalized_key,
    tokens,
)

UNSURE_LINE = "I’m not sure."
NOTHING_SAVED_LINE = "I don’t know yet. Tell me something and I’ll keep it."
LOOKUP_FAILED_LINE = "I couldn’t look that up. Try once more."
EMPTY_LINE = "Give me a word or a number I can keep."
CLARIFY_LINE = "Should I remember that, or are you asking me?"
THINKING_MARK = "…"
LISTENING_MARK = "Listening…"
COMPOSER_PLACEHOLDER = "Tell me something, or ask me."

REPLY_SOURCE = "gemma3:4b"
REPLY_SOURCE_NOTE = (
    "Reply text is written by gemma3:4b through ask_gemma in conversation.py "
    "(local Ollama). The thread also calls classify_intent and supports_answer. "
    "A weak match, a rejected match, or a keyword and embedding disagreement "
    "is “I’m not sure.” and that fact is not sent to the model."
)

CHIP_CHANGE = "Change it"
CHIP_KEEP = "Keep both"
CHIP_ASK = "Ask again"

_FUNCTION_WORDS = LINK_STOPWORDS | {
    "my",
    "me",
    "is",
    "am",
    "do",
    "does",
    "did",
    "to",
    "of",
    "in",
    "on",
    "it",
    "an",
    "or",
    "if",
    "so",
    "be",
    "at",
    "by",
    "can",
    "could",
    "would",
    "will",
    "should",
    "shall",
    "may",
    "might",
    "just",
    "than",
    "then",
    "too",
    "very",
    "about",
    "into",
    "over",
}

_WRITE_INSTRUCTIONS = (
    "Write one short first-person reply for a pet that remembers facts about its person. "
    "Use only the supplied saved fact. Do not invent memories, ids, scores, or which search ran. "
    "Return the reply field."
)
_KIND_HINT = {
    "saved": "The user just taught this fact and it is now saved. Say you will remember it.",
    "duplicate": "The user repeated a fact that is already saved. Say you already know it.",
    "crowd": (
        "The user's new line crowds this saved fact. Ask whether to change it or keep both. "
        "Do not treat the new line as saved."
    ),
    "changed": "The saved fact is the new version the user chose. Say you will remember the new version.",
    "unchanged": "The text did not change. Say this is already what you remember.",
    "kept_both": "The user kept this saved fact and another one. Say you will keep both.",
    "answer": "This saved fact is the accepted answer to the user's question. Answer from it.",
}

_REMEMBER_PHRASES = {
    "remember",
    "remember that",
    "remember it",
    "remember this",
    "please remember",
    "please remember that",
    "save",
    "save it",
    "save that",
    "yes remember",
    "yes remember that",
    "keep it",
    "store it",
    "teach that",
    "i want you to remember",
    "i want you to remember that",
}
_ASKING_PHRASES = {
    "asking",
    "ask",
    "im asking",
    "i am asking",
    "im asking you",
    "i am asking you",
    "question",
    "its a question",
    "it is a question",
    "look it up",
    "recall",
    "i meant ask",
    "i was asking",
    "i was asking you",
}


@dataclass
class Reply:
    text: str
    chips: tuple[str, ...] = ()
    kind: str = ""
    question: str | None = None
    status: str | None = None
    error: str | None = None
    pending_crowd: dict | None = None
    pending_clarify: str | None = None
    ask_again_text: str | None = None
    retry_message: str | None = None


@dataclass
class Judgment:
    status: str
    keyword_hits: list[dict]
    hit: dict | None
    error: str | None = None
    quote: str | None = None


class GemmaReplies:
    """Calls Carlos's existing Gemma helpers. Does not choose another model."""

    def prepare(self, message: str) -> dict:
        from conversation import prepare_turn

        return prepare_turn(message)

    def supports(self, question: str, fact: str) -> bool:
        from conversation import supports_answer

        return supports_answer(question, fact)

    def write(self, kind: str, fact: str | None, user_message: str) -> str:
        if not str(fact or "").strip():
            raise ValueError("A model reply needs an accepted saved fact.")
        from conversation import ask_gemma

        result = ask_gemma(
            _WRITE_INSTRUCTIONS + " " + _KIND_HINT[kind],
            {
                "kind": kind,
                "saved_fact": fact,
                "user_message": user_message,
            },
            {"reply": {"type": "string"}},
        )
        reply = str(result.get("reply", "")).strip()
        if not reply:
            raise ValueError("The model returned an empty reply.")
        return reply


def _phrase(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def _content_overlap(query: str, fact: str) -> bool:
    shared = set(tokens(query)) & set(tokens(fact))
    return any(tok not in _FUNCTION_WORDS for tok in shared)


def _saved_text(facts: list[dict], fact_id: object) -> str | None:
    for fact in facts:
        if str(fact.get("id")) == str(fact_id):
            text = str(fact.get("fact", "")).strip()
            return text or None
    return None


def _nearest(find_candidates, question: str) -> dict | None:
    if find_candidates is None:
        return None
    try:
        candidates = find_candidates(question) or []
    except Exception:
        return None
    if not candidates:
        return None
    return candidates[0]


def judge(
    question: str,
    facts: list[dict] | None,
    search_facts,
    find_candidates=None,
    supports=None,
) -> Judgment:
    """Use Carlos's search_facts as the accept gate. Do not choose his cutoff.

    The nearest candidate still comes back for Memory lab when search_facts
    rejects the match. supports_answer, when passed, is his Gemma check.
    """
    if not facts:
        return Judgment(status="nothing_saved", keyword_hits=[], hit=None)
    keyword_hits = keyword_match(question, facts)
    try:
        hit = search_facts(question)
    except Exception as exc:
        return Judgment(
            status="lookup_failed",
            keyword_hits=keyword_hits,
            hit=_nearest(find_candidates, question),
            error=str(exc),
        )
    if not isinstance(hit, dict):
        return Judgment(
            status="unsure",
            keyword_hits=keyword_hits,
            hit=_nearest(find_candidates, question),
        )
    saved = _saved_text(facts, hit.get("id"))
    keyword_id = str(keyword_hits[0].get("id")) if keyword_hits else None
    agrees = keyword_id is not None and keyword_id == str(hit.get("id"))
    if saved is None or not agrees or not _content_overlap(question, saved):
        return Judgment(status="unsure", keyword_hits=keyword_hits, hit=hit)
    if supports is not None:
        try:
            supported = supports(question, saved)
        except Exception as exc:
            return Judgment(
                status="lookup_failed",
                keyword_hits=keyword_hits,
                hit=hit,
                error=str(exc),
            )
        if not supported:
            return Judgment(status="unsure", keyword_hits=keyword_hits, hit=hit)
    return Judgment(
        status="accepted",
        keyword_hits=keyword_hits,
        hit=hit,
        quote=saved,
    )


def _failed(exc: Exception, *, question: str | None = None, ask_again: bool = False) -> Reply:
    return Reply(
        text=LOOKUP_FAILED_LINE,
        chips=(CHIP_ASK,) if ask_again and question else (),
        kind="lookup_failed",
        question=question,
        status="lookup_failed" if question else None,
        error=str(exc),
        ask_again_text=question if ask_again else None,
    )


def _say(replies, kind: str, fact: str, user_message: str) -> tuple[str | None, Exception | None]:
    try:
        return replies.write(kind, fact, user_message), None
    except Exception as exc:
        return None, exc


def ask(question: str, facts: list[dict] | None, backend, replies) -> Reply:
    if facts is None:
        return _failed(RuntimeError("Saved memories could not be loaded."), question=question, ask_again=True)
    judged = judge(
        question,
        facts,
        backend.search_facts,
        find_candidates=getattr(backend, "find_candidates", None),
        supports=replies.supports,
    )
    if judged.status == "nothing_saved":
        return Reply(
            text=NOTHING_SAVED_LINE,
            kind="nothing_saved",
            question=question,
            status="nothing_saved",
        )
    if judged.status == "lookup_failed":
        return Reply(
            text=LOOKUP_FAILED_LINE,
            chips=(CHIP_ASK,),
            kind="lookup_failed",
            question=question,
            status="lookup_failed",
            error=judged.error,
            ask_again_text=question,
        )
    if judged.status != "accepted" or not judged.quote:
        return Reply(
            text=UNSURE_LINE,
            chips=(CHIP_ASK,),
            kind="unsure",
            question=question,
            status="unsure",
            ask_again_text=question,
        )
    text, error = _say(replies, "answer", judged.quote, question)
    if error is not None:
        return _failed(error, question=question, ask_again=True)
    return Reply(
        text=text or "",
        chips=(CHIP_ASK,),
        kind="answer",
        question=question,
        status="accepted",
        ask_again_text=question,
    )


def _crowd(replies, user_message: str, fact_id: str, old_fact: str, new_text: str) -> Reply:
    text, error = _say(replies, "crowd", old_fact, user_message)
    if error is not None:
        return _failed(error)
    return Reply(
        text=text or "",
        chips=(CHIP_CHANGE, CHIP_KEEP),
        kind="crowd",
        pending_crowd={
            "id": str(fact_id),
            "new_text": new_text,
            "old_fact": old_fact,
        },
    )


def teach(text: str, facts: list[dict] | None, backend, replies) -> Reply:
    cleaned = text.strip()
    if facts is None:
        return _failed(RuntimeError("Saved memories could not be loaded."))
    existing = duplicate_of(cleaned, facts)
    if existing:
        fact = str(existing.get("fact", "")).strip()
        spoken, error = _say(replies, "duplicate", fact, cleaned)
        if error is not None:
            return _failed(error)
        return Reply(text=spoken or "", kind="duplicate")
    similar = closest_overlap(cleaned, facts)
    if similar:
        fact = str(similar["fact"].get("fact", "")).strip()
        return _crowd(replies, cleaned, str(similar["fact"].get("id")), fact, cleaned)
    try:
        saved = backend.add_fact(cleaned)
    except Exception as exc:
        return _failed(exc)
    fact = str(saved.get("fact", "")).strip() or cleaned
    spoken, error = _say(replies, "saved", fact, cleaned)
    if error is not None:
        return _failed(error)
    return Reply(text=spoken or "", kind="saved")


def change_it(pending: dict, facts: list[dict] | None, backend, replies) -> Reply:
    if facts is None:
        return _failed(RuntimeError("Saved memories could not be loaded."))
    new_text = str(pending.get("new_text", "")).strip()
    fact_id = str(pending.get("id", ""))
    current = next((fact for fact in facts if str(fact.get("id")) == fact_id), None)
    if current is None:
        return _failed(RuntimeError("That memory is no longer saved."))
    current_text = str(current.get("fact", "")).strip()
    if normalized_key(new_text) == normalized_key(current_text):
        spoken, error = _say(replies, "unchanged", current_text, new_text)
        if error is not None:
            return _failed(error)
        return Reply(text=spoken or "", kind="unchanged")
    other = duplicate_of(new_text, facts, skip_id=fact_id)
    if other:
        fact = str(other.get("fact", "")).strip()
        spoken, error = _say(replies, "duplicate", fact, new_text)
        if error is not None:
            return _failed(error)
        return Reply(text=spoken or "", kind="duplicate")
    try:
        saved = backend.confirm_update(
            {"id": fact_id, "old_fact": current_text, "new_fact": new_text}
        )
    except Exception as exc:
        return _failed(exc)
    if not saved:
        return _failed(RuntimeError("That memory is no longer saved."))
    fact = str(saved.get("fact", "")).strip() or new_text
    spoken, error = _say(replies, "changed", fact, new_text)
    if error is not None:
        return _failed(error)
    return Reply(text=spoken or "", kind="changed")


def keep_both(pending: dict, facts: list[dict] | None, backend, replies) -> Reply:
    if facts is None:
        return _failed(RuntimeError("Saved memories could not be loaded."))
    new_text = str(pending.get("new_text", "")).strip()
    existing = duplicate_of(new_text, facts)
    if existing:
        fact = str(existing.get("fact", "")).strip()
        spoken, error = _say(replies, "duplicate", fact, new_text)
        if error is not None:
            return _failed(error)
        return Reply(text=spoken or "", kind="duplicate")
    try:
        saved = backend.add_fact(new_text)
    except Exception as exc:
        return _failed(exc)
    fact = str(saved.get("fact", "")).strip() or new_text
    spoken, error = _say(replies, "kept_both", fact, new_text)
    if error is not None:
        return _failed(error)
    return Reply(text=spoken or "", kind="kept_both")


def handle_message(
    text: str,
    *,
    facts: list[dict] | None,
    backend,
    pending_clarify: str | None = None,
    replies=None,
) -> Reply:
    replies = replies or GemmaReplies()
    cleaned = (text or "").strip()
    if pending_clarify:
        phrase = _phrase(cleaned)
        if phrase in _REMEMBER_PHRASES:
            return teach(pending_clarify, facts, backend, replies)
        if phrase in _ASKING_PHRASES:
            return ask(pending_clarify, facts, backend, replies)
    if not cleaned or not tokens(cleaned):
        return Reply(text=EMPTY_LINE, kind="empty")
    if facts is None:
        return _failed(RuntimeError("Saved memories could not be loaded."))
    try:
        turn = replies.prepare(cleaned)
    except Exception as exc:
        return Reply(
            text=LOOKUP_FAILED_LINE,
            chips=(CHIP_ASK,),
            kind="lookup_failed",
            error=str(exc),
            ask_again_text=cleaned,
            retry_message=cleaned,
        )
    intent = str(turn.get("intent") or "")
    proposals = turn.get("proposals") or []
    if intent == "recall":
        return ask(cleaned, facts, backend, replies)
    if intent == "update" and proposals:
        proposal = proposals[0]
        return _crowd(
            replies,
            cleaned,
            str(proposal.get("id")),
            str(proposal.get("old_fact", "")).strip(),
            str(proposal.get("new_fact") or cleaned).strip(),
        )
    if intent == "add" or (intent == "update" and not proposals):
        return teach(cleaned, facts, backend, replies)
    return Reply(text=CLARIFY_LINE, kind="clarify", pending_clarify=cleaned)


def chip_reply(chip: str, message: dict, *, facts: list[dict] | None, backend, replies=None) -> Reply:
    replies = replies or GemmaReplies()
    if chip == CHIP_CHANGE:
        return change_it(message.get("pending_crowd") or {}, facts, backend, replies)
    if chip == CHIP_KEEP:
        return keep_both(message.get("pending_crowd") or {}, facts, backend, replies)
    if chip == CHIP_ASK:
        retry = str(message.get("retry_message") or "").strip()
        if retry:
            return handle_message(retry, facts=facts, backend=backend, replies=replies)
        question = str(message.get("ask_again_text") or "").strip()
        return ask(question, facts, backend, replies)
    raise ValueError(f"Unknown quick reply: {chip}")
