"""One AuditRecord per request, as a JSON line on stdout (CloudWatch when deployed). No claim content.

The record is written before any claim data is read. If writing fails, the exception stops the request.
"""
import sys
import uuid
from datetime import datetime, timezone
from typing import Callable, Optional

import _paths  # noqa: F401
from contracts import AuditRecord

Sink = Callable[[str], None]


def stdout_sink(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def write(sink: Sink, *, request_id: str, user_id: str, role: Optional[str], action: str, resource: str,
          reason: Optional[str]) -> None:
    record = AuditRecord(
        event_id=str(uuid.uuid4()), timestamp=datetime.now(timezone.utc), request_id=request_id,
        user_id=user_id, role=role, action=action, resource=resource[:200],
        result="DENIED" if reason else "GRANTED", reason=reason,
    )
    sink(record.model_dump_json())
