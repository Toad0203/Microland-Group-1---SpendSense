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

**AI tool:** _to fill in_

### Key prompts
1. _prompt, and why it mattered_
2. _…_
3. _…_

### Where the AI got it wrong, and how I fixed it
_to fill in_

---

## Abhishek Priyadershi (abhishekp12345): Policy Review, Ask SpendSense, LLM client

**AI tool:** _to fill in_

### Key prompts
1. _prompt, and why it mattered_
2. _…_
3. _…_

### Where the AI got it wrong, and how I fixed it
_to fill in_
