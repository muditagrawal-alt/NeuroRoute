"""Helpers for OpenAI-style chat messages (string or multi-part content)."""

from typing import Any

Message = dict[str, Any]


def content_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    parts = []
    for part in content:
        if isinstance(part, dict) and part.get("type") == "text":
            parts.append(part.get("text", ""))
    return "\n".join(parts)


def has_image(messages: list[Message]) -> bool:
    for m in messages:
        content = m.get("content")
        if isinstance(content, list) and any(
            isinstance(p, dict) and p.get("type") == "image_url" for p in content
        ):
            return True
    return False


def has_audio(messages: list[Message]) -> bool:
    audio_types = {"input_audio", "audio_url", "audio", "input_audio_buffer"}
    return any(
        (isinstance(m.get("content"), list) and any(
            isinstance(p, dict) and p.get("type") in audio_types for p in m["content"]))
        or any(m.get(k) is not None for k in ("audio", "input_audio"))
        for m in messages
    )


def image_parts(messages: list[Message]) -> list[dict]:
    """Image content parts of the last user message (OpenAI `image_url` format)."""
    for m in reversed(messages):
        if m.get("role") == "user":
            content = m.get("content")
            if isinstance(content, list):
                return [p for p in content if isinstance(p, dict) and p.get("type") == "image_url"]
            return []
    return []


def audio_parts(messages: list[Message]) -> list[dict]:
    """Audio-bearing content parts from the latest user message."""
    audio_types = {"input_audio", "audio_url", "audio", "input_audio_buffer"}
    for m in reversed(messages):
        if m.get("role") == "user":
            content = m.get("content")
            if isinstance(content, list):
                return [p for p in content if isinstance(p, dict) and p.get("type") in audio_types]
            return []
    return []


def last_user_text(messages: list[Message]) -> str:
    for m in reversed(messages):
        if m.get("role") == "user":
            return content_text(m.get("content"))
    return ""


def routing_context(messages: list[Message], short_words: int = 15) -> str:
    """Text the router reasons about: the last user turn, plus the previous user turn when the last one
    is a short follow-up ("and for 5 years?", "now in Python"), which means little on its own."""
    turns = [content_text(m.get("content")) for m in messages if m.get("role") == "user"]
    if not turns:
        return ""
    last = turns[-1]
    if len(turns) >= 2 and len(last.split()) < short_words:
        return f"{turns[-2]}\n{last}"
    return last


def all_text(messages: list[Message]) -> str:
    return "\n".join(content_text(m.get("content")) for m in messages)


def estimate_tokens(text: str) -> int:
    # ~4 characters per token is close enough for routing and shadow costing.
    return max(1, len(text) // 4)


def with_system(messages: list[Message], system: str) -> list[Message]:
    """Prepend an extra system message, keeping any existing ones."""
    return [{"role": "system", "content": system}, *messages]
