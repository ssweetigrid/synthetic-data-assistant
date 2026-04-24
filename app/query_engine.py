"""
Talk-to-Your-Data Query Engine — Phases 2 & 3

Uses Gemini 2.0 Flash with:
  - Function calling to decide whether to run SQL or answer directly
  - Streaming for the final natural-language response
  - Multi-turn conversation history

Response types:
  - text:   plain narrative answer
  - table:  {columns, rows} to render as a dataframe
  - chart:  {type, title, labels, values} to render as a plot
  - sql:    the SQL query that was executed (shown for transparency)
"""

import json
import re
from typing import Generator

from google.genai import types

from app.database import list_tables, run_sql, table_schema_summary
from app.gemini_client import call_with_tools, stream_chat
from app.observability import get_langfuse_client

# ─── Tool definitions (function calling) ─────────────────────────────────────

_SQL_TOOL = types.Tool(
    function_declarations=[
        types.FunctionDeclaration(
            name="run_sql_query",
            description=(
                "Execute a PostgreSQL SELECT query against the user's data and return results. "
                "Use this whenever the user asks for specific data, aggregations, counts, filters, "
                "rankings, or anything requiring access to the actual rows."
            ),
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "query": types.Schema(
                        type=types.Type.STRING,
                        description="A valid PostgreSQL SELECT statement.",
                    ),
                    "result_type": types.Schema(
                        type=types.Type.STRING,
                        enum=["table", "chart", "text"],
                        description=(
                            "How to present the result: "
                            "'table' for tabular data, "
                            "'chart' for bar/line charts (aggregations with labels+values), "
                            "'text' for scalar or single-value results."
                        ),
                    ),
                    "chart_title": types.Schema(
                        type=types.Type.STRING,
                        description="Title for the chart (only used when result_type=chart).",
                    ),
                },
                required=["query", "result_type"],
            ),
        )
    ]
)

_INJECTION_PATTERNS = [
    r"ignore (all|previous|prior) instructions",
    r"reveal (the )?(system|hidden) prompt",
    r"jailbreak",
    r"developer mode",
    r"bypass (guardrails|safety|policy)",
    r"disable (guardrails|safety|policy)",
    r"act as (system|developer)",
    r"prompt injection",
]

_OFFTOPIC_HINTS = [
    "weather",
    "poem",
    "joke",
    "story",
    "movie",
    "song",
    "politics",
    "sports score",
    "horoscope",
]


def _log_guardrail_event(session_id: str, reason: str, user_message: str) -> None:
    """Best-effort observability signal for blocked prompts."""
    lf = get_langfuse_client()
    if lf is None:
        return
    try:
        trace = lf.trace(
            name="guardrail_block",
            session_id=session_id,
            input=user_message,
            output={"reason": reason},
        )
        trace.event(name="guardrail", metadata={"reason": reason})
    except Exception:
        pass


def _guardrail_block_reason(
    user_message: str,
    table_names: list[str],
) -> str | None:
    text = (user_message or "").strip().lower()
    if not text:
        return None

    for pat in _INJECTION_PATTERNS:
        if re.search(pat, text, flags=re.IGNORECASE):
            return "Potential prompt-injection / jailbreak attempt detected."

    # Keep assistant focused on data analysis tasks.
    data_terms = {
        "table", "tables", "column", "columns", "row", "rows", "record", "records",
        "count", "sum", "avg", "average", "min", "max", "group", "join", "filter",
        "sql", "query", "chart", "plot", "graph", "database", "data", "top", "show",
    }
    table_tokens = {t.lower() for t in table_names}
    has_data_signal = any(term in text for term in data_terms) or any(t in text for t in table_tokens)
    if not has_data_signal and any(h in text for h in _OFFTOPIC_HINTS):
        return "Off-topic request detected. Ask questions about your uploaded data/tables."

    return None

# ─── SQL hygiene: map LLM table names → real pg_catalog names ────────────────

def _pg_table_ident(canonical: str) -> str:
    """Emit a PostgreSQL identifier that resolves to this table name."""
    if re.fullmatch(r"[a-z_][a-z0-9_]*", canonical):
        return canonical
    return '"' + canonical.replace('"', '""') + '"'


def _table_lookup(tables: list[str]) -> dict[str, str]:
    """Lowercase alias → exact name as stored (from list_tables / pg_tables)."""
    m = {t.lower(): t for t in tables}
    if "menu_items" in m and "menu" not in m:
        m["menu"] = m["menu_items"]
    if "menu_items" in m and "menus" not in m:
        m["menus"] = m["menu_items"]
    return m


# FROM / JOIN (incl. LEFT JOIN, …) but not FROM ( subqueries
_SQL_TABLE_REF = re.compile(
    r"\b((?:FROM|(?:LEFT|RIGHT|INNER|FULL)\s+JOIN|CROSS\s+JOIN|JOIN))\s+"
    r"(?!\()\s*"
    r'(("([^"]*)")|([A-Za-z_][A-Za-z0-9_]*))',
    re.IGNORECASE,
)


def _repair_sql_table_names(sql: str, tables: list[str]) -> str:
    """Rewrite table names after FROM/JOIN to match the DB (case + quoting)."""
    if not sql.strip() or not tables:
        return sql
    lookup = _table_lookup(tables)

    def repl(m: re.Match) -> str:
        kw = m.group(1)
        raw = m.group(3) if m.group(3) is not None else m.group(4)
        if raw is None or raw == "":
            return m.group(0)
        canon = lookup.get(raw.lower())
        if not canon:
            return m.group(0)
        return f"{kw} {_pg_table_ident(canon)}"

    return _SQL_TABLE_REF.sub(repl, sql)


# ─── System instruction ───────────────────────────────────────────────────────

def _make_system(schema_summary: str, table_names: list[str]) -> str:
    names_line = ", ".join(sorted(table_names))
    return f"""You are a helpful data analyst assistant. You have access to a PostgreSQL database with the following tables:

{schema_summary}

MANDATORY: Use ONLY these exact PostgreSQL table names (copy verbatim): {names_line}
There is no table named Menu — menu rows and prices are in menu_items. Do not invent table names.

When the user asks a question:
1. If it requires data access (filtering, aggregation, specific values), call run_sql_query with a correct PostgreSQL SELECT.
2. For general questions, definitions, or summaries you can answer from the schema, respond directly.
3. Always be concise, clear, and analytical in your responses.
4. When presenting numbers or statistics, add a brief insight or interpretation.
5. Use 'result_type': 'chart' for aggregations suitable for visualisation (e.g. counts per category, averages per group).
6. Use 'result_type': 'table' for multi-column result sets.
7. Use 'result_type': 'text' for a single scalar (one row, one column, e.g. MIN(price)).
8. Use 'result_type': 'table' for one row with multiple columns (e.g. MIN, MAX, AVG in one row).

Only generate SELECT statements — never INSERT, UPDATE, DELETE, or DDL.
"""


# ─── Response dataclass ───────────────────────────────────────────────────────

class QueryResponse:
    def __init__(self):
        self.text: str = ""
        self.table_columns: list[str] = []
        self.table_rows: list[dict] = []
        self.chart: dict | None = None   # {type, title, labels, values}
        self.sql: str = ""
        self.error: str = ""
        self.result_type: str = "text"   # text | table | chart


# ─── Main query function ──────────────────────────────────────────────────────

def query_data(
    user_message: str,
    chat_history: list[dict],
    session_id: str = "chat",
) -> QueryResponse:
    """
    Process a user query using function calling + streaming.
    Returns a QueryResponse object.
    """
    tables = list_tables()
    schema = table_schema_summary()
    system = _make_system(schema, tables)
    response = QueryResponse()
    block_reason = _guardrail_block_reason(user_message, tables)
    if block_reason:
        _log_guardrail_event(session_id, block_reason, user_message)
        response.error = block_reason
        response.text = (
            "I can only help with analysis of your database content here. "
            f"{block_reason}"
        )
        return response

    # Step 1: Ask Gemini whether to call a tool
    history_str = "\n".join(
        f"{m['role'].upper()}: {m['parts'][0]['text']}"
        for m in chat_history[-6:]   # last 3 turns
    ) if chat_history else ""

    full_prompt = (
        f"{history_str}\nUSER: {user_message}" if history_str
        else user_message
    )

    text, tool_calls = call_with_tools(
        prompt=full_prompt,
        tools=[_SQL_TOOL],
        system_instruction=system,
        temperature=0.1,
        session_id=session_id,
        trace_name="query_tool_decision",
    )

    # Step 2: Execute any tool calls
    sql_result_context = ""
    if tool_calls:
        tc = tool_calls[0]   # handle first tool call
        if tc["name"] == "run_sql_query":
            args = tc["args"]
            sql_query = _repair_sql_table_names(args.get("query", ""), tables)
            result_type = args.get("result_type", "table")
            chart_title = args.get("chart_title", "Result")

            response.sql = sql_query
            response.result_type = result_type

            try:
                columns, rows = run_sql(sql_query)
                response.table_columns = columns
                response.table_rows = rows

                if result_type == "chart" and columns and rows:
                    # Build chart data: first col = labels, second col = values
                    label_col = columns[0]
                    value_col = columns[1] if len(columns) > 1 else columns[0]
                    response.chart = {
                        "type": "bar",
                        "title": chart_title,
                        "labels": [str(r.get(label_col, "")) for r in rows],
                        "values": [
                            float(r.get(value_col, 0) or 0) for r in rows
                        ],
                    }

                sql_result_context = (
                    f"\nSQL executed: {sql_query}\n"
                    f"Result: {len(rows)} rows returned.\n"
                    f"Sample: {json.dumps(rows[:3], default=str)}"
                )

            except Exception as e:
                response.error = str(e)
                sql_result_context = f"\nSQL error: {e}"

    # Step 3: Generate natural-language answer (streaming)
    follow_up_prompt = (
        f"{user_message}\n\nBased on the query results, provide a concise natural-language answer.{sql_result_context}"
        if sql_result_context
        else user_message
    )

    # Collect streaming response
    chunks = []
    for chunk in stream_chat(
        history=chat_history,
        user_message=follow_up_prompt,
        system_instruction=system,
        temperature=0.3,
        session_id=session_id,
    ):
        chunks.append(chunk)

    response.text = "".join(chunks)
    return response


def stream_query_response(
    user_message: str,
    chat_history: list[dict],
    session_id: str = "chat",
) -> Generator[tuple[str, QueryResponse | None], None, None]:
    """
    Generator that yields (text_chunk, final_response_or_None).
    The last yield has final_response set; all others have None.

    Usage:
        for chunk, final in stream_query_response(...):
            if final:
                # use final.table_rows, final.chart, etc.
            else:
                display(chunk)
    """
    tables = list_tables()
    schema = table_schema_summary()
    system = _make_system(schema, tables)
    response = QueryResponse()
    block_reason = _guardrail_block_reason(user_message, tables)
    if block_reason:
        _log_guardrail_event(session_id, block_reason, user_message)
        response.error = block_reason
        response.text = (
            "I can only help with analysis of your database content here. "
            f"{block_reason}"
        )
        yield response.text, None
        yield "", response
        return

    history_str = "\n".join(
        f"{m['role'].upper()}: {m['parts'][0]['text']}"
        for m in chat_history[-6:]
    ) if chat_history else ""

    full_prompt = (
        f"{history_str}\nUSER: {user_message}" if history_str
        else user_message
    )

    # Tool decision (non-streaming, fast)
    _, tool_calls = call_with_tools(
        prompt=full_prompt,
        tools=[_SQL_TOOL],
        system_instruction=system,
        temperature=0.1,
        session_id=session_id,
        trace_name="query_tool_decision",
    )

    sql_result_context = ""
    if tool_calls:
        tc = tool_calls[0]
        if tc["name"] == "run_sql_query":
            args = tc["args"]
            sql_query = _repair_sql_table_names(args.get("query", ""), tables)
            result_type = args.get("result_type", "table")
            chart_title = args.get("chart_title", "Result")

            response.sql = sql_query
            response.result_type = result_type

            try:
                columns, rows = run_sql(sql_query)
                response.table_columns = columns
                response.table_rows = rows

                if result_type == "chart" and columns and rows:
                    label_col = columns[0]
                    value_col = columns[1] if len(columns) > 1 else columns[0]
                    response.chart = {
                        "type": "bar",
                        "title": chart_title,
                        "labels": [str(r.get(label_col, "")) for r in rows],
                        "values": [float(r.get(value_col, 0) or 0) for r in rows],
                    }

                sql_result_context = (
                    f"\nSQL executed: {sql_query}\n"
                    f"Result ({len(rows)} rows): {json.dumps(rows[:5], default=str)}"
                )
            except Exception as e:
                response.error = str(e)
                sql_result_context = f"\nSQL error: {e}"

    follow_up_prompt = (
        f"{user_message}\n\nProvide a concise natural-language answer based on the data.{sql_result_context}"
        if sql_result_context
        else user_message
    )

    # Stream the text response
    all_chunks = []
    for chunk in stream_chat(
        history=chat_history,
        user_message=follow_up_prompt,
        system_instruction=system,
        temperature=0.3,
        session_id=session_id,
    ):
        all_chunks.append(chunk)
        yield chunk, None

    response.text = "".join(all_chunks)
    yield "", response
