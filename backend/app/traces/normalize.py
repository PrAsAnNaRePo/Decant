"""Turn provider-specific request/response JSON into one plain message format.

Every message becomes {"role": "system" | "user" | "assistant" | "tool", "content": "<text>"}.
Input is untrusted (whatever clients sent through the gateway), so anything unexpected is
skipped instead of raising. Reasoning/thinking is dropped: we judge what the user saw.
"""

import json
from typing import Any

Message = dict[str, str]

TEXT_PARTS = {"text", "input_text", "output_text"}
DROPPED_PARTS = {"thinking", "redacted_thinking", "reasoning"}
PLACEHOLDERS = {
    "image": "[image]", "image_url": "[image]", "input_image": "[image]",
    "input_audio": "[audio]", "audio": "[audio]",
    "file": "[file]", "input_file": "[file]", "document": "[file]",
}
ROLES = {"system": "system", "developer": "system", "user": "user",
         "assistant": "assistant", "tool": "tool", "function": "tool"}


def _str(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _role(value: Any) -> str:
    return ROLES.get(_str(value) or "", "user")


def _json(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _tool_call(name: Any, arguments: Any) -> str:
    return f"[tool call] {name}({_json(arguments) if arguments is not None else ''})"


def _part_text(part: Any) -> str:
    if isinstance(part, str):
        return part
    if not isinstance(part, dict):
        return ""
    kind = _str(part.get("type"))
    if kind in TEXT_PARTS:
        return part.get("text") or ""
    if kind == "refusal":
        return f"[refusal] {part.get('refusal') or ''}"
    if kind in DROPPED_PARTS:
        return ""
    return PLACEHOLDERS.get(kind, f"[{kind}]" if kind else "")


def _text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, list):
        return "\n".join(t for t in (_part_text(p) for p in content) if t)
    return _part_text(content)


def _message(role: str, content: str) -> list[Message]:
    return [{"role": role, "content": content}] if content else []


# --- OpenAI chat completions -------------------------------------------------

def _chat_message(message: Any) -> list[Message]:
    if not isinstance(message, dict):
        return []
    role = _role(message.get("role"))
    lines = [_text(message.get("content"))]
    if message.get("refusal"):
        lines.append(f"[refusal] {message['refusal']}")
    for call in message.get("tool_calls") or []:
        function = call.get("function") if isinstance(call, dict) else None
        if isinstance(function, dict):
            lines.append(_tool_call(function.get("name"), function.get("arguments")))
    return _message(role, "\n".join(line for line in lines if line))


# --- OpenAI responses --------------------------------------------------------

def _responses_item(item: Any) -> list[Message]:
    if isinstance(item, str):
        return _message("user", item)
    if not isinstance(item, dict):
        return []
    kind = _str(item.get("type"))
    if kind == "function_call":
        return _message("assistant", _tool_call(item.get("name"), item.get("arguments")))
    if kind == "function_call_output":
        return _message("tool", _text(item.get("output")))
    if kind in DROPPED_PARTS:
        return []
    if "role" in item:  # message item, with or without "type": "message"
        return _message(_role(item.get("role")), _text(item.get("content")))
    return _message("assistant", f"[{kind}]") if kind else []


# --- Anthropic messages ------------------------------------------------------

def _anthropic_message(message: Any) -> list[Message]:
    if not isinstance(message, dict):
        return []
    role = _role(message.get("role"))
    content = message.get("content")
    if not isinstance(content, list):
        return _message(role, _text(content))

    out: list[Message] = []
    lines: list[str] = []
    for block in content:
        kind = _str(block.get("type")) if isinstance(block, dict) else None
        if kind == "tool_use":
            lines.append(_tool_call(block.get("name"), block.get("input")))
        elif kind == "tool_result":
            out += _message(role, "\n".join(lines))
            lines = []
            out += _message("tool", _text(block.get("content")))
        else:
            text = _part_text(block)
            if text:
                lines.append(text)
    return out + _message(role, "\n".join(lines))


# --- public API --------------------------------------------------------------

def _system(endpoint: str, config: dict) -> list[Message]:
    if endpoint == "messages":
        return _message("system", _text(config.get("system")))
    if endpoint == "responses":
        return _message("system", _text(config.get("instructions")))
    return []  # chat completions keeps its system prompt inside messages


def normalize_input(endpoint: str, config: Any, messages: list[Any]) -> list[Message]:
    """System prompt (from config where the provider keeps it there) plus the request messages."""
    config = config if isinstance(config, dict) else {}
    convert = {"chat.completions": _chat_message, "responses": _responses_item,
               "messages": _anthropic_message}.get(endpoint, _chat_message)
    out = _system(endpoint, config)
    for message in messages:
        out += convert(message)
    return out


def normalize_response(endpoint: str, response: Any) -> list[Message]:
    """The model's output as assistant (and tool-call) messages."""
    if endpoint == "responses":
        items = response if isinstance(response, list) else [response]
        return [m for item in items for m in _responses_item(item)]
    if endpoint == "messages":
        return _anthropic_message(response)
    return _chat_message(response)
