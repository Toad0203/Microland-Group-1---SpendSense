"""Screen: Policy Review (Member 3).

Checks all loaded claims against SpendSense expense policy rules:
- Meals limit: ₹1,500 per claim
- Travel - Local limit: ₹3,000 per claim
- Hotel limit: ₹6,000 per night (inspects stay nights; flags uncertainty if unavailable)
- Finance review required above ₹25,000
- Duplicate detection (employee_id + claim_date + merchant + amount_inr)

Multiple flags can apply to a single claim. Reviewer decisions (Approve/Reject
with comments) persist across page refreshes via data_loader.save_review().
"""
from __future__ import annotations

import re

import pandas as pd
import streamlit as st

from data_loader import (
    find_duplicates,
    format_inr,
    get_reviews,
    require_claims,
    save_review,
)
from spend_data import ClaimFlag

MEALS_LIMIT_INR = 1500
LOCAL_TRAVEL_LIMIT_INR = 3000
HOTEL_LIMIT_PER_NIGHT_INR = 6000
FINANCE_REVIEW_LIMIT_INR = 25000

_WORD_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}

_NIGHT_DIGIT_RE = re.compile(r"\b(\d+)\s*-?\s*(?:nights?|nts?)\b", re.IGNORECASE)
_NIGHT_KV_RE = re.compile(r"\bnights?\s*[:=-]\s*(\d+)\b", re.IGNORECASE)
_NIGHT_WORD_RE = re.compile(
    r"\b(" + "|".join(_WORD_NUMBERS.keys()) + r")\s*-?\s*nights?\b",
    re.IGNORECASE,
)


def extract_hotel_nights(description: str) -> int | None:
    """Extract number of hotel nights from stay description, or None if unavailable."""
    if not description:
        return None
    text = str(description).strip()
    for pattern in (_NIGHT_DIGIT_RE, _NIGHT_KV_RE):
        match = pattern.search(text)
        if match:
            nights = int(match.group(1))
            return nights if nights > 0 else None
    word_match = _NIGHT_WORD_RE.search(text)
    if word_match:
        return _WORD_NUMBERS[word_match.group(1).lower()]
    return None


def evaluate_claim_policy(claim: dict | pd.Series) -> list[dict]:
    """Evaluate all policy rules for a single claim. Returns a list of flag dicts."""
    flags: list[dict] = []
    category = str(claim.get("category", "") or "").strip()
    amount_inr = int(claim.get("amount_inr", 0))
    description = str(claim.get("description", "") or "").strip()
    is_duplicate = bool(claim.get("is_duplicate", False))
    duplicate_of = str(claim.get("duplicate_of", "") or "").strip()

    if category == "Meals" and amount_inr > MEALS_LIMIT_INR:
        flags.append({
            "code": "meals_limit",
            "label": "Meals Limit",
            "reason": (
                f"Meals limit exceeded ({format_inr(amount_inr)} > "
                f"{format_inr(MEALS_LIMIT_INR)} per claim)"
            ),
            "related_claim_ids": (),
        })

    if category == "Travel - Local" and amount_inr > LOCAL_TRAVEL_LIMIT_INR:
        flags.append({
            "code": "local_travel_limit",
            "label": "Local Travel Limit",
            "reason": (
                f"Local travel limit exceeded ({format_inr(amount_inr)} > "
                f"{format_inr(LOCAL_TRAVEL_LIMIT_INR)} per claim)"
            ),
            "related_claim_ids": (),
        })

    if category == "Hotel":
        nights = extract_hotel_nights(description)
        if nights is None:
            if amount_inr > HOTEL_LIMIT_PER_NIGHT_INR:
                detail = (
                    f"Hotel stay nights unavailable in description — cannot verify "
                    f"{format_inr(HOTEL_LIMIT_PER_NIGHT_INR)}/night limit "
                    f"(claim total {format_inr(amount_inr)})"
                )
            else:
                detail = (
                    f"Hotel stay nights unavailable in description — verify stay duration "
                    f"against {format_inr(HOTEL_LIMIT_PER_NIGHT_INR)}/night limit "
                    f"(claim total {format_inr(amount_inr)})"
                )
            flags.append({
                "code": "hotel_nights_uncertain",
                "label": "Hotel Nights Uncertain",
                "reason": detail,
                "related_claim_ids": (),
            })
        else:
            per_night = amount_inr / nights
            if amount_inr > HOTEL_LIMIT_PER_NIGHT_INR * nights:
                night_word = "night" if nights == 1 else "nights"
                flags.append({
                    "code": "hotel_limit",
                    "label": "Hotel Limit",
                    "reason": (
                        f"Hotel limit exceeded ({format_inr(per_night)}/night for "
                        f"{nights} {night_word} > {format_inr(HOTEL_LIMIT_PER_NIGHT_INR)}/night)"
                    ),
                    "related_claim_ids": (),
                })

    if amount_inr > FINANCE_REVIEW_LIMIT_INR:
        flags.append({
            "code": "finance_review",
            "label": "Finance Review (>₹25,000)",
            "reason": (
                f"High-value claim requires Finance review "
                f"({format_inr(amount_inr)} > {format_inr(FINANCE_REVIEW_LIMIT_INR)})"
            ),
            "related_claim_ids": (),
        })

    if is_duplicate:
        dup_ref = f" of {duplicate_of}" if duplicate_of else ""
        flags.append({
            "code": "duplicate",
            "label": "Duplicate",
            "reason": (
                f"Potential duplicate{dup_ref} "
                "(matches employee_id, claim_date, merchant & amount_inr)"
            ),
            "related_claim_ids": (duplicate_of,) if duplicate_of else (),
        })

    return flags


def evaluate_claims_policy(df: pd.DataFrame) -> pd.DataFrame:
    """Evaluate policy flags across a claims DataFrame.

    Returns a copy of df with flag_count, flag_labels, flag_reasons, and flags_detail.
    """
    if df.empty:
        out = df.copy()
        out["flag_count"] = pd.Series(dtype="int64")
        out["flag_labels"] = pd.Series(dtype="object")
        out["flag_reasons"] = pd.Series(dtype="object")
        out["flags_detail"] = pd.Series(dtype="object")
        return out

    work = df.copy()
    if "is_duplicate" not in work.columns or "duplicate_of" not in work.columns:
        work = find_duplicates(work)

    details: list[list[dict]] = []
    counts: list[int] = []
    labels: list[str] = []
    reasons: list[str] = []

    for row in work.to_dict(orient="records"):
        row_flags = evaluate_claim_policy(row)
        details.append(row_flags)
        counts.append(len(row_flags))
        labels.append(", ".join(f["label"] for f in row_flags))
        reasons.append(" | ".join(f["reason"] for f in row_flags))

    work["flags_detail"] = details
    work["flag_count"] = counts
    work["flag_labels"] = labels
    work["flag_reasons"] = reasons
    return work


def build_flags_by_claim(df: pd.DataFrame) -> dict[str, list[ClaimFlag]]:
    """Map claim_id -> list[ClaimFlag] for spend_data.load_screen_data integration."""
    evaluated = evaluate_claims_policy(df)
    return {
        row["claim_id"]: [
            ClaimFlag(
                title=f["label"],
                reason=f["reason"],
                related_claim_ids=tuple(f.get("related_claim_ids", ())),
            )
            for f in row["flags_detail"]
        ]
        for row in evaluated.to_dict(orient="records")
    }


def attach_review_status(flagged_df: pd.DataFrame, reviews: dict) -> pd.DataFrame:
    """Attach persisted review_status, reviewer_comment, and reviewed_at columns."""
    out = flagged_df.copy()
    statuses = []
    comments = []
    updated_ats = []
    for cid in out["claim_id"]:
        entry = reviews.get(cid)
        if entry and entry.get("status") in ("Approved", "Rejected"):
            statuses.append(entry["status"])
            comments.append(entry.get("comment", ""))
            updated_ats.append(entry.get("updated_at", ""))
        else:
            statuses.append("Pending")
            comments.append("")
            updated_ats.append("")
    out["review_status"] = statuses
    out["reviewer_comment"] = comments
    out["reviewed_at"] = updated_ats
    return out


def compute_review_counts(flagged_df: pd.DataFrame) -> dict[str, int]:
    """Return total, Pending, Approved, and Rejected counts for flagged claims."""
    if flagged_df.empty:
        return {"total": 0, "Pending": 0, "Approved": 0, "Rejected": 0}
    counts = flagged_df["review_status"].value_counts().to_dict()
    return {
        "total": len(flagged_df),
        "Pending": int(counts.get("Pending", 0)),
        "Approved": int(counts.get("Approved", 0)),
        "Rejected": int(counts.get("Rejected", 0)),
    }


def render_page() -> None:
    st.title("Policy Review")
    st.markdown(
        "Review claims that break company expense policy, exceed high-value thresholds, "
        "have uncertain hotel stay durations, or appear to be duplicates."
    )

    with st.expander("Policy rules checked"):
        st.markdown(
            f"- **Meals**: max {format_inr(MEALS_LIMIT_INR)} per claim\n"
            f"- **Travel - Local**: max {format_inr(LOCAL_TRAVEL_LIMIT_INR)} per claim\n"
            f"- **Hotel**: max {format_inr(HOTEL_LIMIT_PER_NIGHT_INR)} per night "
            "(flags uncertainty if number of nights is unavailable)\n"
            f"- **Finance review**: any claim above {format_inr(FINANCE_REVIEW_LIMIT_INR)}\n"
            "- **Duplicates**: matching `employee_id`, `claim_date`, `merchant`, and `amount_inr`"
        )

    df = require_claims()

    still_empty = int((df["category"] == "").sum())
    if still_empty:
        st.warning(
            f"**{still_empty} claims still have no category.** "
            "Category-based limits (Meals, Travel - Local, Hotel) apply only after a category is set."
        )
        try:
            st.page_link("categorise_page.py", label="Go to AI Categorise →")
        except Exception:
            st.caption("Open **AI Categorise** from the sidebar to fill missing categories.")

    if msg := st.session_state.pop("policy_review_msg", None):
        st.success(msg)

    evaluated = evaluate_claims_policy(df)
    flagged = evaluated[evaluated["flag_count"] > 0].copy()
    reviews = get_reviews()
    flagged = attach_review_status(flagged, reviews)

    counts = compute_review_counts(flagged)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Flagged claims", counts["total"])
    c2.metric("Pending", counts["Pending"])
    c3.metric("Approved", counts["Approved"])
    c4.metric("Rejected", counts["Rejected"])

    if flagged.empty:
        st.success("No policy violations, uncertainties, or duplicates found in the loaded claims.")
        return

    # ---------- Filters & Table ----------
    st.header("1. Flagged claims")
    f_col1, f_col2 = st.columns(2)
    with f_col1:
        status_filter = st.selectbox(
            "Filter by review status",
            ["All", "Pending", "Approved", "Rejected"],
            index=0,
        )
    with f_col2:
        all_labels = sorted({
            f["label"]
            for flags_list in flagged["flags_detail"]
            for f in flags_list
        })
        flag_filter = st.selectbox(
            "Filter by policy flag",
            ["All"] + all_labels,
            index=0,
        )

    filtered = flagged.copy()
    if status_filter != "All":
        filtered = filtered[filtered["review_status"] == status_filter]
    if flag_filter != "All":
        filtered = filtered[
            filtered["flags_detail"].map(lambda fl: any(f["label"] == flag_filter for f in fl))
        ]

    if filtered.empty:
        st.info("No flagged claims match the selected filters.")
    else:
        table = filtered[[
            "claim_id", "employee_name", "department", "claim_date", "category",
            "merchant", "amount_inr", "flag_count", "flag_labels", "flag_reasons",
            "review_status", "reviewer_comment",
        ]].copy()
        table["category"] = table["category"].replace("", "— missing —")
        st.dataframe(
            table,
            hide_index=True,
            width="stretch",
            height=340,
            column_config={
                "claim_id": "Claim",
                "employee_name": "Employee",
                "department": "Department",
                "claim_date": "Date",
                "category": "Category",
                "merchant": "Merchant",
                "amount_inr": st.column_config.NumberColumn("Amount (₹)", format="%d"),
                "flag_count": st.column_config.NumberColumn("Flags", format="%d"),
                "flag_labels": "Policy Flags",
                "flag_reasons": "Reasons",
                "review_status": "Status",
                "reviewer_comment": "Reviewer Comment",
            },
        )

    # ---------- Reviewer Decision ----------
    st.header("2. Review decision")
    status_order = {"Pending": 0, "Rejected": 1, "Approved": 2}
    ordered = flagged.assign(_order=flagged["review_status"].map(status_order)).sort_values(
        ["_order", "claim_date", "claim_id"]
    )
    claim_ids = ordered["claim_id"].tolist()
    row_by_id = {r["claim_id"]: r for r in ordered.to_dict(orient="records")}

    def _format_option(cid: str) -> str:
        r = row_by_id[cid]
        cat = r["category"] or "Uncategorised"
        return (
            f"{cid} — {r['employee_name']} | {cat} | "
            f"{format_inr(r['amount_inr'])} | {r['flag_count']} flag(s) [{r['review_status']}]"
        )

    selected_id = st.selectbox(
        "Select a flagged claim to review",
        claim_ids,
        format_func=_format_option,
    )
    claim = row_by_id[selected_id]

    left, right = st.columns([3, 2])
    with left:
        st.subheader(f"{claim['claim_id']} — {claim['employee_name']} ({claim['employee_id']})")
        st.write(
            f"**Department:** {claim['department']} · "
            f"**Date:** {claim['claim_date']} · "
            f"**Category:** {claim['category'] or '— missing —'} · "
            f"**Paid by:** {claim['payment_mode']}"
        )
        st.write(
            f"**Merchant:** {claim['merchant']} · "
            f"**Amount:** {format_inr(claim['amount_inr'])} · "
            f"**Current status:** `{claim['review_status']}`"
        )
        st.write(f"**Description:** {claim['description']}")

        st.markdown("**Triggered policy flags:**")
        for flag in claim["flags_detail"]:
            st.markdown(f"- **{flag['label']}**: {flag['reason']}")

        if claim.get("is_duplicate") and claim.get("duplicate_of"):
            orig = df[df["claim_id"] == claim["duplicate_of"]]
            if not orig.empty:
                o = orig.iloc[0]
                st.caption(
                    f"Original claim {o['claim_id']}: {o['employee_name']} · {o['claim_date']} · "
                    f"{o['merchant']} · {format_inr(o['amount_inr'])}"
                )

    with right:
        if claim["reviewed_at"]:
            st.caption(f"Last updated: {claim['reviewed_at']}")
        comment = st.text_area(
            "Reviewer comment",
            value=claim["reviewer_comment"],
            key=f"review_comment_{selected_id}",
            placeholder="Add a note explaining approval or rejection...",
            height=120,
        )
        btn_approve, btn_reject = st.columns(2)
        with btn_approve:
            if st.button("Approve", key=f"approve_{selected_id}", type="primary", width="stretch"):
                save_review(selected_id, "Approved", comment.strip())
                st.session_state["policy_review_msg"] = f"Saved decision: {selected_id} marked as Approved."
                st.rerun()
        with btn_reject:
            if st.button("Reject", key=f"reject_{selected_id}", width="stretch"):
                save_review(selected_id, "Rejected", comment.strip())
                st.session_state["policy_review_msg"] = f"Saved decision: {selected_id} marked as Rejected."
                st.rerun()


# Render only when Streamlit runs this file as a page, not when another page imports it
# (claims_explorer.py imports build_flags_by_claim from policy_review.py).
if __name__ == "__main__":
    render_page()

