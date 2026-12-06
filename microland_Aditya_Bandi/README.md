# Aditya Bandi · Member 2 contribution

I built the Spend Dashboard and Claims Explorer for the Finance reviewer. Both pages read the shared claim store through [Member 1’s loader](../data_loader.py), so accepted categories and duplicate links appear across the team app.

| Contribution | Implementation |
| --- | --- |
| Spend Dashboard | [dashboard.py](../dashboard.py) charts submitted spend by category, department, and month. Department and month filters apply to every total, chart, and employee ranking. **View matching claims** carries those filters into the Explorer. |
| Claims Explorer | [claims_explorer.py](../claims_explorer.py) and [claim_table.py](../claim_table.py) support search, sort, filters, and row selection. The detail panel shows the description, payment mode, and each available review reason. |
| Shared claim and policy data | [spend_data.py](../spend_data.py) reads the shared claim store and [`expense_policy.csv`](../data/expense_policy.csv). [spend_widgets.py](../spend_widgets.py) gives the two screens the same department and month filters. |

## Demo

Run `streamlit run app.py`, then click **Load sample data** in **Upload & Overview**. The dashboard shows 156 claims and ₹4,06,060 in submitted spend. Select **Finance** and **Oct 2026** to see 17 claims totaling ₹63,740. Open **View matching claims**, search `The Leela`, and select `CLM1151` to see the description, payment mode, and reason it crosses the Finance review threshold.

## Member 3 integration

**Policy Review API**

Read claims from `data_loader.get_claims()` and use the rules from `data/expense_policy.csv`. Keep Member 1’s `duplicate_of` linkage. Map the evaluated API result to `dict[str, Sequence[ClaimFlag]]` by `claim_id`. Each flag takes a `title`, a `reason`, and optional `related_claim_ids`.

```python
from claims_explorer import render_claims_explorer
from spend_data import load_screen_data

claims, policy = load_screen_data(flags_by_claim=flags_by_claim)
render_claims_explorer(claims, policy)
```

Supply all reasons for each evaluated claim. An empty sequence means the evaluation returned zero flags. Omit a claim ID while its evaluation is unavailable. The Explorer can then show the available Finance threshold and duplicate context. Save review decisions through `data_loader.save_review()`.

**Ask SpendSense API**

Reuse `ClaimFilters`, `filter_claims()`, and `sum_by()` from `spend_data.py`. Month keys use `YYYY-MM`. Group categories with `Claim.display_category` and include every submitted claim in totals, including duplicates, to match the dashboard. Calculate amounts in Python and send the results to the model for explanation. The Policy Review and Ask SpendSense pages are reserved for Member 3 in the team app.
