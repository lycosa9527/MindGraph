"""Image parts for Chat Completions, Responses, Anthropic, and Gemini."""

from __future__ import annotations

import base64
from typing import Any


def openai_vision_messages(
    system: str,
    user_text: str,
    image_bytes: bytes,
    mime_type: str,
) -> list[dict[str, Any]]:
    """One system turn plus a user turn that carries the image."""
    mime = mime_type if mime_type.startswith("image/") else "image/jpeg"
    encoded = base64.b64encode(image_bytes).decode("ascii")
    url = f"data:{mime};base64,{encoded}"
    messages: list[dict[str, Any]] = []
    prompt = system.strip()
    if prompt:
        messages.append({"role": "system", "content": prompt})
    messages.append(
        {
            "role": "user",
            "content": [
                {"type": "text", "text": user_text},
                {"type": "image_url", "image_url": {"url": url}},
            ],
        }
    )
    return messages


def _data_url(url: str) -> tuple[str, str] | None:
    if not url.startswith("data:") or ";base64," not in url:
        return None
    header, payload = url.split(";base64,", 1)
    mime = header[5:] or "image/jpeg"
    if not payload:
        return None
    return mime, payload


def _image_url(block: dict[str, Any]) -> str:
    image = block.get("image_url")
    if isinstance(image, str):
        return image
    if isinstance(image, dict):
        url = image.get("url")
        if isinstance(url, str):
            return url
    return ""


def anthropic_content(content: Any) -> Any:
    """Keep a string, or map OpenAI image blocks onto Anthropic image blocks."""
    if not isinstance(content, list):
        return content if isinstance(content, str) else ""
    blocks: list[dict[str, Any]] = []
    for item in content:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "text" and isinstance(item.get("text"), str):
            blocks.append({"type": "text", "text": item["text"]})
            continue
        if item.get("type") != "image_url":
            continue
        parsed = _data_url(_image_url(item))
        if parsed is None:
            continue
        mime, payload = parsed
        blocks.append(
            {
                "type": "image",
                "source": {"type": "base64", "media_type": mime, "data": payload},
            }
        )
    return blocks


def gemini_parts(content: Any) -> list[dict[str, Any]]:
    """Map a chat message onto Gemini parts, including inline images."""
    if isinstance(content, str):
        return [{"text": content}] if content else []
    if not isinstance(content, list):
        return []
    parts: list[dict[str, Any]] = []
    for item in content:
        if isinstance(item, str) and item:
            parts.append({"text": item})
            continue
        if not isinstance(item, dict):
            continue
        text = item.get("text")
        if item.get("type") == "text" and isinstance(text, str) and text:
            parts.append({"text": text})
            continue
        if item.get("type") != "image_url":
            continue
        parsed = _data_url(_image_url(item))
        if parsed is None:
            continue
        mime, payload = parsed
        parts.append({"inline_data": {"mime_type": mime, "data": payload}})
    return parts


def responses_content(content: Any) -> Any:
    """Map a chat message onto Responses input text or input_image parts."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts: list[dict[str, Any]] = []
    for item in content:
        if not isinstance(item, dict):
            continue
        text = item.get("text")
        if item.get("type") == "text" and isinstance(text, str) and text:
            parts.append({"type": "input_text", "text": text})
            continue
        if item.get("type") != "image_url":
            continue
        url = _image_url(item)
        if url:
            parts.append({"type": "input_image", "image_url": url})
    return parts
