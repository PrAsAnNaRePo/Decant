import base64
import binascii
import json
import re
from datetime import datetime, timezone

TRACE_ID_RE = re.compile(r"^[0-9a-f]{32}$")


class CursorError(ValueError):
    pass


def encode_cursor(created_at: datetime, trace_id: str) -> str:
    payload = {
        "created_at": created_at.astimezone(timezone.utc).isoformat(),
        "id": trace_id,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(value: str) -> tuple[datetime, str]:
    if not value:
        raise CursorError("invalid cursor")

    try:
        padding = "=" * (-len(value) % 4)
        raw = base64.urlsafe_b64decode((value + padding).encode())
        payload = json.loads(raw)
        created_at = datetime.fromisoformat(payload["created_at"])
        trace_id = payload["id"]
    except (binascii.Error, KeyError, TypeError, ValueError) as exc:
        raise CursorError("invalid cursor") from exc

    if not isinstance(trace_id, str) or not TRACE_ID_RE.fullmatch(trace_id):
        raise CursorError("invalid cursor")
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return created_at, trace_id
