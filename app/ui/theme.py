"""Global Streamlit theme: typography, colors, and component polish."""

import streamlit as st


def inject_global_theme() -> None:
    st.markdown(
        """
<style>
    #MainMenu, footer, header { visibility: hidden; height: 0; }
    .block-container {
        padding-top: 1.0rem !important;
        padding-bottom: 1.4rem !important;
        max-width: 1180px !important;
    }
    .stApp {
        background: #f5f6f8 !important;
        color: #111827 !important;
    }
    [data-testid="stSidebar"] {
        background: #eef1f4 !important;
        border-right: 1px solid #e5e7eb !important;
    }
    [data-testid="stSidebar"] h1,
    [data-testid="stSidebar"] h2,
    [data-testid="stSidebar"] h3,
    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] span,
    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] div {
        color: #111827 !important;
    }
    [data-testid="stCaptionContainer"] {
        color: #6b7280 !important;
    }
    h1, h2, h3, h4 {
        color: #111827 !important;
        letter-spacing: 0;
    }

    .stButton > button {
        border-radius: 8px !important;
        border: 1px solid #d2d7df !important;
        background: #ffffff !important;
        color: #111827 !important;
        min-height: 40px !important;
    }
    .stButton > button * {
        color: #111827 !important;
    }
    .stButton > button[kind="primary"] {
        background: #1e293b !important;
        color: #ffffff !important;
        border: 1px solid #1e293b !important;
    }
    .stButton > button[kind="primary"] * {
        color: #ffffff !important;
    }
    [data-testid="stDownloadButton"] > button {
        background: #1e293b !important;
        color: #ffffff !important;
        border: 1px solid #1e293b !important;
        border-radius: 8px !important;
        font-weight: 600 !important;
        min-height: 40px !important;
    }
    [data-testid="stDownloadButton"] > button span,
    [data-testid="stDownloadButton"] > button p,
    [data-testid="stDownloadButton"] > button div,
    [data-testid="stDownloadButton"] > button * {
        color: #ffffff !important;
        fill: #ffffff !important;
        opacity: 1 !important;
    }
    .stTextInput input, .stTextArea textarea, [data-baseweb="input"] input,
    [data-baseweb="textarea"] textarea, [data-baseweb="select"] > div,
    [data-testid="stNumberInput"] input {
        background: #ffffff !important;
        border: 1px solid #d2d7df !important;
        border-radius: 8px !important;
        color: #111827 !important;
    }

    [data-testid="stNumberInput"] button {
        background: #1e293b !important;
        color: #ffffff !important;
        border: 1px solid #1e293b !important;
    }
    [data-testid="stNumberInput"] button * {
        color: #ffffff !important;
    }

    [data-testid="stSlider"] [role="slider"] {
        border: 2px solid #2563eb !important;
        background: #2563eb !important;
    }
    [data-testid="stSlider"] [data-baseweb="slider"] > div > div {
        background: #2563eb !important;
    }

    [data-testid="stMetric"] {
        background: #ffffff !important;
        border: 1px solid #e5e7eb !important;
        border-radius: 8px !important;
        padding: 0.65rem 0.8rem !important;
    }
    [data-testid="stMetricLabel"], [data-testid="stMetricLabel"] * {
        color: #6b7280 !important;
    }
    [data-testid="stMetricValue"], [data-testid="stMetricValue"] * {
        color: #111827 !important;
    }
    [data-testid="stExpander"] details {
        background: #ffffff !important;
        border: 1px solid #d7dce4 !important;
        border-radius: 8px !important;
    }

    [data-testid="stDataFrame"] {
        border: 1px solid #d7dce4 !important;
        border-radius: 8px !important;
        overflow: hidden !important;
    }

    [data-testid="stFileUploader"] section {
        background: #1f2937 !important;
        border: 1px solid #1f2937 !important;
        border-radius: 8px !important;
    }
    [data-testid="stFileUploader"] section * {
        color: #e5e7eb !important;
    }
    [data-testid="stFileUploader"] small {
        color: #cbd5e1 !important;
    }
    [data-testid="stFileUploader"] button {
        background: #111827 !important;
        color: #f9fafb !important;
        border: 1px solid #374151 !important;
        border-radius: 8px !important;
    }
    [data-testid="stFileUploader"] button * {
        color: #f9fafb !important;
    }

    [data-testid="stSidebar"] [data-testid="stRadio"] label {
        background: #f6f7f9 !important;
        border: 1px solid #d9dee6 !important;
        border-radius: 8px !important;
        padding: 0.55rem 0.7rem !important;
        margin: 0.35rem 0 !important;
        transition: border-color 0.15s ease !important;
    }
    [data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) {
        border-color: #2563eb !important;
        background: #ffffff !important;
    }

    [data-testid="stChatMessage"] {
        background: #ffffff !important;
        border: 1px solid #d7dce4 !important;
        border-radius: 10px !important;
        padding: 0.65rem 0.9rem !important;
        margin-bottom: 0.75rem !important;
    }
    [data-testid="stCodeBlock"] pre,
    [data-testid="stCode"] pre {
        background: #1e293b !important;
        color: #f8fafc !important;
        border-radius: 8px !important;
        border: 1px solid #1e293b !important;
    }
    [data-testid="stCodeBlock"] pre * ,
    [data-testid="stCode"] pre * {
        color: #f8fafc !important;
    }
    [data-testid="stBottomBlockContainer"] {
        background: #f5f6f8 !important;
        border-top: 1px solid #e5e7eb !important;
    }
    [data-testid="stChatInput"] {
        background: #f5f6f8 !important;
        padding-top: 0.35rem !important;
    }
    [data-testid="stChatInput"] input {
        background: #ffffff !important;
        border: 1px solid #cfd4dc !important;
        color: #111827 !important;
        border-radius: 999px !important;
    }
    [data-testid="stChatInput"] button {
        background: #1e293b !important;
        border: 1px solid #1e293b !important;
    }
    [data-testid="stChatInput"] button * {
        color: #ffffff !important;
    }
    [data-testid="stMarkdownContainer"],
    [data-testid="stMarkdownContainer"] p,
    [data-testid="stMarkdownContainer"] span,
    [data-testid="stWidgetLabel"],
    [data-testid="stWidgetLabel"] * {
        color: #111827 !important;
    }
</style>
""",
        unsafe_allow_html=True,
    )
