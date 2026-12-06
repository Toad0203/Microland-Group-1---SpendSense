"""AI auto-categorise logic (Member 1). The screen is in categorise_page.py.

For claims with an empty category, the LLM suggests one from merchant + description.
The reviewer accepts or changes each suggestion; only then is it saved.

Safety checks on the AI output:
- the reply must be valid JSON (an array of {claim_id, category})
- each category must be one of the allowed categories, otherwise it is discarded
- claim_ids the AI made up are ignored
"""
import json
import os

import pandas as pd

from data_loader import update_categories

try:
    from llm_client import ask_llm  # shared client from Member 3: ask_llm(prompt: str) -> str
except ImportError:
    ask_llm = None


def _temporary_ask_llm(prompt: str) -> str:
    """TEMPORARY: used only until llm_client.py (Member 3) is in the repo. Delete after."""
    from openai import OpenAI

    client = OpenAI(
        base_url=os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/"),
        api_key=os.getenv("LLM_API_KEY"),
    )
    resp = client.chat.completions.create(
        model=os.getenv("LLM_MODEL", "gemini-2.5-flash"),
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
    )
    return resp.choices[0].message.content


def _call_llm(prompt: str) -> str:
    return ask_llm(prompt) if ask_llm else _temporary_ask_llm(prompt)


def build_prompt(claims: pd.DataFrame, categories: list[str]) -> str:
    lines = "\n".join(
        f"- {r.claim_id} | merchant: {r.merchant} | description: {r.description}"
        for r in claims.itertuples()
    )
    return (
        "You classify company expense claims into categories.\n"
        f"Allowed categories (use exactly one, spelled exactly as shown): {', '.join(categories)}\n"
        "For each claim below, choose the single best category from the merchant and description.\n"
        "Reply with ONLY a JSON array and no other text, in this format:\n"
        '[{"claim_id": "CLM0000", "category": "Meals"}]\n\n'
        f"Claims:\n{lines}"
    )


def parse_suggestions(reply: str, claim_ids: list[str], categories: list[str]) -> dict[str, str | None]:
    """Turn the LLM reply into {claim_id: category or None}. None = AI gave nothing usable."""
    # LLMs often wrap JSON in ```json fences or add a sentence: take the [...] part only
    start, end = reply.find("["), reply.rfind("]")
    if start == -1 or end == -1:
        raise ValueError("AI reply did not contain a JSON array")
    items = json.loads(reply[start:end + 1])

    lookup = {c.lower(): c for c in categories}  # case-insensitive match -> exact spelling
    result: dict[str, str | None] = {cid: None for cid in claim_ids}
    for item in items:
        if not isinstance(item, dict):
            continue
        cid = str(item.get("claim_id", "")).strip()
        cat = lookup.get(str(item.get("category", "")).strip().lower())
        if cid in result:  # ignore claim_ids the AI invented
            result[cid] = cat  # None if the category is not in the allowed list
    return result


def suggest_categories(claims: pd.DataFrame, categories: list[str]) -> dict[str, str | None]:
    """One LLM call for all uncategorised claims (saves rate limit vs one call per claim)."""
    reply = _call_llm(build_prompt(claims, categories))
    return parse_suggestions(reply, claims["claim_id"].tolist(), categories)


def save_reviewer_choices(rows: pd.DataFrame) -> int:
    """rows has columns claim_id, ai_suggestion, category (the reviewer's final pick).
    Saves every row with a category; records whether the reviewer kept the AI's pick.
    Returns how many were saved."""
    changes = {}
    for r in rows.itertuples():
        if r.category:  # skip rows the reviewer left blank
            source = "ai_accepted" if r.category == r.ai_suggestion else "manual"
            changes[r.claim_id] = (r.category, source)
    if changes:
        update_categories(changes)
    return len(changes)

