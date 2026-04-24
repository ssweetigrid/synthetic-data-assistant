"""
Synthetic Data Generation Engine — Phase 1

Uses Gemini 2.0 Flash (JSON structured output) to generate
realistic, constraint-respecting synthetic data for a given DDL schema.

Flow:
  1. Parse DDL → list[TableDef]
  2. Build a detailed prompt with schema + user instructions
  3. Call Gemini with response_mime_type=application/json
  4. Return {table_name: {"columns": [...], "rows": [...]}}
"""

import json
from typing import Generator

from app.ddl_parser import TableDef, parse_schema, schema_to_prompt_context
from app.gemini_client import generate_json, stream_text


# ─── Prompt templates ─────────────────────────────────────────────────────────

_SYSTEM = """You are an expert synthetic data engineer.
Your job is to generate realistic, diverse, and constraint-respecting test data
for the SQL schema provided. Follow ALL rules below strictly.

Output rules:
- Respond ONLY with a valid JSON object — no markdown, no prose.
- Top-level key: "tables"
- Each entry: "table_name": {"columns": ["col1", ...], "rows": [{...}, ...]}
- Every row must include every column listed in that table's columns array.
- Respect all constraints: PRIMARY KEY (unique, non-null), FOREIGN KEY (must reference valid PKs), NOT NULL.
- Generate realistic, human-like values: real-sounding names, valid emails, realistic dates, prices, etc.
- Foreign key columns must only contain values that exist as primary keys in the referenced table.
- Process tables in dependency order (referenced tables first).
"""

_SYSTEM_SINGLE_TABLE = """You generate data for ONE SQL table at a time.
Respond ONLY with valid JSON in this exact shape:
{"columns": ["col1", ...], "rows": [{"col1": "...", ...}]}

Rules:
- Include every listed column in each row.
- Respect PK/FK/NOT NULL constraints.
- Use realistic values.
- Keep string fields concise.
- Return JSON only (no markdown, no prose)."""


def _build_prompt(
    tables: list[TableDef],
    user_instructions: str,
    row_count: int,
    temperature_hint: float,
) -> str:
    schema_ctx = schema_to_prompt_context(tables)
    diversity = "conservative and realistic" if temperature_hint < 0.4 else \
                "moderately diverse" if temperature_hint < 0.7 else \
                "highly diverse and creative"

    lines = [
        f"Schema to generate data for:\n\n{schema_ctx}",
        f"\nGenerate exactly {row_count} rows per table.",
        f"Data style: {diversity} (temperature={temperature_hint:.1f}).",
    ]
    if user_instructions.strip():
        lines.append(f"\nAdditional user instructions:\n{user_instructions.strip()}")

    lines.append("\nRespond with a single JSON object as described in the system instructions.")
    return "\n".join(lines)


def _build_freeform_prompt(
    user_instructions: str,
    row_count: int,
    temperature_hint: float,
) -> str:
    return f"""No DDL schema was provided. Infer a sensible schema from the user's instructions below
and generate synthetic data for it.

User instructions: {user_instructions.strip() or "Generate a typical e-commerce database with users, products, orders, order_items tables."}

Generate exactly {row_count} rows per table.
Data style hint (temperature={temperature_hint:.1f}): {"creative and diverse" if temperature_hint > 0.6 else "realistic and consistent"}.

Respond with a single JSON object: {{"tables": {{"table_name": {{"columns": [...], "rows": [...]}}}}}}"""


def _dependency_order(tables: list[TableDef]) -> list[TableDef]:
    """
    Return tables in FK-friendly order using a simple topological sort.
    Falls back to input order for any remaining cycles/unknown refs.
    """
    by_name = {t.name: t for t in tables}
    deps: dict[str, set[str]] = {t.name: set() for t in tables}
    rev: dict[str, set[str]] = {t.name: set() for t in tables}
    indeg: dict[str, int] = {t.name: 0 for t in tables}

    for t in tables:
        for fk in t.foreign_keys:
            ref = fk.get("ref_table")
            if ref in by_name and ref != t.name and ref not in deps[t.name]:
                deps[t.name].add(ref)
                rev[ref].add(t.name)
                indeg[t.name] += 1

    queue = [t.name for t in tables if indeg[t.name] == 0]
    ordered_names: list[str] = []
    while queue:
        cur = queue.pop(0)
        ordered_names.append(cur)
        for nxt in rev[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)

    # If any remain (cycle), append in original order.
    seen = set(ordered_names)
    for t in tables:
        if t.name not in seen:
            ordered_names.append(t.name)

    return [by_name[n] for n in ordered_names]


def _fk_guidance(table: TableDef, generated: dict[str, dict]) -> str:
    """Build compact FK value hints from already generated parent tables."""
    hints = []
    for fk in table.foreign_keys:
        col = fk.get("column", "")
        ref_table = fk.get("ref_table", "")
        ref_col = fk.get("ref_column", "")
        parent = generated.get(ref_table)
        if not parent:
            continue
        rows = parent.get("rows", []) or []
        vals = []
        for r in rows:
            if ref_col in r:
                vals.append(r[ref_col])
        uniq = []
        seen = set()
        for v in vals:
            key = str(v)
            if key not in seen:
                seen.add(key)
                uniq.append(v)
            if len(uniq) >= 30:
                break
        if uniq:
            hints.append(
                f"- `{col}` must reference `{ref_table}.{ref_col}`. "
                f"Use only these existing values: {uniq}"
            )
    return "\n".join(hints)


def _single_table_prompt(
    table: TableDef,
    row_count: int,
    temperature_hint: float,
    user_instructions: str,
    fk_hint: str,
) -> str:
    cols_desc = []
    for c in table.columns:
        flags = []
        if c.primary_key:
            flags.append("PK")
        if not c.nullable:
            flags.append("NOT NULL")
        if c.references:
            flags.append(f"FK→{c.references}")
        flag_txt = f" [{', '.join(flags)}]" if flags else ""
        cols_desc.append(f"- {c.name} {c.data_type}{flag_txt}")

    diversity = (
        "conservative and realistic"
        if temperature_hint < 0.4
        else "moderately diverse"
        if temperature_hint < 0.7
        else "diverse but realistic"
    )

    extra = user_instructions.strip()
    return (
        f"Generate synthetic rows for ONE table: `{table.name}`\n\n"
        f"Columns:\n{chr(10).join(cols_desc)}\n\n"
        f"Generate exactly {row_count} rows.\n"
        f"Data style: {diversity} (temperature={temperature_hint:.1f}).\n"
        f"{'Additional instructions: ' + extra if extra else ''}\n\n"
        f"{'Foreign key constraints:\n' + fk_hint if fk_hint else ''}\n"
    )


def _extract_single_table_result(result: dict, table_name: str) -> dict:
    """Accept a few JSON shapes and normalize to {'columns': [...], 'rows': [...]}."""
    if "columns" in result and "rows" in result:
        return {"columns": result["columns"], "rows": result["rows"]}

    if table_name in result and isinstance(result[table_name], dict):
        t = result[table_name]
        if "columns" in t and "rows" in t:
            return {"columns": t["columns"], "rows": t["rows"]}

    tables_obj = result.get("tables")
    if isinstance(tables_obj, dict):
        if table_name in tables_obj and isinstance(tables_obj[table_name], dict):
            t = tables_obj[table_name]
            if "columns" in t and "rows" in t:
                return {"columns": t["columns"], "rows": t["rows"]}
        for v in tables_obj.values():
            if isinstance(v, dict) and "columns" in v and "rows" in v:
                return {"columns": v["columns"], "rows": v["rows"]}

    for v in result.values():
        if isinstance(v, dict) and "columns" in v and "rows" in v:
            return {"columns": v["columns"], "rows": v["rows"]}

    raise ValueError(f"Unexpected single-table response format for {table_name}: {list(result.keys())}")


def _generate_table_by_table(
    tables: list[TableDef],
    user_instructions: str,
    row_count: int,
    temperature: float,
    session_id: str,
) -> dict:
    generated: dict[str, dict] = {}
    ordered = _dependency_order(tables)

    for table in ordered:
        attempts = [int(row_count), max(10, int(row_count) // 2), 5]
        seen_rows = set()
        attempts = [n for n in attempts if not (n in seen_rows or seen_rows.add(n))]

        last_error: Exception | None = None
        for rows_try in attempts:
            fk_hint = _fk_guidance(table, generated)
            prompt = _single_table_prompt(
                table=table,
                row_count=rows_try,
                temperature_hint=temperature,
                user_instructions=user_instructions,
                fk_hint=fk_hint,
            )
            try:
                result = generate_json(
                    prompt=prompt,
                    system_instruction=_SYSTEM_SINGLE_TABLE,
                    temperature=min(temperature, 0.6),
                    max_output_tokens=8192,
                    session_id=f"{session_id}_{table.name}",
                    trace_name="data_generation_single_table",
                )
                tdata = _extract_single_table_result(result, table.name)
                cols = tdata.get("columns", [])
                rows = tdata.get("rows", [])
                if not isinstance(cols, list) or not isinstance(rows, list):
                    raise ValueError("Invalid columns/rows shape")
                generated[table.name] = {"columns": cols, "rows": rows}
                last_error = None
                break
            except Exception as e:
                last_error = e
                continue

        if last_error is not None:
            raise ValueError(
                f"Failed generating table `{table.name}` after retries: {last_error}"
            ) from last_error

    return generated


# ─── Main generator ───────────────────────────────────────────────────────────

def generate_data(
    ddl_content: str,
    user_instructions: str,
    row_count: int = 20,
    temperature: float = 0.7,
    session_id: str = "gen",
) -> dict:
    """
    Generate synthetic data. Returns:
    {
      "table_name": {"columns": [...], "rows": [{...}, ...]}
    }
    Raises ValueError on parse/generation failure.
    """
    tables = parse_schema(ddl_content) if ddl_content.strip() else []

    # Large schemas can cause truncated/invalid JSON from the model.
    # Retry with smaller row targets to keep response size manageable.
    retry_rows: list[int] = []
    for candidate in [int(row_count), max(10, int(row_count) // 2), 5]:
        if candidate not in retry_rows:
            retry_rows.append(candidate)

    last_error: Exception | None = None
    for i, rows_try in enumerate(retry_rows, start=1):
        if tables:
            prompt = _build_prompt(tables, user_instructions, rows_try, temperature)
        else:
            prompt = _build_freeform_prompt(user_instructions, rows_try, temperature)

        if i > 1:
            prompt += (
                "\n\nImportant: Keep values concise and avoid overly long text fields. "
                "Return strictly valid JSON only."
            )

        try:
            result = generate_json(
                prompt=prompt,
                system_instruction=_SYSTEM,
                temperature=temperature,
                max_output_tokens=16384,
                session_id=session_id,
                trace_name="data_generation",
            )

            # Normalise: handle both {"tables": {...}} and flat {table: {...}}
            if "tables" in result and isinstance(result["tables"], dict):
                return result["tables"]
            return result
        except Exception as e:
            last_error = e

    # Final fallback: generate one table at a time to avoid oversized JSON payloads.
    if tables:
        return _generate_table_by_table(
            tables=tables,
            user_instructions=user_instructions,
            row_count=row_count,
            temperature=temperature,
            session_id=session_id,
        )

    raise ValueError(
        "Generation failed after retries (model returned invalid/truncated JSON). "
        "Try a smaller row count or a simpler schema prompt."
    ) from last_error


# ─── Streaming progress (yields status lines) ─────────────────────────────────

def generate_data_streaming(
    ddl_content: str,
    user_instructions: str,
    row_count: int = 20,
    temperature: float = 0.7,
    session_id: str = "gen",
) -> Generator[str, None, str]:
    """
    Yields streaming status text chunks (for Streamlit's st.write_stream).
    The final value (via StopIteration) is NOT the data — call generate_data()
    for the actual structured result.

    Use this only to show a live progress indicator in the UI.
    """
    tables = parse_schema(ddl_content) if ddl_content.strip() else []
    if tables:
        prompt = _build_prompt(tables, user_instructions, row_count, temperature)
    else:
        prompt = _build_freeform_prompt(user_instructions, row_count, temperature)

    yield from stream_text(
        prompt=prompt,
        system_instruction=_SYSTEM,
        temperature=temperature,
        max_output_tokens=8192,
        session_id=session_id,
        trace_name="data_generation_stream",
    )


# ─── Table modification ───────────────────────────────────────────────────────

_MODIFY_SYSTEM = """You are a data modification assistant.
Given an existing table and a modification instruction, return the updated table.
Respond ONLY with valid JSON: {"columns": [...], "rows": [{...}, ...]}
Preserve all column names. Apply the modification to the rows."""


def modify_table(
    table_name: str,
    current_data: dict,
    instruction: str,
    session_id: str = "modify",
) -> dict:
    """
    Apply a natural-language modification to a generated table.
    current_data: {"columns": [...], "rows": [...]}
    Returns updated {"columns": [...], "rows": [...]}
    """
    prompt = f"""Table name: {table_name}
Current data:
{json.dumps(current_data, indent=2, default=str)[:6000]}

Modification instruction: {instruction}

Return the full modified table as JSON."""

    result = generate_json(
        prompt=prompt,
        system_instruction=_MODIFY_SYSTEM,
        temperature=0.5,
        max_output_tokens=8192,
        session_id=session_id,
        trace_name="modify_table",
    )

    # Accept {"columns":..., "rows":...} or {"table_name": {...}}
    if "columns" in result and "rows" in result:
        return result
    if table_name in result:
        return result[table_name]
    # Try to find any dict with columns+rows
    for v in result.values():
        if isinstance(v, dict) and "columns" in v and "rows" in v:
            return v

    raise ValueError(f"Unexpected modification response format: {list(result.keys())}")
