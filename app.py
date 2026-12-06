"""SpendSense entry point. Run with:  streamlit run app.py

Multi-page app: each screen lives in its own file, owned by one team member.
Until a teammate pushes their file, its page shows a short "being built" notice
instead, so the full navigation is always visible.
"""
import os

import streamlit as st
from dotenv import load_dotenv

load_dotenv()  # reads LLM_API_KEY etc. from .env
st.set_page_config(page_title="SpendSense", layout="wide")

HERE = os.path.dirname(os.path.abspath(__file__))

# (file, title, url, owner, what the page is for) in the order a reviewer works
PAGES = [
    ("overview.py", "Upload & Overview", "overview", "Member 1",
     "Load the claims file and check totals, empty categories and duplicates."),
    ("categorise_page.py", "AI Categorise", "categorise", "Member 1",
     "Let the AI suggest categories for claims that arrived without one."),
    ("dashboard.py", "Spend Dashboard", "dashboard", "Member 2",
     "See where the money goes by category, department and month."),
    ("claims_explorer.py", "Claims Explorer", "explorer", "Member 2",
     "Search, sort and filter every claim and open its details."),
    ("policy_review.py", "Policy Review", "review", "Member 3",
     "Review claims that break policy and approve or reject them."),
    ("ai_chat.py", "Ask SpendSense", "ask", "Member 3",
     "Ask questions about spending in plain English."),
]


def coming_soon(title: str, owner: str, purpose: str):
    def page():
        st.title(title)
        st.write(purpose)
        st.info(f"This screen is being built by {owner} and will appear here once it is pushed.")
    return page


pages = []
for file, title, url, owner, purpose in PAGES:
    if os.path.exists(os.path.join(HERE, file)):
        pages.append(st.Page(file, title=title, url_path=url, default=(url == "overview")))
    else:
        pages.append(st.Page(coming_soon(title, owner, purpose), title=title, url_path=url))

with st.sidebar:
    st.markdown("### SpendSense")
    st.caption("Expense claim analyser for the Finance team. Work through the pages "
               "top to bottom: load → categorise → explore → review → ask.")

st.navigation(pages).run()
