# SpendSense – Expense Claim Analyser (Team 1)

Web app for a Finance Reviewer: load expense claims, see where the money goes,
flag policy breaks, approve/reject claims and ask questions in plain English.

## Run it
```bash
pip install -r requirements.txt
cp .env.example .env        # then put your real LLM key in .env
streamlit run app.py        # opens http://localhost:8501
```

## Team
| Member | GitHub | Module | Files |
|---|---|---|---|
| Tanmay Prasad | Toad0203 | Upload & Overview, AI Categorise, data loading, duplicates | `data_loader.py`, `overview.py`, `categorise_page.py`, `categorisation.py` |
| Bandi Aditya | Aditya-2434 | Spend Dashboard, Claims Explorer | `dashboard.py`, `claims_explorer.py`, `claim_table.py`, `spend_data.py`, `spend_widgets.py` ([details](microland_Aditya_Bandi/README.md)) |
| Abhishek Priyadershi | abhishekp12345 | Policy Review, Ask SpendSense, LLM client | `policy_review.py`, `ai_chat.py`, `llm_client.py` |

## Shared data API (`data_loader.py`) – every page uses this, never the CSV directly
| Function | Returns / does |
|---|---|
| `get_claims()` | DataFrame of all claims, AI-filled categories included, plus `month` ("2026-10"), `is_duplicate`, `duplicate_of` |
| `require_claims()` | Same, but stops the page with a hint if nothing is loaded yet |
| `get_reviews()` | `{claim_id: {status, comment, updated_at}}` – no entry = Pending |
| `save_review(claim_id, status, comment)` | Saves an Approve/Reject decision (persists after refresh) |
| `format_inr(n)` | `406060 -> "₹4,06,060"` |

Data is stored in `data/store.json` (git-ignored).

**Team convention, duplicates:** totals everywhere (overview, dashboard, Ask SpendSense) include
all claims, duplicates too, so every screen shows the same numbers as the raw file.
Duplicates are flagged (`is_duplicate`, `duplicate_of`), never deleted; the reviewer rejects them on Policy Review.

## LLM
Provider/model set in `.env` (OpenAI-compatible), see `.env.example`:
- **Primary:** Google Gemini, `gemini-3.5-flash` (`LLM_API_KEY`)
- **Backup:** Groq, `openai/gpt-oss-120b` (`GROQ_API_KEY`). `llm_client.py` switches to it
  automatically if the Gemini call fails (rate limit, outage, retired model). The chat shows "(fallback)" when it was used.
- If both fail, AI Categorise lets the reviewer pick categories by hand, and Ask SpendSense shows an error message instead of crashing.
