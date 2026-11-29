from __future__ import annotations

import html
import time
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

THINKING_PAUSE_SECONDS = 0.45
_COMPOSER = components.declare_component(
    "mic_composer",
    path=str(Path(__file__).resolve().parent / "components" / "mic_composer"),
)

THREAD_CSS = """
<style>
  header[data-testid="stHeader"],
  [data-testid="stSidebar"],
  [data-testid="collapsedControl"] { display: none; }
  div[data-testid="stMainBlockContainer"] {
    max-width: 720px;
    padding-top: 1.4rem;
    min-height: 100vh;
  }
  div[data-testid="stMainBlockContainer"] > div[data-testid="stVerticalBlock"] {
    min-height: calc(100vh - 3rem);
    display: flex;
    flex-direction: column;
  }
  .thread-title {
    font-size: 1.55rem;
    font-weight: 700;
    color: #3D2C29;
    margin: 0;
    line-height: 1.2;
  }
  .pet-row, .you-row { display: flex; margin: 0.4rem 0; }
  .you-row { justify-content: flex-end; }
  .pet-bubble, .you-bubble {
    max-width: 85%;
    padding: 0.65rem 0.9rem;
    line-height: 1.45;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
  .pet-bubble {
    background: #D7EDD4;
    color: #3D2C29;
    border-radius: 16px 16px 16px 4px;
  }
  .you-bubble {
    background: #E07A5F;
    color: #ffffff;
    border-radius: 16px 16px 4px 16px;
  }
  .thinking { letter-spacing: 0.18em; font-weight: 700; }
  div[data-testid="stLayoutWrapper"]:has(.thread-title) [data-testid="stHorizontalBlock"] {
    flex-wrap: nowrap !important;
    align-items: center;
  }
  div[data-testid="stLayoutWrapper"]:has(.thread-title) [data-testid="stColumn"] {
    min-width: 0 !important;
  }
  div[data-testid="stLayoutWrapper"]:has(.thread-title) [data-testid="stColumn"]:last-child {
    display: flex;
    justify-content: flex-end;
    align-items: center;
  }
  .st-key-mic_composer {
    margin-top: auto;
    position: sticky;
    bottom: 0;
    z-index: 20;
    background: #E7F4E4;
    padding-top: 0.75rem;
  }
</style>
"""

LAB_CSS = """
<style>
  header[data-testid="stHeader"],
  [data-testid="stSidebar"],
  [data-testid="collapsedControl"] { display: none; }
</style>
"""


class LiveBackend:
    def add_fact(self, fact):
        return add_fact(fact)

    def update_fact(self, fact_id, new_fact):
        return update_fact(fact_id, new_fact)

    def search_facts(self, question):
        return search_facts(question)

    def confirm_update(self, proposal):
        return confirm_update(proposal)


def _init_state() -> None:
    st.session_state.setdefault("screen", "thread")
    st.session_state.setdefault("messages", [])
    st.session_state.setdefault("phase", "idle")
    st.session_state.setdefault("incoming", None)
    st.session_state.setdefault("seen_nonce", "")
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
    if role == "pet":
        klass = "pet-bubble thinking" if thinking else "pet-bubble"
        st.markdown(
            f'<div class="pet-row"><div class="{klass}">{safe}</div></div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="you-row"><div class="you-bubble">{safe}</div></div>',
            unsafe_allow_html=True,
        )


def _last_pet() -> dict | None:
    for message in reversed(st.session_state.messages):
        if message.get("role") == "pet":
            return message
    return None


def _record_reply(reply) -> None:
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
    st.markdown(THREAD_CSS, unsafe_allow_html=True)
    title_col, link_col = st.columns([4, 2])
    with title_col:
        st.markdown('<p class="thread-title">Pet Memory Lab</p>', unsafe_allow_html=True)
    with link_col:
        if st.button("Memory lab", type="tertiary", key="open-lab"):
            st.session_state.screen = "lab"
            st.rerun()

    thinking = st.session_state.phase == "thinking" and st.session_state.incoming
    incoming = st.session_state.incoming or {}
    if thinking:
        _render_history(extra_user=str(incoming.get("bubble", "")), thinking=True)
    else:
        _render_history()
        if st.session_state.messages:
            last = st.session_state.messages[-1]
            if last.get("role") == "pet":
                _render_chips(last)

    event = _COMPOSER(
        placeholder=COMPOSER_PLACEHOLDER,
        listening_label=LISTENING_MARK,
        default=None,
        key="mic_composer",
    )
    if thinking:
        time.sleep(THINKING_PAUSE_SECONDS)
        _resolve_incoming(facts)
        st.rerun()

    if isinstance(event, dict):
        nonce = str(event.get("nonce") or "")
        if nonce and nonce != st.session_state.seen_nonce:
            st.session_state.seen_nonce = nonce
            _start_text(str(event.get("text") or ""))


def render_lab_link_back() -> None:
    st.markdown(LAB_CSS, unsafe_allow_html=True)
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

facts, load_error = _load_facts()
if st.session_state.screen == "lab":
    render_lab_link_back()
    render_memory_lab(facts, load_error)
else:
    render_thread(facts, load_error)
