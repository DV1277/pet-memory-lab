from __future__ import annotations

import re

OVERLAP_WARNING = 0.8
LINK_STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "have",
    "has",
    "was",
    "are",
    "her",
    "his",
    "she",
    "they",
    "you",
    "your",
    "but",
    "not",
    "its",
    "our",
    "who",
    "what",
    "when",
    "where",
    "how",
}


def tokens(text: str) -> list[str]:
    """Searchable words and numbers. Single letters are ignored; digits stay."""
    found = re.findall(r"[^\W_]+", str(text).casefold())
    return [tok for tok in found if len(tok) >= 2 or tok.isdigit()]


def normalized_key(text: str) -> str:
    # Word order and single-letter subjects matter: "Luna likes Astro" is
    # different from "Astro likes Luna", and "I like tea" from "like tea".
    return " ".join(re.findall(r"[^\W_]+", str(text).casefold()))


def keyword_match(query: str, facts: list[dict]) -> list[dict]:
    """Rank facts by how many query words appear in the fact text.

    Repeated query words count once. A score of 0 is not a match.
    Identical wording is grouped so duplicate saves stay visible.
    """
    query_tokens = set(tokens(query))
    matches = []
    grouped: dict[str, dict] = {}
    for fact in facts:
        fact_text = str(fact.get("fact", ""))
        fact_tokens = set(tokens(fact_text))
        score = len(query_tokens & fact_tokens)
        if score <= 0:
            continue
        hit = {
            "id": fact.get("id", ""),
            "fact": fact_text,
            "score": score,
            "also_ids": [],
        }
        key = normalized_key(fact_text) or str(hit["id"])
        existing = grouped.get(key)
        if existing is None:
            grouped[key] = hit
            matches.append(hit)
        else:
            existing["also_ids"].append(hit["id"])
    matches.sort(key=lambda item: (-item["score"], str(item["id"])))
    return matches


def overlap_ratio(left: str, right: str) -> float:
    left_tokens = set(tokens(left))
    right_tokens = set(tokens(right))
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def closest_overlap(text: str, facts: list[dict], skip_id: str | None = None) -> dict | None:
    best = None
    best_score = 0.0
    for fact in facts:
        if skip_id is not None and str(fact.get("id")) == str(skip_id):
            continue
        score = overlap_ratio(text, str(fact.get("fact", "")))
        if score > best_score:
            best = fact
            best_score = score
    if best is None or best_score < OVERLAP_WARNING:
        return None
    return {"fact": best, "score": best_score}


def duplicate_of(text: str, facts: list[dict], skip_id: str | None = None) -> dict | None:
    key = normalized_key(text)
    if not key:
        return None
    for fact in facts:
        if skip_id is not None and str(fact.get("id")) == str(skip_id):
            continue
        if normalized_key(str(fact.get("fact", ""))) == key:
            return fact
    return None


def duplicate_groups(facts: list[dict]) -> list[list[dict]]:
    groups: dict[str, list[dict]] = {}
    for fact in facts:
        key = normalized_key(str(fact.get("fact", "")))
        if not key:
            continue
        groups.setdefault(key, []).append(fact)
    return [group for group in groups.values() if len(group) > 1]


def connected_memories(facts: list[dict]) -> list[tuple[str, list[dict]]]:
    """Words shared by at least two different memories."""
    buckets: dict[str, list[dict]] = {}
    for fact in facts:
        seen = set(tokens(str(fact.get("fact", ""))))
        for tok in seen:
            if len(tok) < 3 or tok.isdigit() or tok in LINK_STOPWORDS:
                continue
            buckets.setdefault(tok, []).append(fact)
    links = [(word, items) for word, items in buckets.items() if len(items) >= 2]
    links.sort(key=lambda item: (-len(item[1]), item[0]))
    return links


def short_label(hit: dict) -> str:
    text = " ".join(str(hit.get("fact", "")).split()) or "(empty)"
    if len(text) > 42:
        text = text[:39] + "..."
    prefix = str(hit.get("id", ""))[:8]
    return f"{text} ({prefix})" if prefix else text


def format_distance(value: object) -> str | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return f"{number:.3f}"
