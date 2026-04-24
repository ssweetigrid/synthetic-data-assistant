"""
DDL / SQL schema parser.

Extracts table names, columns, data types, primary keys, and foreign keys
from a SQL CREATE TABLE DDL string so the data generator can use them.

Supports both .sql DDL text and a basic JSON schema format:
{
  "tables": {
    "users": {
      "columns": [{"name": "id", "type": "SERIAL", "pk": true}, ...]
    }
  }
}
"""

import json
import re
from dataclasses import dataclass, field


@dataclass
class ColumnDef:
    name: str
    data_type: str
    nullable: bool = True
    primary_key: bool = False
    unique: bool = False
    default: str | None = None
    references: str | None = None   # "other_table(other_col)"


@dataclass
class TableDef:
    name: str
    columns: list[ColumnDef] = field(default_factory=list)
    primary_keys: list[str] = field(default_factory=list)
    foreign_keys: list[dict] = field(default_factory=list)
    # FK: {"column": ..., "ref_table": ..., "ref_column": ...}


# ─── SQL parser ───────────────────────────────────────────────────────────────

_CREATE_TABLE_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`'\"]?(\w+)[`'\"]?\s*\((.*?)\)\s*;",
    re.IGNORECASE | re.DOTALL,
)
_INLINE_PK_RE   = re.compile(r"\bPRIMARY\s+KEY\b", re.IGNORECASE)
_INLINE_NN_RE   = re.compile(r"\bNOT\s+NULL\b",    re.IGNORECASE)
_INLINE_UQ_RE   = re.compile(r"\bUNIQUE\b",        re.IGNORECASE)
_FK_RE          = re.compile(
    r"FOREIGN\s+KEY\s*\(([^)]+)\)\s*REFERENCES\s+[`'\"]?(\w+)[`'\"]?\s*\(([^)]+)\)",
    re.IGNORECASE,
)
_TABLE_PK_RE    = re.compile(r"PRIMARY\s+KEY\s*\(([^)]+)\)", re.IGNORECASE)
_INLINE_REF_RE  = re.compile(
    r"REFERENCES\s+[`'\"]?(\w+)[`'\"]?\s*\(([^)]+)\)", re.IGNORECASE
)


def _strip_comments(ddl: str) -> str:
    ddl = re.sub(r"--[^\n]*", "", ddl)
    ddl = re.sub(r"/\*.*?\*/", "", ddl, flags=re.DOTALL)
    return ddl


def _split_columns(body: str) -> list[str]:
    """Split column definitions, respecting parentheses."""
    parts, depth, current = [], 0, []
    for ch in body:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    if current:
        parts.append("".join(current).strip())
    return [p for p in parts if p]


def parse_sql_ddl(ddl: str) -> list[TableDef]:
    ddl = _strip_comments(ddl)
    tables: list[TableDef] = []

    for m in _CREATE_TABLE_RE.finditer(ddl):
        tname = m.group(1)
        body  = m.group(2)
        table = TableDef(name=tname)

        for part in _split_columns(body):
            part_stripped = part.strip()
            upper = part_stripped.upper()

            # Table-level PRIMARY KEY constraint
            pk_m = _TABLE_PK_RE.search(part_stripped)
            if pk_m:
                for pk_col in pk_m.group(1).split(","):
                    table.primary_keys.append(pk_col.strip().strip('"\'`'))
                continue

            # Table-level FOREIGN KEY constraint
            fk_m = _FK_RE.search(part_stripped)
            if fk_m:
                table.foreign_keys.append({
                    "column":     fk_m.group(1).strip().strip('"\'`'),
                    "ref_table":  fk_m.group(2).strip(),
                    "ref_column": fk_m.group(3).strip().strip('"\'`'),
                })
                continue

            # Skip other table-level constraints
            if re.match(r"^\s*(CONSTRAINT|CHECK|UNIQUE\s*\(|INDEX)", part_stripped, re.IGNORECASE):
                continue

            # Column definition
            tokens = part_stripped.split()
            if not tokens:
                continue

            col_name = tokens[0].strip('"\'`')
            data_type = tokens[1] if len(tokens) > 1 else "TEXT"

            col = ColumnDef(
                name=col_name,
                data_type=data_type,
                nullable=not bool(_INLINE_NN_RE.search(part_stripped)),
                primary_key=bool(_INLINE_PK_RE.search(part_stripped)),
                unique=bool(_INLINE_UQ_RE.search(part_stripped)),
            )

            # Inline REFERENCES
            ref_m = _INLINE_REF_RE.search(part_stripped)
            if ref_m:
                col.references = f"{ref_m.group(1)}({ref_m.group(2).strip()})"
                table.foreign_keys.append({
                    "column":     col_name,
                    "ref_table":  ref_m.group(1),
                    "ref_column": ref_m.group(2).strip(),
                })

            table.columns.append(col)

        # Merge table-level PKs into column flags
        for pk_col in table.primary_keys:
            for c in table.columns:
                if c.name == pk_col:
                    c.primary_key = True

        tables.append(table)

    return tables


# ─── JSON schema format ───────────────────────────────────────────────────────

def parse_json_schema(raw: str) -> list[TableDef]:
    data = json.loads(raw)
    tables = []
    for tname, tdef in data.get("tables", {}).items():
        table = TableDef(name=tname)
        for col in tdef.get("columns", []):
            table.columns.append(ColumnDef(
                name=col["name"],
                data_type=col.get("type", "TEXT"),
                nullable=not col.get("not_null", False),
                primary_key=col.get("pk", False),
            ))
        tables.append(table)
    return tables


# ─── Unified entry point ──────────────────────────────────────────────────────

def parse_schema(content: str) -> list[TableDef]:
    """Auto-detect format (SQL or JSON) and parse."""
    content = content.strip()
    if content.startswith("{"):
        try:
            return parse_json_schema(content)
        except Exception:
            pass
    return parse_sql_ddl(content)


def schema_to_prompt_context(tables: list[TableDef]) -> str:
    """
    Produce a compact text description of the schema
    that can be embedded in an LLM prompt.
    """
    if not tables:
        return "No schema provided."
    lines = []
    for t in tables:
        col_parts = []
        for c in t.columns:
            flags = []
            if c.primary_key: flags.append("PK")
            if not c.nullable: flags.append("NOT NULL")
            if c.references:  flags.append(f"FK→{c.references}")
            flag_str = f" [{', '.join(flags)}]" if flags else ""
            col_parts.append(f"  {c.name} {c.data_type}{flag_str}")
        lines.append(f"Table {t.name}:\n" + "\n".join(col_parts))
    return "\n\n".join(lines)
