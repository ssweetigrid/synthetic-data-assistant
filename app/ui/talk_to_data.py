"""
Phases 2 & 3 — Talk to Your Data Tab

Features:
  - Multi-turn conversational interface
  - Streaming responses
  - Inline table results (st.dataframe)
  - Inline chart results (st.bar_chart / st.line_chart)
  - SQL transparency (expandable)
  - Suggested starter questions
"""

from decimal import Decimal

import pandas as pd
import streamlit as st

from app.database import list_tables, ping, table_schema_summary
from app.query_engine import stream_query_response
from app.state import init_session_state


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _history_to_genai(chat_history: list[dict]) -> list[dict]:
    """Convert our internal history format to Google GenAI multi-turn format."""
    result = []
    for msg in chat_history:
        role = "model" if msg["role"] == "assistant" else "user"
        result.append({"role": role, "parts": [{"text": msg["content"]}]})
    return result


def _add_message(role: str, content: str, extras: dict | None = None):
    init_session_state()
    msg = {"role": role, "content": content}
    if extras:
        msg.update(extras)
    st.session_state["chat_history"].append(msg)


def _metric_label(column_name: str) -> str:
    return (column_name or "Value").replace("_", " ").strip().title()


def _metric_value(val):
    """st.metric only allows int, float, str, or None; Postgres NUMERIC comes as Decimal."""
    if val is None:
        return None
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, (int, float, str)):
        return val
    return str(val)


def _render_query_data(
    columns: list[str],
    rows: list[dict],
    result_type: str,
    chart: dict | None,
):
    """Show charts, highlight scalars with st.metric, otherwise a dataframe."""
    if not rows or not columns:
        return
    if chart:
        _render_chart(chart)
    if len(rows) == 1 and len(columns) == 1:
        c = columns[0]
        st.metric(label=_metric_label(c), value=_metric_value(rows[0].get(c)))
        return
    if len(rows) == 1 and len(columns) <= 8 and result_type != "chart":
        layout = st.columns(len(columns))
        for i, c in enumerate(columns):
            with layout[i]:
                st.metric(label=_metric_label(c), value=_metric_value(rows[0].get(c)))
        return
    st.dataframe(pd.DataFrame(rows, columns=columns), use_container_width=True)


def _filter_schema_summary(full_summary: str, selected_table: str) -> str:
    if selected_table == "All tables":
        return full_summary
    lines = [ln for ln in full_summary.splitlines() if f"`{selected_table}`" in ln]
    return "\n".join(lines) if lines else full_summary


# ─── Render ───────────────────────────────────────────────────────────────────

def render_talk_to_data():
    init_session_state()
    st.title("Talk to your data")

    # Guard: need data
    tables_in_memory = st.session_state.get("generated_tables", {})
    db_ok = ping()
    db_tables = list_tables() if db_ok else []

    if not tables_in_memory and not db_tables:
        st.info("No dataset yet. Generate data first, then return to this tab.")
        return

    # Schema summary strip
    if db_ok and db_tables:
        scope_options = ["All tables"] + db_tables
        selected_scope = st.selectbox(
            "Select data",
            scope_options,
            key="talk_scope_table",
            help="Choose a table focus for this chat.",
        )
        summary = _filter_schema_summary(table_schema_summary(), selected_scope)
        title = f"Database schema ({len(db_tables)} tables)" if selected_scope == "All tables" else f"Database schema (1 table: {selected_scope})"
        with st.expander(title, expanded=False):
            st.code(summary, language="sql")
    elif tables_in_memory:
        st.warning(
            "PostgreSQL is not reachable — chat needs the database. Start Docker Compose (app + db) to query.",
            icon="⚠️",
        )

    # Chat controls
    ctl1, ctl2 = st.columns([4, 1])
    with ctl1:
        st.caption("Ask a question in natural language. SQL and results will appear inline.")
    with ctl2:
        if st.button("Clear chat", type="secondary", use_container_width=True):
            st.session_state["chat_history"] = []
            st.rerun()

    quick_prompts = [
        "Show top 5 rows from each table",
        "Which restaurant has the highest order count?",
        "Show average order value by restaurant",
    ]
    qp_cols = st.columns(3)
    for idx, prompt in enumerate(quick_prompts):
        with qp_cols[idx]:
            if st.button(prompt, key=f"talk_qp_{idx}", use_container_width=True):
                _handle_query(prompt, db_ok)

    st.divider()

    # Chat history
    for msg in st.session_state.get("chat_history", []):
        role = msg["role"]
        with st.chat_message(role):
            st.markdown(msg["content"])

            if not msg.get("error") and msg.get("table_columns") and msg.get("table_rows") is not None:
                _render_query_data(
                    msg["table_columns"],
                    msg["table_rows"],
                    msg.get("result_type", "table"),
                    msg.get("chart"),
                )

            # Show SQL in expander
            if msg.get("sql"):
                with st.expander("SQL that ran", expanded=False):
                    st.code(msg["sql"], language="sql")

            if msg.get("error"):
                st.error(f"SQL error: {msg['error']}")

    user_input = st.chat_input("Ask a question about your tables…")
    if user_input:
        _handle_query(user_input, db_ok)


def _handle_query(user_message: str, db_ok: bool):
    # Show user message
    _add_message("user", user_message)
    with st.chat_message("user"):
        st.markdown(user_message)

    # Stream assistant response (no custom avatar — avoids Streamlit image-load errors on some versions)
    with st.chat_message("assistant"):
        text_placeholder = st.empty()
        accumulated = ""

        if not db_ok:
            text_placeholder.warning(
                "PostgreSQL is not available. Please start the Docker stack to enable data querying."
            )
            _add_message("assistant", "⚠️ Database unavailable. Please start the Docker stack.")
            return

        hist = st.session_state.get("chat_history", [])
        genai_history = _history_to_genai(hist[:-1])

        final_response = None
        try:
            scoped_message = user_message
            selected_scope = st.session_state.get("talk_scope_table", "All tables")
            if selected_scope and selected_scope != "All tables":
                scoped_message = (
                    f"For this question, focus on table `{selected_scope}` when possible.\n\n"
                    f"{user_message}"
                )
            for chunk, final in stream_query_response(
                user_message=scoped_message,
                chat_history=genai_history,
                session_id="streamlit_chat",
            ):
                if final is None:
                    accumulated += chunk
                    text_placeholder.markdown(accumulated + "▌")
                else:
                    final_response = final

            if final_response:
                text_placeholder.markdown(final_response.text or accumulated)

                if not final_response.error and final_response.table_rows and final_response.table_columns:
                    _render_query_data(
                        final_response.table_columns,
                        final_response.table_rows,
                        final_response.result_type,
                        final_response.chart,
                    )

                # SQL expander
                if final_response.sql:
                    with st.expander("SQL that ran", expanded=False):
                        st.code(final_response.sql, language="sql")

                if final_response.error:
                    st.error(f"SQL error: {final_response.error}")

                # Persist to session state
                _add_message(
                    "assistant",
                    final_response.text or accumulated,
                    extras={
                        "table_columns": final_response.table_columns,
                        "table_rows": final_response.table_rows,
                        "chart": final_response.chart,
                        "result_type": final_response.result_type,
                        "sql": final_response.sql,
                        "error": final_response.error,
                    },
                )
            else:
                text_placeholder.markdown(accumulated)
                _add_message("assistant", accumulated)

        except Exception as e:
            err_msg = f"❌ Error: {e}"
            text_placeholder.error(err_msg)
            _add_message("assistant", err_msg)


def _render_chart(chart: dict):
    """Render a chart dict using Streamlit native charts."""
    labels = chart.get("labels", [])
    values = chart.get("values", [])
    title = chart.get("title", "")
    chart_type = chart.get("type", "bar")

    if not labels or not values:
        return

    df_chart = pd.DataFrame({"value": values}, index=labels)

    st.markdown(f"**{title}**")
    if chart_type == "line":
        st.line_chart(df_chart)
    else:
        st.bar_chart(df_chart)
