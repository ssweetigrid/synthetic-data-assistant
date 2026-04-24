"""
Gemini 2.0 Flash client using Google GenAI SDK with Vertex AI auth.

Supports:
  - Streaming text generation
  - Function / tool calling
  - JSON / structured output (response_schema)
  - Langfuse observability tracing
"""

import json
import os
from typing import Any, Generator, Optional

from google import genai
from google.genai import types

from app.observability import get_langfuse_client, trace_generation

# ─── Config (your `.env`: GCP_PROJECT_ID + GOOGLE_APPLICATION_CREDENTIALS) ───
PROJECT_ID = os.getenv("GCP_PROJECT_ID") or os.getenv("PROJECT_ID") or ""
LOCATION = os.getenv("GCP_LOCATION") or os.getenv("LOCATION") or "us-central1"
MODEL_ID = "gemini-2.0-flash"

# ─── Client (cached) ──────────────────────────────────────────────────────────
_client: Optional[genai.Client] = None


def get_client() -> genai.Client:
    global _client
    if _client is None:
        if not PROJECT_ID.strip():
            raise RuntimeError(
                "Set GCP_PROJECT_ID or PROJECT_ID in `.env` (Vertex AI project id)."
            )
        _client = genai.Client(
            vertexai=True,
            project=PROJECT_ID.strip(),
            location=LOCATION.strip(),
        )
    return _client


# ─── Streaming generation ─────────────────────────────────────────────────────

def stream_text(
    prompt: str,
    system_instruction: str = "",
    temperature: float = 0.7,
    max_output_tokens: int = 8192,
    session_id: str = "default",
    trace_name: str = "stream_text",
) -> Generator[str, None, None]:
    """
    Yield text chunks as they arrive from Gemini (streaming).
    Logs to Langfuse automatically.
    """
    client = get_client()
    lf_trace = trace_generation(session_id, trace_name, prompt)

    config = types.GenerateContentConfig(
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        system_instruction=system_instruction or None,
    )

    full_text = ""
    try:
        for chunk in client.models.generate_content_stream(
            model=MODEL_ID,
            contents=prompt,
            config=config,
        ):
            if chunk.text:
                full_text += chunk.text
                yield chunk.text
    finally:
        if lf_trace:
            lf_trace.end(output=full_text)


# ─── Structured / JSON output ─────────────────────────────────────────────────

def generate_json(
    prompt: str,
    system_instruction: str = "",
    temperature: float = 0.7,
    max_output_tokens: int = 8192,
    session_id: str = "default",
    trace_name: str = "generate_json",
) -> dict:
    """
    Request JSON-only output from Gemini using response_mime_type.
    Returns parsed dict or raises ValueError on parse failure.
    """
    client = get_client()
    lf_trace = trace_generation(session_id, trace_name, prompt)

    config = types.GenerateContentConfig(
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        system_instruction=system_instruction or None,
        response_mime_type="application/json",
    )

    response = client.models.generate_content(
        model=MODEL_ID,
        contents=prompt,
        config=config,
    )

    raw = response.text.strip()
    if lf_trace:
        lf_trace.end(output=raw)

    # Strip markdown fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"Gemini returned invalid JSON: {e}\nRaw output:\n{raw}")


# ─── Function / Tool calling ──────────────────────────────────────────────────

def call_with_tools(
    prompt: str,
    tools: list[types.Tool],
    system_instruction: str = "",
    temperature: float = 0.0,
    max_output_tokens: int = 4096,
    session_id: str = "default",
    trace_name: str = "tool_call",
) -> tuple[str, list[dict]]:
    """
    Run a single Gemini call with tool definitions.
    Returns (final_text, list_of_tool_calls).

    tool_calls: [{"name": ..., "args": {...}}]
    """
    client = get_client()
    lf_trace = trace_generation(session_id, trace_name, prompt)

    config = types.GenerateContentConfig(
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        system_instruction=system_instruction or None,
        tools=tools,
    )

    response = client.models.generate_content(
        model=MODEL_ID,
        contents=prompt,
        config=config,
    )

    text_parts = []
    tool_calls = []

    for candidate in response.candidates:
        for part in candidate.content.parts:
            if part.text:
                text_parts.append(part.text)
            if part.function_call:
                tool_calls.append({
                    "name": part.function_call.name,
                    "args": dict(part.function_call.args),
                })

    final_text = "\n".join(text_parts)
    if lf_trace:
        lf_trace.end(output={"text": final_text, "tool_calls": tool_calls})

    return final_text, tool_calls


# ─── Multi-turn chat (for Talk-to-Your-Data) ─────────────────────────────────

def stream_chat(
    history: list[dict],
    user_message: str,
    system_instruction: str = "",
    temperature: float = 0.3,
    max_output_tokens: int = 4096,
    session_id: str = "chat",
) -> Generator[str, None, None]:
    """
    Continue a multi-turn conversation with streaming.
    history: [{"role": "user"|"model", "parts": [{"text": "..."}]}]
    """
    client = get_client()
    lf_trace = trace_generation(session_id, "stream_chat", user_message)

    # Build contents list
    contents = []
    for msg in history:
        contents.append(
            types.Content(
                role=msg["role"],
                parts=[types.Part(text=p["text"]) for p in msg["parts"]],
            )
        )
    contents.append(
        types.Content(role="user", parts=[types.Part(text=user_message)])
    )

    config = types.GenerateContentConfig(
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        system_instruction=system_instruction or None,
    )

    full_text = ""
    try:
        for chunk in client.models.generate_content_stream(
            model=MODEL_ID,
            contents=contents,
            config=config,
        ):
            if chunk.text:
                full_text += chunk.text
                yield chunk.text
    finally:
        if lf_trace:
            lf_trace.end(output=full_text)
