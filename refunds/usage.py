"""Opt-in request-local accounting. Never retain prompts, responses or keys."""

from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter

_collector = ContextVar("usage", default=None)


@contextmanager
def collect():
    calls = []
    token = _collector.set(calls)
    try:
        yield calls
    finally:
        _collector.reset(token)


def record(start, field, payload):
    calls = _collector.get()
    if calls is None:
        return
    payload = payload if isinstance(payload, dict) else {}
    usage = payload.get("usage") or payload.get("usageMetadata") or {}
    usage = usage if isinstance(usage, dict) else {}

    def count(value):
        return value if type(value) is int and value >= 0 else None

    inputs = count(usage.get("prompt_tokens", usage.get("promptTokenCount")))
    outputs = count(usage.get("completion_tokens", usage.get("candidatesTokenCount")))
    total = count(usage.get("totalTokenCount"))
    if total is not None and inputs is not None:
        outputs = count(total - inputs)
    calls.append(
        {
            "kind": field,
            "ms": round((perf_counter() - start) * 1000, 2),
            "input_tokens": inputs,
            "output_tokens": outputs,
        }
    )
