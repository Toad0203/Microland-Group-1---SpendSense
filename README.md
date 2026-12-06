# SpendSense – Expense Claim Analyser (Team 1)

Finance spends two people × three days a month checking expense claims by hand in Excel.
SpendSense is a web app for a Finance Reviewer. It loads the claims CSV, shows where the money goes,
flags claims that break policy, records Approve/Reject decisions with comments, and answers spending
questions in plain English. No login: a single reviewer role.

## Install and run

Needs **Python 3.10+**.

```bash
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
# open .env and paste your Gemini key (LLM_API_KEY) and Groq key (GROQ_API_KEY)
streamlit run app.py        # opens http://localhost:8501
```

Then, in the app:
1. **Upload & Overview** → click **Load sample data** (or upload `data/expense_claims.csv`).
2. **AI Categorise** → **Suggest categories with AI** → check the suggestions → **Save categories**.
3. Explore with **Spend Dashboard** and **Claims Explorer**, decide on flagged claims in **Policy Review**,
   and ask questions in **Ask SpendSense**.

The app works without API keys, except for the two AI features (see [LLM](#llm)).

## Team

| Member | GitHub | Module | Files |
|---|---|---|---|
| Tanmay Prasad | Toad0203 | Upload & Overview, AI Categorise, shared data layer, duplicate detection | `data_loader.py`, `overview.py`, `categorise_page.py`, `categorisation.py`, `app.py` |
| Bandi Aditya | Aditya-2434 | Spend Dashboard, Claims Explorer | `dashboard.py`, `claims_explorer.py`, `claim_table.py`, `spend_data.py`, `spend_widgets.py` ([details](microland_Aditya_Bandi/README.md)) |
| Abhishek Priyadershi | abhishekp12345 | Policy Review, Ask SpendSense, LLM client | `policy_review.py`, `ai_chat.py`, `llm_client.py` |

## Screens

| # | Screen | What it does |
|---|---|---|
| 1 | **Upload & Overview** | Loads and validates the CSV. Shows total claims, total amount, date range, empty-category and duplicate counts, and a preview table. |
| – | **AI Categorise** | The LLM suggests a category for claims that have none; the reviewer accepts or changes each one before saving. |
| 2 | **Spend Dashboard** | Spend by category, department and month (charts), top 5 employees. Department and month filters update every chart and number. |
| 3 | **Claims Explorer** | All claims with search (employee, merchant, claim ID), sort and filters. Click a claim to see its details and policy flags. |
| 4 | **Policy Review** | Flagged claims with every reason. Approve or Reject with a comment. Pending / Approved / Rejected counts, saved across refreshes. |
| 5 | **Ask SpendSense** | Chat for spending questions. The LLM picks the calculation, pandas computes it, and the numbers match the dashboard. |

**Policy rules checked:** Meals ≤ ₹1,500 per claim · Local travel ≤ ₹3,000 per claim · Hotel ≤ ₹6,000 per night
(nights read from the description) · any claim above ₹25,000 needs Finance review · duplicate = same
`employee_id` + `claim_date` + `merchant` + `amount_inr`. A claim can have several flags, each with its own reason.

**Expected numbers on the sample data:** 156 claims · ₹4,06,060 · 2026-09-01 to 2026-11-29 · 8 empty categories ·
4 duplicates · 2 claims above ₹25,000 · 16 flagged claims before categorising, 18 after
(CLM1072 and CLM1044 become Meals over ₹1,500).

## LLM

Configured in `.env` (see `.env.example`). Both providers use the OpenAI-compatible API through the `openai` SDK.

| Role | Provider | Model | Key |
|---|---|---|---|
| Primary | Google Gemini | `gemini-3.5-flash` | `LLM_API_KEY` |
| Backup | Groq | `openai/gpt-oss-120b` | `GROQ_API_KEY` |

- **Where it's used:** AI Categorise, and Ask SpendSense (turning the question into a JSON calculation plan, then phrasing the computed result).
- **Errors and rate limits:** `llm_client.py` sends the request to Groq automatically if Gemini fails; the chat shows "(fallback)".
  All uncategorised claims go in one request. Every AI reply is parsed and checked against allowed values before use.
- **If both providers fail:** categories can be chosen by hand; the chat shows a clear message instead of crashing.
  If only the phrasing step fails, the chat shows the computed numbers as plain text.
- **Keys** live only in `.env`, which is git-ignored. `.env.example` contains placeholders only.

## Done and not done

**Done**
- All 5 required screens, plus the AI Categorise screen.
- Both required AI features: auto-categorise (reviewer confirms each suggestion) and Ask SpendSense (code calculates; the LLM picks the calculation and explains it).
- All business rules, with a reason shown for every flag and support for several flags per claim.
- Data survives a page refresh: claims, accepted categories, review statuses and comments (`data/store.json`).
- Input validation on upload: required columns, numeric amounts, valid `YYYY-MM-DD` dates.
- Automatic Gemini → Groq fallback, tested with Gemini forced to fail.
- Policy Review and Claims Explorer use the same policy engine, so both show the same flags.

**Not done / known limits**
- Stretch goal (AI-written monthly summary for the CFO): not built.
- Change request: _to be filled in once implemented._
- Chat history in Ask SpendSense is kept for the browser session only; it is cleared on refresh. Review decisions are saved permanently.
- Loading a new CSV replaces the current claims and clears categories and review decisions (the app warns before doing this).
- The AI may only choose from the 8 categories already in the data; it cannot create new ones.
- Hotel nights are read from the description text (e.g. "1 night"). If none is found, the claim is flagged as "Hotel Nights Uncertain".

## For developers: shared data API (`data_loader.py`)

Every page reads claims through this module, never from the CSV directly.

| Function | Returns / does |
|---|---|
| `get_claims()` | DataFrame of all claims, AI-filled categories included, plus `month` ("2026-10"), `is_duplicate`, `duplicate_of` |
| `require_claims()` | Same, but stops the page with a hint if nothing is loaded yet |
| `get_reviews()` | `{claim_id: {status, comment, updated_at}}`; a claim with no entry is Pending |
| `save_review(claim_id, status, comment)` | Saves an Approve/Reject decision |
| `format_inr(n)` | `406060 -> "₹4,06,060"` |

**Duplicates convention:** totals everywhere include all claims, duplicates too, so every screen matches the raw file.
Duplicates are flagged (`is_duplicate`, `duplicate_of`) and never deleted; the reviewer rejects them on Policy Review.

## Other files

- `PROMPTS.md`: each member's key prompts and one place the AI got it wrong.
- `slides/SpendSense_Team1_slides.pdf`: the 3 presentation slides (source: `slides/slides.html`).
- `data/`: the data pack (`expense_claims.csv`, `expense_policy.csv`, `README.txt`).
