"""SpendSense entry point. Run with:  streamlit run app.py

Each screen lives in its own file, owned by one team member.
A page appears in the sidebar as soon as its file exists in the repo,
so teammates can push their pages independently.
"""
import os

import streamlit as st
from dotenv import load_dotenv

load_dotenv()  # reads LLM_API_KEY etc. from .env
st.set_page_config(page_title="SpendSense", layout="wide")

PAGES = [
    ("overview.py", "Upload & Overview"),        # Member 1
    ("dashboard.py", "Spend Dashboard"),         # Member 2
    ("claims_explorer.py", "Claims Explorer"),   # Member 2
    ("policy_review.py", "Policy Review"),       # Member 3
    ("ai_chat.py", "Ask SpendSense"),            # Member 3
]

HERE = os.path.dirname(os.path.abspath(__file__))
pages = [st.Page(f, title=t) for f, t in PAGES if os.path.exists(os.path.join(HERE, f))]
st.navigation(pages).run()
