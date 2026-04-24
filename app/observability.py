"""
Langfuse observability integration.

Set these env vars to enable tracing:
  LANGFUSE_PUBLIC_KEY
  LANGFUSE_SECRET_KEY
  LANGFUSE_HOST  (optional, defaults to cloud)

If keys are absent the module silently no-ops so the app still runs.
"""

import os
from typing import Optional

_langfuse = None
_enabled = False


def get_langfuse_client():
    global _langfuse, _enabled
    if _langfuse is not None:
        return _langfuse if _enabled else None

    public_key = os.getenv("LANGFUSE_PUBLIC_KEY", "")
    secret_key = os.getenv("LANGFUSE_SECRET_KEY", "")
    host = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

    if not public_key or not secret_key:
        _enabled = False
        return None

    try:
        from langfuse import Langfuse
        _langfuse = Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            host=host,
        )
        _enabled = True
        return _langfuse
    except ImportError:
        _enabled = False
        return None
    except Exception as e:
        print(f"[Langfuse] init error: {e}")
        _enabled = False
        return None


class _NoOpTrace:
    """Returned when Langfuse is disabled — all methods are no-ops."""
    def end(self, **kwargs): pass
    def update(self, **kwargs): pass


def trace_generation(session_id: str, name: str, input_text: str):
    """
    Create a Langfuse Generation span.
    Returns a trace object with .end(output=...) method,
    or a no-op object if Langfuse is not configured.
    """
    lf = get_langfuse_client()
    if lf is None:
        return _NoOpTrace()

    try:
        trace = lf.trace(
            name=name,
            session_id=session_id,
            input=input_text,
        )
        generation = trace.generation(
            name=name,
            model="gemini-2.0-flash",
            input=input_text,
        )
        return generation
    except Exception as e:
        print(f"[Langfuse] trace error: {e}")
        return _NoOpTrace()


def flush():
    """Flush pending Langfuse events (call on app shutdown)."""
    lf = get_langfuse_client()
    if lf:
        try:
            lf.flush()
        except Exception:
            pass
