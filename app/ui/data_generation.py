"""
Phase 1 — Data Generation Tab UI

Features:
  - DDL file upload (.sql, .txt, .ddl)
  - Prompt text box
  - Temperature slider + row count input
  - Generate button with streaming status
  - Per-table preview with row count dropdown
  - Per-table quick-edit (prompt → Submit)
  - CSV / ZIP download
"""

import io
import zipfile

import pandas as pd
import streamlit as st

from app.data_generator import generate_data, modify_table
from app.database import ping, store_table


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _df(table_data: dict) -> pd.DataFrame:
    cols = table_data.get("columns", [])
    rows = table_data.get("rows", [])
    return pd.DataFrame(rows, columns=cols) if rows else pd.DataFrame(columns=cols)


def _csv_bytes(table_data: dict) -> bytes:
    return _df(table_data).to_csv(index=False).encode("utf-8")


def _zip_all(tables: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in tables.items():
            zf.writestr(f"{name}.csv", _df(data).to_csv(index=False))
    return buf.getvalue()


# ─── Main render ──────────────────────────────────────────────────────────────

def render_data_generation():
    st.title("Data Generation")
    # ── Config panel ──────────────────────────────────────────────────────────
    col_left, col_right = st.columns([3, 2])

    with col_left:
        prompt = st.text_area(
            "Prompt",
            placeholder=(
                "Example: E-commerce with international customers, product categories, "
                "and orders from the last 24 months."
            ),
            height=100,
            key="gen_prompt",
        )

        uploaded = st.file_uploader(
            "Upload DDL Schema",
            type=["sql", "txt", "ddl", "json"],
        )
        if uploaded:
            ddl_content = uploaded.read().decode("utf-8")
            st.session_state["ddl_content"] = ddl_content
            st.success(f"Loaded: {uploaded.name}")

        if st.session_state.get("ddl_content"):
            with st.expander("Schema preview", expanded=False):
                st.code(st.session_state["ddl_content"][:3000], language="sql")

    with col_right:
        st.markdown("**Advanced Parameters**")
        temperature = st.slider(
            "Temperature",
            min_value=0.0, max_value=1.0, value=0.7, step=0.1,
        )
        row_count = st.number_input(
            "Rows per table",
            min_value=5, max_value=1000, value=20, step=5,
        )

        st.markdown("")
        generate_btn = st.button("Generate", use_container_width=True, type="primary", icon="⚡")

    # ── Generation ────────────────────────────────────────────────────────────
    if generate_btn:
        ddl = st.session_state.get("ddl_content", "")
        user_prompt = st.session_state.get("gen_prompt", "")

        if not ddl and not user_prompt:
            st.warning("Add a short description in the prompt box and/or upload a schema file to continue.")
            return

        status_box = st.empty()
        progress_bar = st.progress(0, text="Contacting Gemini…")

        with st.spinner("Generating synthetic data with Gemini 2.0 Flash…"):
            try:
                progress_bar.progress(20, text="Sending schema to Gemini…")
                status_box.info("🤖 Gemini is generating your data — this may take 10–30 seconds…")

                tables = generate_data(
                    ddl_content=ddl,
                    user_instructions=user_prompt,
                    row_count=int(row_count),
                    temperature=temperature,
                    session_id="streamlit_gen",
                )

                progress_bar.progress(80, text="Storing data…")
                st.session_state["generated_tables"] = tables
                st.session_state["data_stored"] = False

                # Try to persist to Postgres
                if ping():
                    errors = []
                    for tname, tdata in tables.items():
                        try:
                            store_table(tname, tdata["columns"], tdata["rows"])
                        except Exception as e:
                            errors.append(f"{tname}: {e}")
                    if not errors:
                        st.session_state["data_stored"] = True
                        st.session_state["db_ok"] = True
                    else:
                        st.warning(f"DB write issues: {'; '.join(errors)}")

                progress_bar.progress(100, text="Done!")
                status_box.success(f"Generated {len(tables)} table(s).")

            except Exception as e:
                progress_bar.empty()
                st.error(f"Generation failed: {e}")
                return

    # ── Preview & edit ────────────────────────────────────────────────────────
    tables = st.session_state.get("generated_tables", {})
    if not tables:
        return

    st.divider()
    st.subheader("Data Preview")

    # Header row
    col_h1, col_h2 = st.columns([3, 1])
    with col_h1:
        st.markdown(" ")
    with col_h2:
        zip_data = _zip_all(tables)
        st.download_button(
            "Download all (.zip)",
            data=zip_data,
            file_name="synthetic_data.zip",
            mime="application/zip",
            type="primary",
            use_container_width=True,
        )

    # Table selector
    table_names = list(tables.keys())
    selected_table = st.selectbox("Table", table_names, key="preview_table_select")

    if selected_table and selected_table in tables:
        tdata = tables[selected_table]
        df = _df(tdata)

        st.dataframe(df, use_container_width=True, height=320)

        # Individual CSV download
        col_dl, col_edit = st.columns([1, 3])
        with col_dl:
            st.download_button(
                f"Download {selected_table}.csv",
                data=_csv_bytes(tdata),
                file_name=f"{selected_table}.csv",
                mime="text/csv",
                type="primary",
                use_container_width=True,
            )

        # Quick edit
        st.markdown("Edit selected table")
        edit_col1, edit_col2 = st.columns([4, 1])
        with edit_col1:
            edit_prompt = st.text_input(
                "Edit instruction",
                placeholder='e.g. "Raise all prices by 20%"',
                label_visibility="collapsed",
                key=f"edit_prompt_{selected_table}",
            )
        with edit_col2:
            submit_edit = st.button(
                "Submit",
                key=f"edit_btn_{selected_table}",
                use_container_width=True,
                type="primary",
            )

        if submit_edit and edit_prompt:
            with st.spinner(f"Modifying {selected_table}…"):
                try:
                    updated = modify_table(
                        table_name=selected_table,
                        current_data=tdata,
                        instruction=edit_prompt,
                        session_id="streamlit_modify",
                    )
                    st.session_state["generated_tables"][selected_table] = updated

                    # Re-persist to DB
                    if ping():
                        store_table(selected_table, updated["columns"], updated["rows"])

                    st.success("Table updated.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Modification failed: {e}")

