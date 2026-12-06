"""Shared LLM client for SpendSense (Member 3).

Supports Gemini (primary, OpenAI-compatible endpoint) with automatic Groq
fallback when configured. Used by both ai_chat.py and categorisation.py.

Environment variables (.env):
- Primary: LLM_API_KEY (or GEMINI_API_KEY), LLM_BASE_URL, LLM_MODEL
- Groq fallback: GROQ_API_KEY (or LLM_FALLBACK_API_KEY),
  optional GROQ_BASE_URL / LLM_FALLBACK_BASE_URL, GROQ_MODEL / LLM_FALLBACK_MODEL
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv
from openai import OpenAI

DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash"
DEFAULT_GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"  # llama-3.3-70b-versatile is retired on Groq

_PLACEHOLDER_KEYS = {"", "your-api-key-here", "your_api_key_here", "changeme"}


class LLMConfigurationError(RuntimeError):
    """Raised when no valid LLM API key is configured."""


class LLMRequestError(RuntimeError):
    """Raised when all configured LLM providers fail."""


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    api_key: str
    base_url: str
    model: str


def _clean_key(raw: str | None) -> str:
    val = (raw or "").strip()
    return "" if val.lower() in _PLACEHOLDER_KEYS else val


def _sanitize_error(err: Exception, secrets: list[str]) -> str:
    msg = str(err)
    for secret in secrets:
        if secret and len(secret) > 4:
            msg = msg.replace(secret, "***")
    return msg


def get_provider_configs() -> list[ProviderConfig]:
    """Return ordered list of configured LLM providers (primary, then fallback)."""
    load_dotenv()
    configs: list[ProviderConfig] = []

    primary_key = _clean_key(os.getenv("LLM_API_KEY")) or _clean_key(os.getenv("GEMINI_API_KEY"))
    primary_url = (os.getenv("LLM_BASE_URL") or DEFAULT_GEMINI_BASE_URL).strip()
    primary_model = (os.getenv("LLM_MODEL") or DEFAULT_GEMINI_MODEL).strip()

    if primary_key:
        label = "Groq" if "groq.com" in primary_url.lower() else "Gemini"
        configs.append(ProviderConfig(label, primary_key, primary_url, primary_model))

    fallback_key = _clean_key(os.getenv("GROQ_API_KEY")) or _clean_key(os.getenv("LLM_FALLBACK_API_KEY"))
    fallback_url = (
        os.getenv("GROQ_BASE_URL")
        or os.getenv("LLM_FALLBACK_BASE_URL")
        or DEFAULT_GROQ_BASE_URL
    ).strip()
    fallback_model = (
        os.getenv("GROQ_MODEL")
        or os.getenv("LLM_FALLBACK_MODEL")
        or DEFAULT_GROQ_MODEL
    ).strip()

    if fallback_key:
        already_same = any(
            c.base_url == fallback_url and c.model == fallback_model and c.api_key == fallback_key
            for c in configs
        )
        if not already_same:
            label = "Groq" if not configs else "Groq (fallback)"
            configs.append(ProviderConfig(label, fallback_key, fallback_url, fallback_model))

    return configs


def is_llm_configured() -> bool:
    return bool(get_provider_configs())


def _call_provider(
    cfg: ProviderConfig,
    messages: list[dict[str, str]],
    temperature: float,
    timeout: float,
) -> str:
    client = OpenAI(base_url=cfg.base_url, api_key=cfg.api_key, timeout=timeout)
    resp = client.chat.completions.create(
        model=cfg.model,
        messages=messages,
        temperature=temperature,
    )
    content = resp.choices[0].message.content if resp.choices else None
    if not content or not content.strip():
        raise ValueError(f"{cfg.name} returned an empty response.")
    return content.strip()


def ask_llm_chat(
    messages: list[dict[str, str]],
    temperature: float = 0,
    timeout: float = 30.0,
) -> tuple[str, dict]:
    """Send chat messages to primary LLM, falling back to Groq if configured.

    Returns (reply_text, meta) where meta has provider, model, used_fallback, primary_error.
    """
    configs = get_provider_configs()
    if not configs:
        raise LLMConfigurationError(
            "No LLM API key is configured. Set LLM_API_KEY (and optional GROQ_API_KEY) in .env."
        )

    secrets = [c.api_key for c in configs]
    errors: list[str] = []

    for idx, cfg in enumerate(configs):
        try:
            text = _call_provider(cfg, messages, temperature=temperature, timeout=timeout)
            return text, {
                "provider": cfg.name,
                "model": cfg.model,
                "used_fallback": idx > 0,
                "primary_error": errors[0] if errors else None,
            }
        except Exception as exc:
            sanitized = _sanitize_error(exc, secrets)
            errors.append(f"{cfg.name} ({cfg.model}): {sanitized}")

    raise LLMRequestError(" | ".join(errors))


def ask_llm(
    prompt: str,
    system_prompt: str | None = None,
    temperature: float = 0,
) -> str:
    """Single-prompt helper used by categorisation.py and internal callers."""
    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    text, _ = ask_llm_chat(messages, temperature=temperature)
    return text

