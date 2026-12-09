"""LLM access (Groq) with a model fallback. Every caller must also work without it.

The LLM never decides whether a plan works: it only turns text into a draft
plan, proposes candidate fixes for the engine to verify, and writes summaries.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

logger = logging.getLogger("tripmate.llm")

PRIMARY = os.getenv("TRIPMATE_LLM_MODEL", "llama-3.3-70b-versatile")
FALLBACK = os.getenv("TRIPMATE_LLM_FALLBACK", "llama-3.1-8b-instant")


def available() -> bool:
    return os.getenv("TRIPMATE_LLM", "on").lower() != "off" and bool(os.getenv("GROQ_API_KEY"))


def _client(model: str):
    from langchain_groq import ChatGroq

    return ChatGroq(model=model, temperature=0.1, max_retries=1, timeout=45)


def chat(system: str, user: str, *, max_tokens: int = 4000) -> str | None:
    """Plain completion. Returns None when no LLM is configured or both models fail."""
    if not available():
        return None
    from langchain_core.messages import HumanMessage, SystemMessage

    for model in (PRIMARY, FALLBACK):
        try:
            msg = _client(model).bind(max_tokens=max_tokens).invoke([SystemMessage(system), HumanMessage(user)])
            return str(msg.content)
        except Exception as e:  # noqa: BLE001
            logger.warning("llm %s failed: %s", model, e)
    return None


def extract_json(text: str | None) -> Any:
    if not text:
        return None
    m = re.search(r"```(?:json)?\s*(.+?)```", text, re.S)
    raw = m.group(1) if m else text
    start = min((i for i in (raw.find("{"), raw.find("[")) if i >= 0), default=-1)
    if start < 0:
        return None
    end = max(raw.rfind("}"), raw.rfind("]"))
    try:
        return json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return None


def chat_json(system: str, user: str, *, max_tokens: int = 4000) -> Any:
    return extract_json(chat(system + "\nReply with JSON only.", user, max_tokens=max_tokens))
