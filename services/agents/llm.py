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

# Groq retired the Llama 3.x models in late 2026; override these if Groq retires these too.
PRIMARY = os.getenv("TRIPMATE_LLM_MODEL", "openai/gpt-oss-120b")
FALLBACK = os.getenv("TRIPMATE_LLM_FALLBACK", "openai/gpt-oss-20b")
# gpt-oss models think before answering; "low" keeps that short so replies stay fast
# and the thinking does not eat the max_tokens budget.
REASONING_EFFORT = os.getenv("TRIPMATE_LLM_REASONING", "low")


def available() -> bool:
    return os.getenv("TRIPMATE_LLM", "on").lower() != "off" and bool(os.getenv("GROQ_API_KEY"))


def _client(model: str):
    from langchain_groq import ChatGroq

    extra = {"reasoning_effort": REASONING_EFFORT} if "gpt-oss" in model and REASONING_EFFORT else {}
    return ChatGroq(model=model, temperature=0.1, max_retries=1, timeout=45, **extra)


def chat(system: str, user: str, *, max_tokens: int = 4000) -> str | None:
    """Plain completion. Returns None when no LLM is configured or both models fail."""
    if not available():
        return None
    from langchain_core.messages import HumanMessage, SystemMessage

    for model in (PRIMARY, FALLBACK):
        try:
            msg = _client(model).bind(max_tokens=max_tokens).invoke([SystemMessage(system), HumanMessage(user)])
            if str(msg.content).strip():
                return str(msg.content)
            logger.warning("llm %s returned an empty reply", model)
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
