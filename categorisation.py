"""AI auto-categorise (Member 1).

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
import streamlit as st

from data_loader import allowed_categories, get_claims, update_categories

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


# ---------- UI section (shown on the Upload & Overview page) ----------

def render_categorise_section() -> None:
    st.subheader("AI auto-categorise")
    df = get_claims()
    categories = allowed_categories(df)
    pending = df[df["category"] == ""]

    if pending.empty:
        st.success("Every claim has a category.")
    else:
        st.write(f"**{len(pending)}** claims have no category. Ask the AI for suggestions, "
                 "then accept or change each one before saving.")

        if st.button("Suggest categories with AI", type="primary"):
            with st.spinner("Asking the LLM..."):
                try:
                    st.session_state["ai_suggestions"] = suggest_categories(pending, categories)
                except Exception as e:  # network, rate limit, bad JSON...
                    st.error(f"AI unavailable: {e}. You can still pick categories by hand below.")

        suggestions = st.session_state.get("ai_suggestions", {})
        table = pending[["claim_id", "employee_name", "merchant", "description", "amount_inr"]].copy()
        table["ai_suggestion"] = table["claim_id"].map(lambda c: suggestions.get(c) or "")
        table["category"] = table["ai_suggestion"].replace("", None)

        edited = st.data_editor(
            table,
            hide_index=True,
            width="stretch",
            disabled=["claim_id", "employee_name", "merchant", "description", "amount_inr", "ai_suggestion"],
            column_config={
                "amount_inr": st.column_config.NumberColumn("amount (₹)", format="%d"),
                "ai_suggestion": st.column_config.TextColumn("AI suggestion"),
                "category": st.column_config.SelectboxColumn("Final category", options=categories),
            },
            key="categorise_editor",
        )

        if st.button("Save categories"):
            changes = {}
            for r in edited.itertuples():
                if r.category:  # skip rows the reviewer left blank
                    source = "ai_accepted" if r.category == r.ai_suggestion else "manual"
                    changes[r.claim_id] = (r.category, source)
            if changes:
                update_categories(changes)
                st.session_state.pop("ai_suggestions", None)
                st.success(f"Saved {len(changes)} categories.")
                st.rerun()
            else:
                st.warning("Pick a category for at least one claim first.")

    # Show what was filled in, so it's always visible which categories came from the AI
    filled = df[(df["original_category"] == "") & (df["category"] != "")]
    if not filled.empty:
        with st.expander(f"Categories filled in by the reviewer ({len(filled)})"):
            st.dataframe(
                filled[["claim_id", "merchant", "description", "category", "category_source"]],
                hide_index=True, width="stretch",
            )
