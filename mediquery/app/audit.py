import json
from typing import Any, Dict, Optional

from .db import query
from .logger import get_logger


logger = get_logger()


def audit_log(
    *,
    user_id: Optional[str] = None,
    action: str,
    resource: Optional[str] = None,
    resource_id: Optional[str] = None,
    details: Dict[str, Any] = None,
    ip_address: Optional[str] = None, 
) -> None:
    """
    Write entry to audit_log table.
    Never raises: audit failures must not break main flow.
    """
    try:
        details = details or {}
        query(
            """
            INSERT INTO audit_log (user_id, action, resource, resource_id, details, ip_address)
            VALUES (%s, %s, %s, %s, %s::jsonb, %s)
            """,
            [user_id, action, resource, resource_id, json.dumps(details), ip_address],
        )
    except Exception as err:
        logger.error("Audit log write failed", extra={"error": str(err), "action": action})

