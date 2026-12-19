"""Scope user operation keys to a company and a canonical request payload."""
from hashlib import sha256
import json
from typing import Annotated

from fastapi import Header, HTTPException

from .store import get

RequestKey = Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=128)]


def fingerprint(spec):
    serial = json.dumps(spec.model_dump(mode="json"), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(serial.encode("utf-8")).hexdigest()


def replay(conn, company, scope, request_key, spec):
    if request_key is None:
        return None
    row = conn.execute("SELECT fingerprint, resource FROM request_keys WHERE company=? AND scope=? AND request_key=?",
                       (company, scope, request_key)).fetchone()
    if row is None:
        return None
    if row["fingerprint"] != fingerprint(spec):
        raise HTTPException(409, "同一操作编号不能用于不同内容")
    record = get(conn, row["resource"], company, scope)
    if record is None:
        raise HTTPException(409, "原操作记录不可用，请核对后再试")
    return record


def remember(conn, company, scope, request_key, spec, resource):
    if request_key is not None:
        conn.execute("INSERT INTO request_keys VALUES (?, ?, ?, ?, ?)",
                     (company, scope, request_key, fingerprint(spec), resource))
