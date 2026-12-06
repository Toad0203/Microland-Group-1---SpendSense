"""Screen 1: Upload & Overview (Member 1).

Load the CSV, show total claims, total amount, date range,
empty-category and duplicate counts, and a preview table.
"""
import streamlit as st

from data_loader import (SAMPLE_CSV, format_inr, get_claims, get_load_info, load_csv,
                         save_claims)

st.title("Upload & Overview")
st.markdown(
    "**Start here.** This page loads the month's expense claims and gives you a quick "
    "health check: how many claims there are, how much money they add up to, and what "
    "needs fixing before review."
)


# ---------- Step 1: load data ----------

def load_controls() -> None:
    """Upload / sample buttons. Loading only happens on a click: Streamlit reruns this
    script on every interaction, and we must not overwrite saved work each time."""
    col_upload, col_sample = st.columns([3, 1])
    with col_upload:
        uploaded = st.file_uploader(
            "Upload the expense claims CSV exported from the expense system",
            type="csv",
            help="Needs these columns: claim_id, employee_id, employee_name, department, "
                 "claim_date, category, merchant, description, amount_inr, payment_mode",
        )
        load_upload = st.button("Load uploaded file", disabled=uploaded is None, type="primary")
    with col_sample:
        st.write("No file to hand?")
        load_sample = st.button("Load sample data",
                                help="Loads expense_claims.csv from the data pack (156 claims)")

    if load_upload or load_sample:
        try:
            source = uploaded.name if load_upload else "expense_claims.csv (sample data)"
            new_df = load_csv(uploaded if load_upload else SAMPLE_CSV)
            # new data -> old categories and review decisions no longer apply
            save_claims(new_df, reset_reviews=True, source=source)
            st.session_state.pop("ai_suggestions", None)
            st.success(f"Loaded {len(new_df)} claims from {source}.")
        except ValueError as e:
            st.error(f"Could not load this file: {e}")


st.header("1. Load claims")
info = get_load_info()
if get_claims().empty:
    load_controls()
else:
    st.write(f"Currently loaded: **{info['source'] or 'claims file'}**"
             + (f" (loaded {info['loaded_at']})" if info["loaded_at"] else ""))
    with st.expander("Load a different file"):
        st.warning("Loading a new file **replaces** the current claims and clears all "
                   "categories you set and all Approve/Reject decisions.")
        load_controls()

df = get_claims()
if df.empty:
    st.info("Upload the claims CSV or click **Load sample data** to begin.")
    st.stop()


# ---------- Step 2: summary ----------

originally_empty = int((df["original_category"] == "").sum())
still_empty = int((df["category"] == "").sum())
duplicates = int(df["is_duplicate"].sum())

st.header("2. Summary")
st.caption("Key numbers for everything that was loaded. Hover over the ⓘ for how each is counted.")

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Total claims", len(df), help="Number of rows in the file, duplicates included.")
m2.metric("Total amount", format_inr(df["amount_inr"].sum()),
          help="Sum of amount_inr across all claims, duplicates included.")
m3.metric("Date range", f"{df['claim_date'].min()} → {df['claim_date'].max()}",
          help="Earliest and latest claim_date in the file.")
m4.metric("Empty categories", originally_empty,
          help="Claims that arrived with no category in the CSV. "
               "Fill them on the AI Categorise page.")
m5.metric("Duplicates", duplicates,
          help="Claims with the same employee, date, merchant and amount as an earlier claim. "
               "The first one is treated as the original; only the copies are counted.")

st.caption(f"{df['employee_id'].nunique()} employees · {df['department'].nunique()} departments · "
           f"{df['month'].nunique()} months")
if duplicates:
    dup_amount = df.loc[df["is_duplicate"], "amount_inr"].sum()
    st.caption(f"Totals include the {duplicates} duplicate copies ({format_inr(dup_amount)}), "
               "exactly as in the file. They stay in until a reviewer rejects them on Policy Review.")


# ---------- Step 3: what needs attention ----------

st.header("3. Needs your attention")
if still_empty:
    st.warning(f"**{still_empty} of {originally_empty} claims still have no category.** "
               "Policy limits depend on the category (for example, Meals are capped at ₹1,500), "
               "so fill these in before reviewing.")
    st.page_link("categorise_page.py", label="Go to AI Categorise →")
elif originally_empty:
    st.success(f"All {originally_empty} claims that arrived without a category have now been "
               "categorised.")

if duplicates:
    st.warning(f"**{duplicates} claims look like duplicates** of an earlier claim. "
               "They will be flagged for review on the Policy Review page.")
    with st.expander(f"See the {duplicates} duplicate claims"):
        st.caption("Each row is a copy. 'Duplicate of' shows the original claim it matches.")
        st.dataframe(
            df[df["is_duplicate"]][["claim_id", "duplicate_of", "employee_name", "claim_date",
                                    "merchant", "amount_inr"]],
            hide_index=True, width="stretch",
            column_config={
                "claim_id": "Claim",
                "duplicate_of": "Duplicate of",
                "employee_name": "Employee",
                "claim_date": "Date",
                "merchant": "Merchant",
                "amount_inr": st.column_config.NumberColumn("Amount (₹)", format="%d"),
            },
        )

if not still_empty and not duplicates:
    st.success("Nothing needs attention. The data is ready for review.")


# ---------- Step 4: preview ----------

st.header("4. Preview of all claims")
st.caption("Every loaded claim. Click a column header to sort. Hover over the table and use the "
           "search icon (top right) to find a claim. For filters and claim details, use "
           "Claims Explorer.")
preview = df[["claim_id", "employee_name", "department", "claim_date", "category",
              "merchant", "description", "amount_inr", "payment_mode", "is_duplicate"]].copy()
preview["category"] = preview["category"].replace("", "— missing —")
st.dataframe(
    preview,
    hide_index=True,
    width="stretch",
    height=400,
    column_config={
        "claim_id": "Claim",
        "employee_name": "Employee",
        "department": "Department",
        "claim_date": "Date",
        "category": "Category",
        "merchant": "Merchant",
        "description": "Description",
        "amount_inr": st.column_config.NumberColumn("Amount (₹)", format="%d"),
        "payment_mode": "Paid by",
        "is_duplicate": st.column_config.CheckboxColumn("Duplicate?"),
    },
)
