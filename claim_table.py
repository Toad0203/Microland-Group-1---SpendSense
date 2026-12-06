import streamlit as st

from spend_data import Claim, format_inr


_claim_table = st.components.v2.component(
    "spendsense_claim_table",
    html="""
    <div class="table-wrap" role="region" aria-label="Expense claims" tabindex="0">
      <table aria-label="Expense claims">
        <thead><tr>
          <th scope="col">Claim ID</th><th scope="col">Date</th>
          <th scope="col">Employee</th><th scope="col">Department</th>
          <th scope="col">Merchant</th><th scope="col">Category</th>
          <th scope="col">Amount</th><th scope="col" title="Available review reasons">Flags</th>
        </tr></thead>
        <tbody></tbody>
      </table>
    </div>
    """,
    css="""
    .table-wrap { overflow: auto; max-height: 31rem; border: 1px solid var(--st-border-color); border-radius: .5rem; }
    table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: .875rem; }
    th, td { padding: .65rem .55rem; text-align: left; border-bottom: 1px solid var(--st-border-color); }
    th { position: sticky; top: 0; z-index: 1; background: var(--st-secondary-background-color); white-space: nowrap; }
    td:first-child, td:nth-child(2), td:nth-child(7) { white-space: nowrap; }
    th:nth-child(n+7), td:nth-child(n+7) { text-align: right; }
    tbody tr { cursor: pointer; }
    tbody tr:hover, tbody tr[data-selected="true"] { background: var(--st-secondary-background-color); }
    button { padding: 0; border: 0; color: var(--st-primary-color); background: transparent; font: inherit; cursor: pointer; }
    button:hover { text-decoration: underline; }
    """,
    js="""
    export default function ({ data, parentElement, setStateValue }) {
      const body = parentElement.querySelector('tbody');
      const focusedId = parentElement.activeElement?.dataset.claimId;
      const newRows = document.createDocumentFragment();
      let focusTarget;

      for (const [id, ...values] of data.rows) {
        const row = document.createElement('tr');
        row.dataset.selected = String(id === data.selected);
        row.addEventListener('click', () => setStateValue('claim_id', id));

        const button = document.createElement('button');
        button.type = 'button';
        button.dataset.claimId = id;
        button.textContent = id;
        button.setAttribute('aria-pressed', row.dataset.selected);
        row.insertCell().append(button);
        if (id === focusedId) focusTarget = button;

        for (const value of values) row.insertCell().textContent = value;
        newRows.append(row);
      }

      body.replaceChildren(newRows);
      focusTarget?.focus({ preventScroll: true });
    }
    """,
)


def select_claim(claims: list[Claim], flag_counts: dict[str, int]) -> Claim | None:
    state = st.session_state.get("spendsense_claim_table", {})
    result = _claim_table(
        key="spendsense_claim_table",
        data={
            "selected": state.get("claim_id"),
            "rows": [
                [claim.claim_id, claim.claim_date.strftime("%d %b %Y"), claim.employee_name,
                 claim.department, claim.merchant, claim.display_category, format_inr(claim.amount_inr),
                 str(flag_counts[claim.claim_id]) if flag_counts[claim.claim_id] or claim.flags is not None else "—"]
                for claim in claims
            ],
        },
        on_claim_id_change=lambda: None,
    )
    return next((claim for claim in claims if claim.claim_id == result.get("claim_id")), None)
