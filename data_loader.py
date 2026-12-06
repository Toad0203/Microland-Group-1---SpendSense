"""Shared data layer for SpendSense (Member 1).

Every page reads claims through get_claims() and never reads the CSV directly.
That way all screens see the same data, including AI-filled categories.

Storage: one JSON file (data/store.json) so data survives a page refresh.
    {"claims": [ {...claim...}, ... ],
     "reviews": {"CLM1042": {"status": "Approved", "comment": "...", "updated_at": "..."}}}
"""
import json
import os
from datetime import datetime

import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
SAMPLE_CSV = os.path.join(DATA_DIR, "expense_claims.csv")
STORE_PATH = os.path.join(DATA_DIR, "store.json")

REQUIRED_COLUMNS = [
    "claim_id", "employee_id", "employee_name", "department", "claim_date",
    "category", "merchant", "description", "amount_inr", "payment_mode",
]
# Extra columns we keep alongside the CSV columns
EXTRA_COLUMNS = ["original_category", "category_source"]

# The categories that appear in the data pack. The AI must pick one of these.
DEFAULT_CATEGORIES = [
    "Client Entertainment", "Hotel", "Internet & Phone", "Meals", "Office Supplies",
    "Software & Subscriptions", "Travel - Air", "Travel - Local",
]

DUPLICATE_KEY = ["employee_id", "claim_date", "merchant", "amount_inr"]


# ---------- loading ----------

def load_csv(source) -> pd.DataFrame:
    """Parse an uploaded file (or a path) into a clean DataFrame.

    Raises ValueError with a readable message if columns are missing
    or an amount is not a number.
    """
    # dtype=str + keep_default_na=False: empty category stays "" instead of NaN
    df = pd.read_csv(source, dtype=str, keep_default_na=False)
    df.columns = [c.strip() for c in df.columns]

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"CSV is missing columns: {', '.join(missing)}")

    df = df[REQUIRED_COLUMNS].copy()
    for col in REQUIRED_COLUMNS:
        df[col] = df[col].str.strip()

    amounts = pd.to_numeric(df["amount_inr"], errors="coerce")
    if amounts.isna().any():
        bad = df.loc[amounts.isna(), "claim_id"].tolist()
        raise ValueError(f"Non-numeric amount_inr in claims: {', '.join(bad[:5])}")
    df["amount_inr"] = amounts.astype(int)

    # Dates must be real YYYY-MM-DD dates: month filters use the first 7 characters,
    # so a bad date (2026-13-45, 05/10/2026, blank) would silently break them
    dates = pd.to_datetime(df["claim_date"], format="%Y-%m-%d", errors="coerce")
    if dates.isna().any():
        bad = df.loc[dates.isna(), "claim_id"].tolist()
        raise ValueError(f"Invalid claim_date (expected YYYY-MM-DD) in claims: {', '.join(bad[:5])}"
                         + (f" and {len(bad) - 5} more" if len(bad) > 5 else ""))

    # Remember what the CSV said, so we can always tell AI-filled categories apart
    df["original_category"] = df["category"]
    df["category_source"] = df["category"].map(lambda c: "original" if c else "")
    return df


# ---------- storage (JSON file) ----------

def _read_store() -> dict:
    if not os.path.exists(STORE_PATH):
        return {"claims": [], "reviews": {}}
    with open(STORE_PATH, encoding="utf-8") as f:
        return json.load(f)


def _write_store(store: dict) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = STORE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=2, ensure_ascii=False)
    os.replace(tmp, STORE_PATH)  # replace in one step so a crash can't leave half a file


def save_claims(df: pd.DataFrame, reset_reviews: bool = False, source: str = "") -> None:
    """Save claims. Loading a new CSV should pass reset_reviews=True and the file name."""
    store = _read_store()
    # to_json -> loads converts numpy ints into plain Python ints for json.dump
    store["claims"] = json.loads(df[REQUIRED_COLUMNS + EXTRA_COLUMNS].to_json(orient="records"))
    if reset_reviews:
        store["reviews"] = {}
    if source:
        store["source"] = source
        store["loaded_at"] = datetime.now().strftime("%d %b %Y, %H:%M")
    _write_store(store)


def has_claims() -> bool:
    return bool(_read_store()["claims"])


def get_load_info() -> dict:
    """{"source": file name, "loaded_at": time} of the last loaded CSV (empty if none)."""
    store = _read_store()
    return {"source": store.get("source", ""), "loaded_at": store.get("loaded_at", "")}


def get_claims() -> pd.DataFrame:
    """THE function every page uses. Returns all claims with:
    - category already filled in where the reviewer accepted an AI suggestion
    - month column ("2026-10") for filters
    - is_duplicate / duplicate_of columns
    """
    rows = _read_store()["claims"]
    if not rows:
        return pd.DataFrame(columns=REQUIRED_COLUMNS + EXTRA_COLUMNS
                            + ["month", "is_duplicate", "duplicate_of"])
    df = pd.DataFrame(rows)
    df["amount_inr"] = df["amount_inr"].astype(int)
    df["month"] = df["claim_date"].str[:7]  # dates are YYYY-MM-DD, so first 7 chars = YYYY-MM
    return find_duplicates(df)


# ---------- duplicates ----------

def find_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """Duplicate = same employee_id + claim_date + merchant + amount_inr.

    The first claim (lowest claim_id) in each group is the original and is NOT flagged.
    Every later copy gets is_duplicate=True and duplicate_of=<original claim_id>.
    """
    # claim_ids are all the same width ("CLM1042"), so a string sort is fine
    df = df.sort_values("claim_id").copy()
    original_id = df.groupby(DUPLICATE_KEY)["claim_id"].transform("first")
    df["is_duplicate"] = df["claim_id"] != original_id
    df["duplicate_of"] = original_id.where(df["is_duplicate"], "")
    return df.sort_values(["claim_date", "claim_id"]).reset_index(drop=True)


# ---------- categories ----------

def allowed_categories(df: pd.DataFrame | None = None) -> list[str]:
    """Categories the reviewer/AI may choose from: the known list plus any found in the data."""
    cats = set(DEFAULT_CATEGORIES)
    if df is not None and "original_category" in df:
        cats |= {c for c in df["original_category"] if c}
    return sorted(cats)


def update_categories(changes: dict[str, tuple[str, str]]) -> None:
    """changes = {claim_id: (category, source)}  where source is 'ai_accepted' or 'manual'."""
    store = _read_store()
    for row in store["claims"]:
        if row["claim_id"] in changes:
            row["category"], row["category_source"] = changes[row["claim_id"]]
    _write_store(store)


# ---------- reviews (used by Policy Review, Member 3) ----------

def get_reviews() -> dict:
    """{claim_id: {"status": "Approved"/"Rejected", "comment": str, "updated_at": str}}.
    A claim with no entry is Pending."""
    return _read_store()["reviews"]


def save_review(claim_id: str, status: str, comment: str) -> None:
    store = _read_store()
    store["reviews"][claim_id] = {
        "status": status,
        "comment": comment,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    _write_store(store)


# ---------- helpers for pages ----------

def format_inr(amount) -> str:
    """Indian digit grouping: 406060 -> '₹4,06,060'."""
    s = str(int(round(amount)))
    sign = "-" if s.startswith("-") else ""
    s = s.lstrip("-")
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups + [tail])
    return f"{sign}₹{s}"


def require_claims() -> pd.DataFrame:
    """Call at the top of any page: stops the page with a hint if no data is loaded yet."""
    import streamlit as st
    df = get_claims()
    if df.empty:
        st.info("No claims loaded yet. Go to **Upload & Overview** and load the CSV.")
        st.stop()
    return df
