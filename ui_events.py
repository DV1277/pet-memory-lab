"""Pure validation for the browser-to-Streamlit submit contract."""

from collections.abc import Mapping, Sequence

MAX_MESSAGE_LENGTH = 4000
MAX_EVENT_ID_LENGTH = 128


def validate_submit_event(event, *, handled_ids: Sequence[str] = (), busy: bool = False):
    """Return a normalized event, or None without changing any state."""
    if busy or not isinstance(event, Mapping):
        return None
    if type(event.get("protocol")) is not int or event["protocol"] != 1:
        return None
    source = event.get("source")
    if event.get("type") != "submit" or not isinstance(source, str) or source not in {"text", "speech"}:
        return None
    event_id = event.get("event_id")
    message = event.get("text")
    if not isinstance(event_id, str) or not event_id.strip():
        return None
    if len(event_id) > MAX_EVENT_ID_LENGTH or event_id in handled_ids:
        return None
    if not isinstance(message, str) or not message.strip() or len(message) > MAX_MESSAGE_LENGTH:
        return None
    return {
        "protocol": 1, "event_id": event_id, "type": "submit",
        "source": event["source"], "text": message.strip(),
    }


def remember_event_id(event_id: str, handled_ids: Sequence[str] = (), *, limit: int = 128):
    """Return a bounded, deduplicated history; callers own session storage."""
    if limit < 1:
        raise ValueError("Event history limit must be positive.")
    history = list(dict.fromkeys(item for item in handled_ids if item != event_id))
    return (history + [event_id])[-limit:]
