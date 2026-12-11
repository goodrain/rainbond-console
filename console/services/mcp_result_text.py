"""Bounded, shape-aware text copy for MCP tool results.

The MCP JSON-RPC envelope carries the full payload twice: `structuredContent`
(the authoritative data) and `content[0].text` (what the model reads). Large
component summaries can exceed 10–20 KB, and a naive character slice produces
invalid JSON. This helper shrinks the text copy while keeping it valid JSON:
arrays keep their head and tail with drop metadata, long strings are cut inside
the value, and paging/status scalars are preserved verbatim.

`structuredContent` must always be built from the untouched payload.
"""

from __future__ import annotations

import json
from typing import Any, List, Tuple

PROTECTED_STRING_KEYS = {
    "continue",
    "continue_token",
    "next",
    "next_token",
    "page",
    "page_size",
    "total",
    "returned",
    "has_next",
    "status",
    "error",
    "error_code",
    "is_error",
    "exit_code",
    "kind",
    "name",
    "namespace",
    "context_id",
    "truncated",
}

ARRAY_HEAD = 5
ARRAY_TAIL = 10
MIN_STRING_KEEP = 240
MARKER_RESERVE = 320
DEFAULT_MAX_CHARS = 16_000
COMPACT_MAX_CHARS = 4_000
COMPACT_STRIP_KEYS = frozenset({
    "create_time",
    "update_time",
    "tenant_id",
    "service_region",
    "order_index",
    "logo",
    "note",
})


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _collect(
    node: Any,
    parent: Any,
    key: Any,
    arrays: List[Tuple[Any, Any, list]],
    strings: List[Tuple[Any, Any, str]],
) -> None:
    if isinstance(node, list):
        arrays.append((parent, key, node))
        for index, item in enumerate(node):
            _collect(item, node, index, arrays, strings)
    elif isinstance(node, dict):
        for child_key, child in node.items():
            _collect(child, node, child_key, arrays, strings)
    elif isinstance(node, str) and len(node) > MIN_STRING_KEEP:
        strings.append((parent, key, node))


def _mark(parent: Any, dropped: int, total: int, hint: str) -> None:
    if not isinstance(parent, dict):
        return
    parent["_truncated"] = True
    parent["_dropped_items_count"] = dropped
    parent["_total_unfiltered"] = total
    parent.setdefault("_truncation_hint", hint)


def _trim_array(item: Tuple[Any, Any, list], hint: str) -> bool:
    parent, _key, value = item
    if len(value) <= 1:
        return False
    tail = max(1, min(ARRAY_TAIL, len(value) - 1))
    head = min(ARRAY_HEAD, len(value) - tail)
    kept = value[:head] + value[-tail:]
    dropped = len(value) - len(kept)
    if dropped <= 0:
        return False
    total = len(value)
    value[:] = kept
    _mark(parent, dropped, total, hint)
    return True


def _trim_string(item: Tuple[Any, Any, str], hint: str) -> bool:
    parent, key, value = item
    if isinstance(key, str) and key in PROTECTED_STRING_KEYS:
        return False
    if len(value) <= MIN_STRING_KEEP:
        return False
    head = max(80, min(int(len(value) * 0.4), 240))
    tail = max(40, min(int(len(value) * 0.15), 100))
    if head + tail + 32 >= len(value):
        return False
    dropped = len(value) - head - tail
    parent[key] = f"{value[:head]}\n... [truncated {dropped} chars ...]\n{value[-tail:]}"
    if isinstance(parent, dict):
        parent.setdefault("_truncated", True)
        parent.setdefault("_truncation_hint", hint)
    return True


def _shrink(value: Any, target: int, hint: str) -> Any:
    text = _dump(value)
    rounds = 0
    while len(text) > target and rounds < 64:
        rounds += 1
        arrays: List[Tuple[Any, Any, list]] = []
        strings: List[Tuple[Any, Any, str]] = []
        _collect(value, {}, "", arrays, strings)

        arrays.sort(key=lambda item: len(_dump(item[2])), reverse=True)
        trimmed = False
        for item in arrays:
            if _trim_array(item, hint):
                trimmed = True
                break
        if trimmed:
            text = _dump(value)
            continue

        strings.sort(key=lambda item: len(item[2]), reverse=True)
        for string_item in strings:
            if _trim_string(string_item, hint):
                trimmed = True
                break
        if trimmed:
            text = _dump(value)
            continue

        # Last resort: halve the largest remaining array.
        remaining = [item for item in arrays if len(item[2]) > 1]
        if not remaining:
            break
        parent, _key, array = remaining[0]
        keep = max(1, len(array) // 2)
        total = len(array)
        array[:] = array[-keep:]
        _mark(parent, total - keep, total, hint)
        text = _dump(value)

    return value


def _compact_node(node: Any) -> Any:
    if isinstance(node, list):
        return [_compact_node(item) for item in node]
    if isinstance(node, dict):
        return {k: _compact_node(v) for k, v in node.items() if k not in COMPACT_STRIP_KEYS}
    return node


def render_result_text(
    data: Any,
    max_chars: int = DEFAULT_MAX_CHARS,
    hint: str | None = None,
    detail_level: str = "full",
) -> str:
    """Return a valid-JSON text copy of ``data`` bounded to ``max_chars``.

    When ``detail_level == "compact"``, low-signal metadata fields are stripped
    from the text copy and the budget tightens to ``COMPACT_MAX_CHARS`` unless
    a smaller ``max_chars`` is supplied. ``structuredContent`` stays untouched.
    """
    effective_data = data
    effective_max = max_chars
    if str(detail_level or "").strip().lower() == "compact":
        effective_data = _compact_node(json.loads(_dump(data)))
        effective_max = min(max_chars, COMPACT_MAX_CHARS)

    text = _dump(effective_data)
    if len(text) <= effective_max:
        return text

    normalized = json.loads(_dump(effective_data))
    hint = hint or ("Narrow the arguments (name/namespace/selector/page_size/limit) and "
                    "retry; the result was truncated.")
    shrunk = _shrink(normalized, max(1_000, effective_max - MARKER_RESERVE), hint)
    return _dump(shrunk)
