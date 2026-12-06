"""Screen: AI Categorise (Member 1).

Claims that arrived with no category get a suggestion from the LLM.
The reviewer accepts or changes each one; nothing is saved until they click Save.
"""
import streamlit as st

from categorisation import save_reviewer_choices, suggest_categories
from data_loader import allowed_categories, require_claims

SOURCE_LABELS = {"ai_accepted": "AI suggestion accepted", "manual": "Chosen by reviewer"}

st.title("AI Categorise")
st.markdown(
    "Some claims arrive from the expense system **without a category**. The category matters "
    "because policy limits depend on it: a ₹1,800 Swiggy dinner is only over the limit "
    "once it is marked as **Meals** (limit ₹1,500)."
)
st.markdown(
    "Here the AI reads each claim's **merchant** and **description** and suggests a category. "
    "**You make the final decision.** Nothing is saved until you click **Save categories**."
)

df = require_claims()
categories = allowed_categories(df)
pending = df[df["category"] == ""]

# a message from the previous run (st.rerun clears anything shown before it)
if msg := st.session_state.pop("categorise_msg", None):
    st.success(msg)

if pending.empty:
    st.success("Every claim has a category. Nothing to do here.")
else:
    # ---------- Step 1 ----------
    st.header(f"1. Get AI suggestions for {len(pending)} claims")
    st.caption("Sends the merchant and description of these claims to the LLM in one request. "
               "The AI may only choose from the categories already used in the data: "
               + ", ".join(categories) + ".")

    if st.button("Suggest categories with AI", type="primary"):
        with st.spinner("Asking the AI..."):
            try:
                st.session_state["ai_suggestions"] = suggest_categories(pending, categories)
                st.session_state["suggest_round"] = st.session_state.get("suggest_round", 0) + 1
            except Exception as e:  # network error, rate limit, bad JSON...
                hint = ("Check LLM_MODEL in .env: the model name may be wrong or retired."
                        if "404" in str(e) else
                        "Check LLM_API_KEY in .env." if "401" in str(e) or "403" in str(e) else
                        "The free-tier rate limit was hit; wait a minute and retry."
                        if "429" in str(e) else "")
                st.error(f"The AI is unavailable right now ({e}). {hint} You can still choose "
                         "categories by hand in step 2.")

    suggestions = st.session_state.get("ai_suggestions", {})
    no_answer = [c for c in pending["claim_id"] if suggestions and not suggestions.get(c)]
    if no_answer:
        st.info(f"The AI gave no valid category for {', '.join(no_answer)}. "
                "Please choose one by hand.")

    # ---------- Step 2 ----------
    st.header("2. Check each suggestion")
    st.caption("The **Final category** column is pre-filled with the AI's suggestion. "
               "Click a cell to change it if the AI got it wrong. Leave it blank to decide later.")

    table = pending[["claim_id", "employee_name", "merchant", "description", "amount_inr"]].copy()
    table["ai_suggestion"] = table["claim_id"].map(lambda c: suggestions.get(c) or "")
    table["category"] = table["ai_suggestion"].replace("", None)

    edited = st.data_editor(
        table,
        hide_index=True,
        width="stretch",
        disabled=["claim_id", "employee_name", "merchant", "description", "amount_inr",
                  "ai_suggestion"],
        column_config={
            "claim_id": "Claim",
            "employee_name": "Employee",
            "merchant": "Merchant",
            "description": "Description",
            "amount_inr": st.column_config.NumberColumn("Amount (₹)", format="%d"),
            "ai_suggestion": st.column_config.TextColumn("AI suggestion"),
            "category": st.column_config.SelectboxColumn(
                "Final category ✏️", options=categories,
                help="Your decision. Pre-filled with the AI suggestion."),
        },
        # new key after each AI round so the table shows the fresh suggestions
        key=f"categorise_editor_{st.session_state.get('suggest_round', 0)}",
    )

    # ---------- Step 3 ----------
    st.header("3. Save")
    chosen = int(edited["category"].notna().sum())
    st.caption(f"{chosen} of {len(edited)} claims have a final category and will be saved. "
               "Saved categories are used by every other page (dashboard, policy checks, chat).")
    if st.button("Save categories", type="primary", disabled=chosen == 0):
        saved = save_reviewer_choices(edited)
        st.session_state.pop("ai_suggestions", None)
        st.session_state["categorise_msg"] = f"Saved {saved} categories."
        st.rerun()

# ---------- history ----------
filled = df[(df["original_category"] == "") & (df["category"] != "")]
if not filled.empty:
    st.header("Already categorised")
    st.caption("Claims that arrived without a category and have been filled in, "
               "with who made the final choice.")
    view = filled[["claim_id", "merchant", "description", "category", "category_source"]].copy()
    view["category_source"] = view["category_source"].map(SOURCE_LABELS).fillna("")
    st.dataframe(view, hide_index=True, width="stretch",
                 column_config={"claim_id": "Claim", "merchant": "Merchant",
                                "description": "Description", "category": "Category",
                                "category_source": "Decided by"})
