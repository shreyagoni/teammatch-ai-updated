"""Tiny helpers for keeping the logged-in user in Streamlit's session state."""
import streamlit as st


def current_user():
    return st.session_state.get("user")


def login(user):
    st.session_state["user"] = user


def logout():
    st.session_state.pop("user", None)


def require_role(role):
    """Stop the page unless the logged-in user has this role. Returns the user."""
    user = current_user()
    if user is None or user["role"] != role:
        st.error("You don't have access to this page.")
        st.stop()
    return user
