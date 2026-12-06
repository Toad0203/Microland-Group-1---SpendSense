"""Screen 1: Upload & Overview (Member 1).

Load the CSV, show total claims, total amount, date range,
empty-category and duplicate counts, and a preview table.
"""
import streamlit as st

from categorisation import render_categorise_section
from data_loader import SAMPLE_CSV, format_inr, get_claims, load_csv, save_claims

st.title("Upload & Overview")

# ---------- load data ----------
# Loading only happens on a button click: Streamlit reruns this script on every
# interaction, and we don't want to overwrite saved categories/reviews each time.
col_upload, col_sample = st.columns([3, 1])
with col_upload:
    uploaded = st.file_uploader("Upload expense_claims.csv", type="csv")
    load_upload = st.button("Load uploaded file", disabled=uploaded is None)
with col_sample:
    st.write("")
    st.write("")
    load_sample = st.button("Load sample data")

if load_upload or load_sample:
    try:
        new_df = load_csv(uploaded if load_upload else SAMPLE_CSV)
        save_claims(new_df, reset_reviews=True)  # new data -> old review decisions no longer apply
        st.session_state.pop("ai_suggestions", None)
        st.success(f"Loaded {len(new_df)} claims.")
    except ValueError as e:
        st.error(f"Could not load file: {e}")

df = get_claims()
if df.empty:
    st.info("Upload the claims CSV or click **Load sample data** to begin.")
    st.stop()

# ---------- summary numbers ----------
originally_empty = int((df["original_category"] == "").sum())
still_empty = int((df["category"] == "").sum())
duplicates = int(df["is_duplicate"].sum())

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Total claims", len(df))
m2.metric("Total amount", format_inr(df["amount_inr"].sum()))
m3.metric("Date range", f"{df['claim_date'].min()} to {df['claim_date'].max()}")
m4.metric("Empty categories", originally_empty,
          delta=f"{still_empty} still to categorise" if still_empty else "all filled",
          delta_color="inverse" if still_empty else "normal")
m5.metric("Duplicates", duplicates)

st.caption(f"{df['employee_id'].nunique()} employees · {df['department'].nunique()} departments")

# ---------- duplicates ----------
if duplicates:
    with st.expander(f"Duplicate claims ({duplicates})"):
        st.caption("Same employee, date, merchant and amount. The earliest claim_id is treated "
                   "as the original; the copies are listed here.")
        st.dataframe(
            df[df["is_duplicate"]][["claim_id", "duplicate_of", "employee_name", "claim_date",
                                    "merchant", "amount_inr"]],
            hide_index=True, width="stretch",
        )

# ---------- AI categorise ----------
render_categorise_section()

# ---------- preview ----------
st.subheader("Preview")
st.dataframe(
    df[["claim_id", "employee_name", "department", "claim_date", "category",
        "merchant", "description", "amount_inr", "payment_mode", "is_duplicate"]],
    hide_index=True,
    width="stretch",
    height=400,
    column_config={"amount_inr": st.column_config.NumberColumn("amount (₹)", format="%d")},
)
