"""Sidebar navigation component."""

import streamlit as st

from app.database import ping


def render_sidebar() -> str:
    with st.sidebar:
        st.markdown("## Data Assistant")
        db_ok = ping()
        st.session_state["db_ok"] = db_ok

        tab = st.radio(
            " ",
            options=["🧪 Data Generation", "💬 Talk to your data"],
            label_visibility="collapsed",
        )
        status_icon = "🟢" if db_ok else "🔴"
        st.caption(f"{status_icon} PostgreSQL connected" if db_ok else f"{status_icon} PostgreSQL offline")

    return "Data Generation" if "Data Generation" in tab else "Talk to Your Data"
