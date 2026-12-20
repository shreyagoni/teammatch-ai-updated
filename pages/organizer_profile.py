"""Organizer account details used for organizer-facing updates."""
import streamlit as st

import db
from session import require_role

user = require_role("organizer")

st.title("My profile")
st.caption("Keep your name and notification email up to date.")

with st.form("organizer_profile"):
    name = st.text_input("Full name", value=user["name"])
    email = st.text_input("Email address (optional)", value=user.get("email", ""))
    submitted = st.form_submit_button("Update profile", type="primary")

if submitted:
    if len(name.strip()) < 2:
        st.error("Please enter your name.")
    elif email.strip() and "@" not in email:
        st.error("Please enter a valid email address.")
    else:
        db.update_user_profile(user["id"], name, email)
        st.session_state["user"].update({"name": name.strip(), "email": email.strip().lower()})
        st.success("Profile updated.")
