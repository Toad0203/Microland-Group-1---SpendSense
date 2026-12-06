from collections.abc import Sequence

import streamlit as st

from spend_data import Claim, ClaimFilters, month_label


def period_filters(
    claims: Sequence[Claim], key: str, initial: ClaimFilters
) -> ClaimFilters:
    departments = ["", *sorted({claim.department for claim in claims})]
    months = ["", *sorted({claim.month for claim in claims})]
    left, right = st.columns(2)
    department = left.selectbox(
        "Department", departments,
        index=departments.index(initial.department) if initial.department in departments else 0,
        format_func=lambda value: value or "All departments",
        key=f"{key}_department",
    )
    month = right.selectbox(
        "Month", months,
        index=months.index(initial.month) if initial.month in months else 0,
        format_func=lambda value: month_label(value) if value else "All months",
        key=f"{key}_month",
    )
    return ClaimFilters(department or None, month or None)
