"""Streamlit session state initialisation."""

import streamlit as st


def init_session_state() -> None:
    if "chat_history" not in st.session_state:
        st.session_state["chat_history"] = []
    if "generated_tables" not in st.session_state:
        st.session_state["generated_tables"] = {}
    if "data_stored" not in st.session_state:
        st.session_state["data_stored"] = False
