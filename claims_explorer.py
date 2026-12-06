from collections.abc import Sequence

import streamlit as st

from claim_table import select_claim
from spend_data import (
    Claim, ClaimFilters, ClaimFlag, PolicyRule, filter_claims, finance_review_limit, format_inr,
    load_screen_data,
)
from spend_widgets import period_filters


SORT_ORDERS = {
    "Newest first": lambda claim: (-claim.claim_date.toordinal(), claim.claim_id),
    "Oldest first": lambda claim: (claim.claim_date, claim.claim_id),
    "Highest amount": lambda claim: (-claim.amount_inr, claim.claim_id),
    "Lowest amount": lambda claim: (claim.amount_inr, claim.claim_id),
    "Employee name": lambda claim: (claim.employee_name.casefold(), claim.claim_id),
}


def _review_context(claim: Claim, threshold: int | None) -> tuple[ClaimFlag, ...]:
    if claim.flags is not None:
        return claim.flags

    reasons = []
    if threshold is not None and claim.amount_inr > threshold:
        reasons.append(ClaimFlag(
            "Finance review required",
            f"The submitted amount of {format_inr(claim.amount_inr)} exceeds the "
            f"{format_inr(threshold)} Finance review threshold.",
        ))
    if claim.duplicate_of:
        reasons.append(ClaimFlag(
            "Possible duplicate", "Another claim has the same employee, date, merchant and amount.",
            (claim.duplicate_of,),
        ))
    return tuple(reasons)


def _show_details(claim: Claim | None, policy: Sequence[PolicyRule]) -> None:
    with st.container(border=True, key="claim_detail_panel"):
        st.subheader("Claim details")
        if claim is None:
            st.caption("Select a claim to see its details and flag reasons.")
            return

        st.caption(claim.claim_id)
        st.metric("Submitted amount", format_inr(claim.amount_inr), border=True)

        left, right = st.columns(2)
        left.caption("Employee")
        left.text(f"{claim.employee_name} ({claim.employee_id})")
        right.caption("Department")
        right.text(claim.department)
        left.caption("Merchant")
        left.text(claim.merchant)
        right.caption("Claim date")
        right.text(claim.claim_date.strftime("%d %b %Y"))
        left.caption("Category")
        left.text(claim.display_category)
        right.caption("Payment mode")
        right.text(claim.payment_mode or "Unspecified")

        st.subheader("Description")
        st.text(claim.description or "No description provided.")

        st.subheader("Finance review")
        reasons = _review_context(claim, finance_review_limit(policy))
        if not reasons and claim.flags is None:
            st.info("Policy review results are pending.")
        elif not reasons:
            st.success("No policy flags on this claim.")
        for flag in reasons:
            with st.container(border=True):
                st.text(flag.title)
                st.text(flag.reason)
                if flag.related_claim_ids:
                    st.caption(f"Matching claims · {', '.join(flag.related_claim_ids)}")

        with st.expander("Applicable policy"):
            for rule in policy:
                if rule.category in {claim.display_category, "Any"}:
                    st.text(rule.description)


def render_claims_explorer(
    claims: Sequence[Claim], policy: Sequence[PolicyRule], *, initial_filters: ClaimFilters = ClaimFilters(),
) -> None:
    st.title("Claims Explorer")
    categories = ["", *sorted({claim.display_category for claim in claims})]
    flag_options = ["All claims", "Flagged only"]
    if any(claim.flags is not None for claim in claims):
        flag_options.append("No flags")

    with st.container(border=True):
        filters = period_filters(claims, "claims_explorer", initial_filters)
        search_column, category_column = st.columns(2)
        query = search_column.text_input(
            "Search claims", placeholder="Employee, merchant or claim ID",
        ).strip().casefold()
        category = category_column.selectbox(
            "Category", categories, format_func=lambda value: value or "All categories",
        )
        flag_column, sort_column = st.columns(2)
        flag_filter = flag_column.selectbox("Flags", flag_options)
        sort_order = sort_column.selectbox("Sort by", list(SORT_ORDERS))

    threshold = finance_review_limit(policy)
    flag_counts = {claim.claim_id: len(_review_context(claim, threshold)) for claim in claims}
    matching = [
        claim for claim in filter_claims(claims, filters)
        if (not category or claim.display_category == category)
        and (flag_filter != "Flagged only" or flag_counts[claim.claim_id])
        and (flag_filter != "No flags" or claim.flags == ())
        and any(query in value.casefold() for value in (
            claim.employee_name, claim.employee_id, claim.merchant, claim.claim_id,
        ))
    ]
    matching.sort(key=SORT_ORDERS[sort_order])

    st.caption(f"Showing {len(matching):,} of {len(claims):,} claims")
    if not matching:
        st.info("No claims match your search and filters.")
        return

    table, panel = st.columns([2.2, 1], gap="medium")
    with table:
        selected = select_claim(matching, flag_counts)
    with panel:
        _show_details(selected, policy)


if __name__ == "__main__":
    from data_loader import get_claims
    from policy_review import build_flags_by_claim  # Member 3's policy engine: same flags as Policy Review

    claims, policy = load_screen_data(flags_by_claim=build_flags_by_claim(get_claims()))
    filters = st.session_state.pop("claims_explorer_initial_filters", ClaimFilters())
    render_claims_explorer(claims, policy, initial_filters=filters)
