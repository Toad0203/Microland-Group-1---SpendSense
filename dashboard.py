from collections import Counter
from collections.abc import Callable, Sequence

import altair as alt
import pandas as pd
import streamlit as st

from spend_data import (
    Claim, ClaimFilters, PolicyRule, filter_claims, finance_review_limit, format_inr,
    load_screen_data, month_label, sum_by,
)
from spend_widgets import period_filters


def _spend_chart(
    values: list[dict], dimension: str, color: str, *, horizontal: bool,
) -> None:
    labels = [value["group"] for value in values]
    tooltip = [
        alt.Tooltip("group:N", title=dimension),
        alt.Tooltip("formatted:N", title="Submitted amount"),
        alt.Tooltip("above_threshold:Q", title="Claims above Finance threshold"),
    ]
    if dimension == "Category":
        tooltip.append(alt.Tooltip("policy:N", title="Category policy"))
    group_axis = {"title": None, "sort": labels, "axis": alt.Axis(labelLimit=175)}
    amount_axis = {"title": "Submitted amount (₹)", "axis": alt.Axis(format="~s")}
    if horizontal:
        x = alt.X("amount:Q", **amount_axis)
        y = alt.Y("group:N", **group_axis)
    else:
        x = alt.X("group:N", **group_axis).axis(labelAngle=0)
        y = alt.Y("amount:Q", **amount_axis)
    chart = (
        alt.Chart(pd.DataFrame(values))
        .mark_bar(color=color, cornerRadius=4)
        .encode(x=x, y=y, tooltip=tooltip)
        .properties(height=260)
    )
    st.altair_chart(chart, width="stretch")


def render_dashboard(
    claims: Sequence[Claim], policy: Sequence[PolicyRule], *,
    on_view_claims: Callable[[ClaimFilters], None] | None = None,
) -> None:
    st.title("Spend Dashboard")

    with st.container(border=True):
        filters = period_filters(
            claims, "spend_dashboard", st.session_state.get("spend_dashboard_filters", ClaimFilters())
        )
    st.session_state.spend_dashboard_filters = filters
    matching = filter_claims(claims, filters)
    threshold = finance_review_limit(policy)
    above_threshold = [claim for claim in matching if threshold is not None and claim.amount_inr > threshold]

    amount, count, review = st.columns(3)
    amount.metric("Submitted amount", format_inr(sum(claim.amount_inr for claim in matching)), border=True)
    count.metric("Claims", len(matching), border=True)
    if threshold is not None:
        review.metric(f"Claims above {format_inr(threshold)}", len(above_threshold), border=True,
                      help="Finance review threshold from expense_policy.csv")
    else:
        review.metric("Finance review threshold", "Unavailable", border=True)

    if on_view_claims is not None and st.button(
        "View matching claims", icon=":material/arrow_forward:", type="primary", disabled=not matching,
    ):
        on_view_claims(filters)
    if not matching:
        st.info("No claims match these filters. Choose a different department or month.")
        return

    category_rules = {rule.category: rule.description for rule in policy if rule.category != "Any"}

    def breakdown(group: Callable[[Claim], str], *, by_month: bool = False) -> list[dict]:
        totals = sum_by(matching, group)
        high_value = Counter(group(claim) for claim in above_threshold)
        ordered = sorted(totals.items()) if by_month else totals.most_common()
        return [
            {
                "group": month_label(label) if by_month else label,
                "amount": total,
                "formatted": format_inr(total),
                "above_threshold": high_value[label] if threshold is not None else None,
                "policy": category_rules.get(label, "No category-specific limit listed"),
            }
            for label, total in ordered
        ]

    left, right = st.columns([1.1, 1])
    with left.container(border=True):
        st.subheader("Spend by category")
        _spend_chart(
            breakdown(lambda claim: claim.display_category),
            "Category", "#20766C", horizontal=True,
        )
    with right.container(border=True):
        st.subheader("Spend by month")
        _spend_chart(
            breakdown(lambda claim: claim.month, by_month=True),
            "Month", "#466C9B", horizontal=False,
        )

    left, right = st.columns([1.1, 1])
    with left.container(border=True):
        st.subheader("Spend by department")
        _spend_chart(
            breakdown(lambda claim: claim.department),
            "Department", "#20766C", horizontal=True,
        )
    with right.container(border=True):
        st.subheader("Top 5 employees by spend")
        names = {claim.employee_id: claim.employee_name for claim in matching}
        leaders = sum_by(matching, lambda claim: claim.employee_id).most_common(5)
        high_value = Counter(claim.employee_id for claim in above_threshold)
        st.dataframe(
            [
                {
                    "Employee": f"{names[employee_id]} ({employee_id})",
                    "Submitted amount": amount,
                    "Above Finance threshold": high_value[employee_id] if threshold is not None else None,
                }
                for employee_id, amount in leaders
            ],
            hide_index=True,
            column_config={"Submitted amount": st.column_config.NumberColumn(format="₹ %,.0f")},
        )


def _open_matching_claims(filters: ClaimFilters) -> None:
    st.session_state.claims_explorer_initial_filters = filters
    st.switch_page("claims_explorer.py")


if __name__ == "__main__":
    claims, policy = load_screen_data()
    render_dashboard(claims, policy, on_view_claims=_open_matching_claims)
