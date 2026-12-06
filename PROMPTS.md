# PROMPTS.md: SpendSense (Team 1)

One section per member: our most important prompts, and one place where the AI got it wrong and how we fixed it.

---

## Tanmay Prasad (Toad0203): Upload & Overview, AI Categorise, shared data layer, integration

**AI tool:** Claude Code (VS Code extension)

### Key prompts

**1. Planning the split**
> "We have a hackathon right now… I have attached the guidelines, along with the problem statement and dataset. We are group 1, working on SpendSense. We are total three people. Tell the exact breakdown of what each of us should work on, and in general the complete breakdown of the problem."

*Why it mattered:* before planning, the AI read the data pack and worked out the numbers we would need to check against later: 156 claims, ₹4,06,060, 8 empty categories, 4 duplicates, 2 claims above ₹25k. It also pointed out a trap in the data: policy checks must run **after** AI categorisation, or two Swiggy meals over ₹1,500 (CLM1072, CLM1044) are missed.

**2. Building my module around a shared data layer**
> "I will be doing the first part [data management & AI categorisation]. Tell how you're going to proceed."

*Why it mattered:* I asked for a plan before any code. The result was `data_loader.py`, the single place every page reads claims from (`get_claims()`, `get_reviews()`, `save_review()`). That let my teammates build their pages at the same time without each one reading the CSV differently.

**3. Making the app clear to a first-time user**
> "Explain me all that this page does at the moment. We were told to make a multi-page solution, not one… there doesn't seem to be clear explanation of what each section is doing on the page. The user should not be confused ever."

*Why it mattered:* this led to AI Categorise moving to its own page, numbered steps with a one-line explanation each, tooltips on every number, a "Needs your attention" box, and a sidebar that shows all six screens (unbuilt ones say who is building them).

**4. Validating input**
> "Is cleaning the data required? And will the app do it?" → "Sure add the check for rejecting bad dates. For duplicates, do what you feel is best."

*Why it mattered:* the CSV is already clean, so we **flag** issues rather than change data. Bad dates (e.g. `2026-13-45`) are rejected with the claim IDs named. Duplicates are flagged, never deleted, and totals include them so every screen shows the same numbers.

**5. Integrating the team's branches**
> "My team member added his code to a separate branch. Pull that code here, and see if any updating is required to run it all together."

*Why it mattered:* the AI merged both branches and tested every page together. It found three integration problems (see below and the commit messages) and checked that Policy Review and Claims Explorer show the same flags (16 before categorising, 18 after).

### The prompt the app sends to the LLM (AI Categorise)
```
You classify company expense claims into categories.
Allowed categories (use exactly one, spelled exactly as shown): Client Entertainment, Hotel, ...
For each claim below, choose the single best category from the merchant and description.
Reply with ONLY a JSON array and no other text, in this format:
[{"claim_id": "CLM0000", "category": "Meals"}]

Claims:
- CLM1032 | merchant: Zomato | description: Working lunch
...
```
The app doesn't trust the reply. It takes only the `[...]` part, matches categories case-insensitively to the allowed list, throws away any category not on the list, and ignores claim IDs the AI made up. The reviewer then accepts or changes each suggestion before anything is saved.

### Where the AI got it wrong, and how I fixed it

**The AI chose an LLM model that no longer exists.** It set the default model to `gemini-2.5-flash`. When I added my API key, AI Categorise failed. On screen I saw only "Error code: 404".

- **How I caught it:** the feature didn't work, so I asked the AI to check `.env`. It found a typo I had made (`gemini-2.5-flash.env`), but even after fixing that the call still failed.
- **How we fixed it:** we asked the API which models this key can use. `gemini-2.5-flash` is retired; `gemini-3.5-flash` works. We switched to it and tested categorisation on the real 8 claims (8/8 correct).
- **The same mistake again with the backup:** the default Groq model (`llama-3.3-70b-versatile`) was also retired. We listed Groq's models and tested three on the app's real tasks. We chose `openai/gpt-oss-120b`, and confirmed the fallback by forcing Gemini to fail: the answer came back from Groq.
- **What I changed so it's easier next time:** the AI Categorise error message now says what to check (404 → model name, 401/403 → API key, 429 → rate limit).

**Also caught during integration:** when the branches were combined, importing `policy_review.py` from the Claims Explorer made the whole Policy Review page draw inside the Explorer, because the page drew itself whenever it was imported. We fixed it with an `if __name__ == "__main__":` guard and confirmed each page now shows only its own title.

---

## Bandi Aditya (Aditya-2434): Spend Dashboard, Claims Explorer

**AI tool:** OpenAI Codex

### Key prompts

**1. Connecting to the team repository**
> [https://github.com/Toad0203/Microland-Group-1---SpendSense](https://github.com/Toad0203/Microland-Group-1---SpendSense)
>
> This is the repo i am working in the team as a ontributor, so connect to it. I will give the details of the rest. Prepare the local folder fot thee project if needed.

*Why it mattered:* I started with a local checkout connected to the team repository.

**2. Understanding my assignment before coding**
> bro this is my problem statement for this hackathon and he is expecting a web application and he wants the 3 of our team mates to work individually and we have divided our part of work into 3 parts and i haveto handle 2nd part in the uploaded division like i have to work on this dashboard and claim explorer so dont stat with code just understand the problem statement my part of work and the dataset provided and give info like how you want to proceed in my part and i will see if i can improvise your idea

*Why it mattered:* I shared the brief, team split, and data pack to agree on the two screens and their demo checks before implementation.

**3. Building the dashboard and claim detail panel**
> ok lets go with the idea where clicking a row would open a detailed panel with description,payment mode and every flag reason and each should show reason why it need to be review by finance and go with your idea of how you'd like to build it

*Why it mattered:* This defined the row-click interaction and the information the Finance reviewer needs to see.

**4. Keeping the implementation within my role**
> and bro in my part of doing the work like dashboard and claim explorer(bro i repeat do only my part of work or it may cause discripencies among my teammates ) and for every data you are processing into the dashboard also use expense_policy.csv

*Why it mattered:* The dashboard reads its Finance threshold and category policy context from `expense_policy.csv`. Policy evaluation and review decisions belong to Member 3.

**5. Checking which claims the screens should use**
> bro i have a doubt like my one of my team mate is working on data management and ai characterisation and he have made a clean dtaset so now i should have used the data from the member 1 but we have done on the raw data right would it be okay or we have to continue on member 1 already cleaned data

*Why it mattered:* This raised the need for the dashboard and Explorer to reflect Tanmay's accepted categories and duplicate links.

**6. Using Member 1's shared data**
> in the common github team repo member1 has already cleaned the data so take it if you want from there and if there is no cleaning require or the data is already clean then there is no worries you can use the raw data i have uploaded directly

*Why it mattered:* I wired both pages to Tanmay's shared loader. The supplied raw data remained the sample input for testing.

**7. Finishing the work before publishing**
> and dont push my work now to github first lets complete our work completely and then we can add a contributor folder in that we can push what  all i have done

*Why it mattered:* This kept the work local until the filters, drill-down, and row selection were verified.

**8. Checking for changes to the shared interface**
> ok bro good lets check our part like lets check if member 1 has made any changes after we have pulled his data and used it for our analysis if he changed some parts then update our dashboard according if there arent any changes from him then leave it to be

*Why it mattered:* I checked the updated loader and navigation. The Finance and October filters still showed 17 claims and ₹63,740.

**9. Publishing my contribution and Member 3 handoff**
> then rename my folder hackathon microland to microland_Aditya_Bandi and push to to github as a contibutor that means if the interviewer check the progress he can see which parts i have contributed for and then using 1st member data and my dashboard member 3 will itegrate api on it so leave a section for that too in our part

*Why it mattered:* This led to the contributor branch and the handoff covering policy flags by claim ID and reusable spending calculations.

**10. Preparing the presentation**
> bro now lets prepare for the presentation on the part we have completed dashboard and claim explorer part like what we have taken as data what we have done with the data produced by tanmay and which part was left to member 3 and all

*Why it mattered:* I prepared a live path from the Finance dashboard total to an individual claim, with clear credit for each teammate.

**11. Explaining the code and tech choices**
> bro interviewer me to explain the code and what all tech stack i have used and what is the logical reasoning behind it

*Why it mattered:* I prepared a walkthrough of the Python, Streamlit, Altair, and JavaScript code using the same claim from the demo.

**12. Previewing the combined app**
> bro the final member has pushed his contibutions to the git pull it to and create a web preview

*Why it mattered:* I verified that the six team screens loaded together, including Policy Review and Ask SpendSense.

**13. Recording my prompts**
> bro add my prompts to prompts.md file as they also wanted to check our prompts tanmay has created this prompts.md and he has already pushed it now push all my prompts to that file too

*Why it mattered:* This records my actual requests alongside the other contributors' prompts.

### Where the AI got it wrong, and how I fixed it

- **The first preview read the raw ZIP and included its own rule evaluator.** I clarified the ownership split. Both screens now use Tanmay's shared claim records, and Member 3's policy results can be passed to the Explorer by claim ID.
- **The first claims grid sometimes missed a click after sorting.** Browser testing reproduced the issue. The custom table now sends the stable claim ID to Python, so the details stay attached to the correct claim as rows move.

---

## Abhishek Priyadershi (abhishekp12345): Policy Review, Ask SpendSense, LLM client

**AI tool:** Antigravity (Google DeepMind)

### Key prompts

**1. Specifying Policy Review, Ask SpendSense, and safety constraints**
> "Implement my assigned modules for SpendSense – Expense Claim Analyser on the existing review-ai branch. First inspect the latest repository files, app.py, data_loader.py, dataset, README.md and .env.example. Reuse existing architecture and shared functions. Do not overwrite teammates' work. Task 1: Policy Review (policy_review.py)... Task 2: Ask SpendSense (ai_chat.py)... Never execute arbitrary LLM-generated code."

*Why it mattered:* Defined all 5 policy checks (Meals ₹1,500, Local Travel ₹3,000, Hotel ₹6,000/night with uncertainty flagging when nights are missing, >₹25,000 Finance review, duplicates), persistent Approve/Reject decisions with reviewer comments, and Ask SpendSense's validated JSON query-plan architecture with Pandas-only calculations.

**2. Pulling teammate changes before completing Member 3**
> "use this github repo to pull changes which was made by other member"

*Why it mattered:* Synced Member 2's `spend_data.py`, `dashboard.py`, `claims_explorer.py`, and handoff spec so `policy_review.py` exports `build_flags_by_claim()` using `ClaimFlag` and `ai_chat.py` matches `display_category` and Dashboard totals (`₹4,06,060` across 156 claims).

**3. Confirming scope and running automated verification**
> "i have to do this part, go ahead and i have only 20 minutes"

*Why it mattered:* Locked the deliverables to `policy_review.py`, `ai_chat.py`, and `llm_client.py` and verified all policy rules, Pandas calculations, and Streamlit UI flows via unit and `AppTest` integration tests.

**4. Pushing, running locally, and configuring `.env`**
> "now, push everything to repo" → "you run" → "i have added my api keys"

*Why it mattered:* Pushed Member 3's modules to `review-ai`, launched the Streamlit app on `http://localhost:8501`, detected and fixed `.env copy.example` → `.env`, and verified a live Gemini API response.

**5. Updating team attribution and prompt history**
> "add my name in readme file at member 3" → "Abhishek Priyadershi" → "push to thr github repo" → "pull prompt.md and add my prompt into the prompt.md, ,whatever prompt i have given you and then push prompt.md back to the repo"

*Why it mattered:* Added Member 3's name to `README.md`, synced `PROMPTS.md` from `origin/main`, and documented the full prompt log.

### Where the AI got it wrong, and how I fixed it

- **`st.page_link("categorise_page.py")` crashed in standalone mode:** Streamlit `AppTest` on `policy_review.py` hit `StreamlitPageNotFoundError` because `st.page_link` requires `st.navigation` from `app.py`. Fixed by catching the lookup error and falling back to a sidebar hint.
- **`.env` filename mismatch:** Copying `.env.example` left `.env copy.example`, so Ask SpendSense still reported no API key configured. Renamed it to `.env` (git-ignored) and verified a live `gemini-3.5-flash` test call.
- **Standalone/import & retired fallback model fixes during integration:** Guarded page rendering cleanly on import and updated Groq's fallback default in `llm_client.py` from `llama-3.3-70b-versatile` to `openai/gpt-oss-120b`.
