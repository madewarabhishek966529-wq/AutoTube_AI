"""LLM provider chain — Gemini → Groq → OpenRouter → Ollama (doc 03)."""

import json
import os
import re
from typing import Any, Dict

from openai import OpenAI

PROVIDERS = [
    ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY", "GEMINI_MODEL"),
    ("groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY", "GROQ_MODEL"),
    ("openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", "OPENROUTER_MODEL"),
    ("ollama", "http://localhost:11434/v1", None, "OLLAMA_MODEL"),
]

from .config import settings


def _get_env(name: str) -> str:
    return getattr(settings, name, "")


def _strip_code_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE | re.MULTILINE)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def chat_json(system: str, user: str, temperature: float = 0.7) -> Dict[str, Any]:
    """Chat completion that returns parsed JSON, trying providers in order."""
    last_error = None
    for name, base, key_env, model_env in PROVIDERS:
        key = _get_env(key_env) if key_env else "ollama"
        model = _get_env(model_env)
        if not key or not model:
            continue
        try:
            client = OpenAI(base_url=base, api_key=key, timeout=90)
            response = client.chat.completions.create(
                model=model,
                temperature=temperature,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
            content = response.choices[0].message.content or ""
            content = _strip_code_fences(content)
            return json.loads(content)
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            continue
    raise RuntimeError(f"all LLM providers failed: {last_error}")