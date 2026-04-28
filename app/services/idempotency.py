"""Idempotency support.

Pattern: client sends `Idempotency-Key` header on mutating endpoints. We hash
the request body and store the first response under that key. Replays return
the cached response. Same key with a *different* payload is a client error.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IdempotencyKey


def hash_payload(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


@dataclass
class CachedResponse:
    status_code: int
    body: dict


class IdempotencyConflict(Exception):
    pass


def get_cached(
    session: Session, *, key: str, endpoint: str, payload: Any
) -> CachedResponse | None:
    row = session.execute(
        select(IdempotencyKey).where(IdempotencyKey.key == key)
    ).scalar_one_or_none()
    if row is None:
        return None
    if row.endpoint != endpoint:
        raise IdempotencyConflict(
            f"idempotency key '{key}' fue usada antes en endpoint '{row.endpoint}'"
        )
    if row.request_hash != hash_payload(payload):
        raise IdempotencyConflict(
            f"idempotency key '{key}' fue usada antes con un payload distinto"
        )
    return CachedResponse(status_code=row.status_code, body=json.loads(row.response_json))


def store(
    session: Session,
    *,
    key: str,
    endpoint: str,
    payload: Any,
    status_code: int,
    body: dict,
) -> None:
    row = IdempotencyKey(
        key=key,
        endpoint=endpoint,
        request_hash=hash_payload(payload),
        response_json=json.dumps(body, default=str),
        status_code=status_code,
    )
    session.add(row)
    session.flush()
