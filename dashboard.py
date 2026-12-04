from __future__ import annotations

import html
import base64
import sys
import uuid
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from memory import add_fact, confirm_update, list_facts, search_facts, update_fact
from thread_ui import (
    CHIP_ASK,
    COMPOSER_PLACEHOLDER,
    LISTENING_MARK,
    THINKING_MARK,
    chip_reply,
    handle_message,
)
from memory_lab import make_paw_icon, render_memory_lab
from ui_events import remember_event_id, validate_submit_event
from ui_theme import theme_css
from speech import TranscriptionError, decode_audio_event, transcribe_audio
from tts import SpeechError, speech_config, synthesize, validate_speech_event


def _speech_config():
    # Keep the key server-side. Never pass it to the custom component.
    try:
        secrets = {name: st.secrets.get(name, "") for name in (
            "ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID", "ELEVENLABS_MODEL_ID"
        )}
    except FileNotFoundError:
        secrets = {}
    return speech_config(secrets)

_CONSOLE = components.declare_component(
    "pet_console",
    path=str(Path(__file__).resolve().parent / "components" / "pet_console"),
)


class LiveBackend:
    def add_fact(self, fact):
        return add_fact(fact)

    def update_fact(self, fact_id, new_fact):
        return update_fact(fact_id, new_fact)

    def search_facts(self, question):
        return search_facts(question)

    def search_chat_facts(self, question):
        from conversation import search_chat_facts

        return search_chat_facts(question)

    def confirm_update(self, proposal):
        return confirm_update(proposal)


def _init_state() -> None:
    st.session_state.setdefault("screen", "thread")
    st.session_state.setdefault("messages", [])
    st.session_state.setdefault("phase", "idle")
    st.session_state.setdefault("incoming", None)
    st.session_state.setdefault("session_id", uuid.uuid4().hex)
    st.session_state.setdefault("handled_event_ids", [])
    st.session_state.setdefault("ack_event_id", "")
    st.session_state.setdefault("conversation_error", "")
    st.session_state.setdefault("saved_message", "")
    st.session_state.setdefault("search_query", "")
    st.session_state.setdefault("search_error", "")
    st.session_state.setdefault("lab_error", "")
    st.session_state.setdefault("message_seq", 0)


def _next_message_id() -> int:
    st.session_state.message_seq += 1
    return st.session_state.message_seq


def _bubble(role: str, text: str, thinking: bool = False) -> None:
    safe = html.escape(text)
    is_pet = role == "pet"
    row = "pet-row" if is_pet else "you-row"
    bubble = "pet-bubble" if is_pet else "you-bubble"
    label = "Pip" if is_pet else "You"
    content = "Thinking…" if thinking else safe
    st.markdown(
        f'<div class="{row}"><div class="{bubble}">'
        f'<span class="bubble-speaker">{label}</span>'
        f'<div class="bubble-text">{content}</div></div></div>',
        unsafe_allow_html=True,
    )


def _last_pet() -> dict | None:
    for message in reversed(st.session_state.messages):
        if message.get("role") == "pet":
            return message
    return None


def _record_reply(reply) -> None:
    st.session_state.conversation_error = (
        "Pip couldn't finish that turn. Check that Ollama is running, then try again."
        if reply.error else ""
    )
    if reply.question:
        st.session_state.search_query = reply.question
        st.session_state.search_error = ""
    if reply.error and reply.kind != "lookup_failed":
        st.session_state.lab_error = reply.error
    elif reply.kind in {"saved", "changed", "kept_both"}:
        st.session_state.lab_error = ""
        st.session_state.saved_message = ""


def _append_exchange(user_text: str, reply) -> None:
    st.session_state.messages.append(
        {"id": _next_message_id(), "role": "user", "text": user_text}
    )
    st.session_state.messages.append(
        {
            "id": _next_message_id(),
            "role": "pet",
            "text": reply.text,
            "chips": list(reply.chips),
            "kind": reply.kind,
            "pending_crowd": reply.pending_crowd,
            "pending_clarify": reply.pending_clarify,
            "ask_again_text": reply.ask_again_text,
            "retry_message": reply.retry_message,
        }
    )
    _record_reply(reply)


def _resolve_incoming(facts):
    incoming = st.session_state.incoming or {}
    backend = LiveBackend()
    try:
        if incoming.get("source") == "chip":
            reply = chip_reply(
                incoming.get("chip", ""),
                incoming.get("message") or {},
                facts=facts,
                backend=backend,
            )
        else:
            last = _last_pet()
            clarify = None
            if last and last.get("kind") == "clarify":
                clarify = last.get("pending_clarify")
            reply = handle_message(
                incoming.get("bubble", ""),
                facts=facts,
                backend=backend,
                pending_clarify=clarify,
            )
    except Exception as exc:
        from thread_ui import LOOKUP_FAILED_LINE, Reply

        reply = Reply(text=LOOKUP_FAILED_LINE, kind="save_failed", error=str(exc))
    _append_exchange(str(incoming.get("bubble", "")), reply)
    st.session_state.incoming = None
    st.session_state.phase = "idle"


def _start_text(text: str) -> None:
    st.session_state.incoming = {"source": "text", "bubble": text}
    st.session_state.phase = "thinking"
    st.rerun()


def _start_chip(chip: str, message: dict) -> None:
    if chip == CHIP_ASK:
        bubble = str(message.get("ask_again_text") or "")
    else:
        bubble = chip
    st.session_state.incoming = {
        "source": "chip",
        "chip": chip,
        "bubble": bubble,
        "message": message,
    }
    st.session_state.phase = "thinking"
    st.rerun()


def _render_history(extra_user: str | None = None, thinking: bool = False) -> None:
    for message in st.session_state.messages:
        _bubble(message["role"], message.get("text", ""))
    if extra_user is not None:
        _bubble("user", extra_user)
    if thinking:
        _bubble("pet", THINKING_MARK, thinking=True)


def _render_chips(message: dict) -> None:
    chips = message.get("chips") or []
    if not chips:
        return
    with st.container(horizontal=True, gap="small"):
        for chip in chips:
            if st.button(chip, key=f"chip-{message['id']}-{chip}"):
                _start_chip(chip, message)


def render_thread(facts, load_error) -> None:
    title_col, link_col = st.columns([4, 1], vertical_alignment="center")
    with title_col:
        st.markdown('<h1 class="pet-title">Pet Memory Lab</h1>', unsafe_allow_html=True)
        st.markdown('<p class="pet-subtitle">A little company. A memory that stays.</p>', unsafe_allow_html=True)
    with link_col:
        if st.button("Memory lab", key="open-lab", use_container_width=True):
            st.session_state.screen = "lab"
            st.rerun()
    count = len(facts) if facts is not None else None
    count_text = "Memories unavailable" if count is None else f"{count} {'memory' if count == 1 else 'memories'} saved"
    st.markdown(f'<span class="pet-count">{count_text}</span>', unsafe_allow_html=True)
    if load_error is not None:
        st.error("Saved memories couldn't be loaded. Refresh the page to reconnect before sending a message.")
    elif st.session_state.conversation_error:
        st.warning(st.session_state.conversation_error)

    thinking = bool(st.session_state.phase == "thinking" and st.session_state.incoming)
    incoming = st.session_state.incoming or {}
    last = _last_pet()
    reply_data = None if last is None else {
        "id": last["id"], "text": last.get("text", ""), "kind": last.get("kind", "")
    }
    phase = "thinking" if thinking else (
        "error" if load_error is not None or st.session_state.conversation_error else "idle"
    )
    tts_config = _speech_config()
    with st.container(key="pet-layout"):
        scene_col, chat_col = st.columns([11, 9], gap="large")
        with scene_col:
            event = _CONSOLE(
                protocol=1,
                session_id=st.session_state.session_id,
                phase=phase,
                disabled=thinking or facts is None,
                memory_count=count or 0,
                pet_name="Pip",
                reply=reply_data,
                ack_event_id=st.session_state.ack_event_id,
                transcript=st.session_state.get("transcript"),
                elevenlabs_enabled=bool(tts_config.api_key),
                speech_audio=st.session_state.get("speech_audio"),
                default=None,
                key="pet-console",
            )
        with chat_col:
            st.markdown('<h2 class="pet-section-title">Your conversation</h2>', unsafe_allow_html=True)
            st.markdown('<p class="pet-conversation-note">Talk or type. Pip remembers what you share.</p>', unsafe_allow_html=True)
            with st.container(height=460, border=False, key="conversation-history"):
                if not st.session_state.messages and not thinking:
                    st.markdown(
                        '<div class="welcome-title">Meet Pip.</div>'
                        '<p class="welcome-copy">Tell your new companion a little about yourself, '
                        'then ask what it remembers. Use Talk for an editable transcript, or type a message.</p>'
                        '<div class="welcome-example"><strong>Start with a fact</strong><br>'
                        '“My favorite drink is matcha.”</div>'
                        '<div class="welcome-example"><strong>Ask about it</strong><br>'
                        '“What do I like to drink?”</div>'
                        '<div class="welcome-example"><strong>Change your mind</strong><br>'
                        'Tell Pip what changed, then choose Change it or Keep both.</div>',
                        unsafe_allow_html=True,
                    )
                _render_history(
                    extra_user=str(incoming.get("bubble", "")) if thinking else None,
                    thinking=thinking,
                )
            if not thinking and last:
                _render_chips(last)

    speech_event = validate_speech_event(
        event, reply_data, st.session_state.handled_event_ids,
        busy=thinking or facts is None,
    )
    if speech_event is not None:
        st.session_state.handled_event_ids = remember_event_id(
            speech_event["event_id"], st.session_state.handled_event_ids
        )
        result = {"id": speech_event["event_id"], "reply_id": speech_event["reply_id"], "audio": "", "error": ""}
        try:
            result["audio"] = base64.b64encode(synthesize(speech_event["text"], tts_config)).decode("ascii")
        except SpeechError as exc:
            result["error"] = str(exc)
        st.session_state.speech_audio = result
        st.rerun()

    if isinstance(event, dict) and event.get("type") == "transcribe":
        audio_id = event.get("event_id")
        if isinstance(audio_id, str) and audio_id not in st.session_state.handled_event_ids:
            st.session_state.handled_event_ids = remember_event_id(audio_id, st.session_state.handled_event_ids)
            result = {"id": audio_id, "text": "", "error": ""}
            try:
                audio = decode_audio_event(event)
                if thinking:
                    raise ValueError("Wait for Pip to finish, then record again.")
                with st.spinner("Transcribing with ElevenLabs Scribe…"):
                    result["text"] = transcribe_audio(audio, api_key=tts_config.api_key)
                if not result["text"]:
                    result["error"] = "No speech detected. Try recording again, or type."
            except (TranscriptionError, ValueError) as exc:
                result["error"] = str(exc)
            except Exception as exc:
                print(f"[pet-memory-lab] transcription failed: {exc!r}", file=sys.stderr)
                result["error"] = "Could not transcribe this recording. Try again, or type your message."
            st.session_state.transcript = result
            st.rerun()

    # A component value remains present on subsequent reruns. Consume its ID
    # before any backend work. Events arriving while busy are acknowledged and
    # discarded rather than being replayed as soon as processing ends.
    candidate = validate_submit_event(event, handled_ids=st.session_state.handled_event_ids)
    if candidate is not None:
        st.session_state.handled_event_ids = remember_event_id(
            candidate["event_id"], st.session_state.handled_event_ids
        )
        st.session_state.ack_event_id = candidate["event_id"]
        if not thinking and facts is not None:
            _start_text(candidate["text"])
    if thinking:
        _resolve_incoming(facts)
        st.rerun()


def render_lab_link_back() -> None:
    _, link_col = st.columns([8, 1])
    with link_col:
        if st.button("Back", type="tertiary", key="back-thread"):
            st.session_state.screen = "thread"
            st.rerun()


def _load_facts():
    try:
        return list_facts(), None
    except Exception as exc:
        return None, exc


st.set_page_config(
    page_title="Pet Memory Lab",
    page_icon=make_paw_icon(),
    layout="wide",
    initial_sidebar_state="collapsed",
)
_init_state()
st.markdown(theme_css(), unsafe_allow_html=True)

facts, load_error = _load_facts()
if st.session_state.screen == "lab":
    render_lab_link_back()
    render_memory_lab(facts, load_error)
else:
    render_thread(facts, load_error)
