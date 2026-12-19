"""One audit record per DeepSeek request, including validation failures."""

import json
from contextlib import contextmanager
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, HTTPException

from .store import db, encode

router = APIRouter(tags=["模型调用记录"])
CHAT = "https://api.deepseek.com/chat/completions"
SEARCH = "https://api.deepseek.com/anthropic/v1/messages"


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def skipped(assessment, purpose, reason):
    with db(write=True) as conn:
        now = timestamp()
        conn.execute(
            """INSERT INTO model_calls(assessment,purpose,started,finished,status,sources,error)
               VALUES(?,?,?,?,'skipped','{}',?)""",
            (assessment, purpose, now, now, reason),
        )


@contextmanager
def model_call(assessment, purpose, sources, key, body, *, endpoint=CHAT, timeout=90):
    # Authorization headers stay in memory. Save the exact prompt before sending.
    headers = (
        {"x-api-key": key, "anthropic-version": "2023-06-01"}
        if endpoint == SEARCH
        else {"Authorization": "Bearer " + key}
    )
    with db(write=True) as conn:
        call_id = conn.execute(
            """INSERT INTO model_calls(assessment,purpose,started,model,endpoint,status,sources,request)
               VALUES(?,?,?,?,?,'running',?,?)""",
            (
                assessment,
                purpose,
                timestamp(),
                body["model"],
                endpoint,
                encode(sources),
                encode(body),
            ),
        ).lastrowid
    status = "failed"
    output = usage = error = http_status = None
    try:
        response = httpx.post(endpoint, headers=headers, json=body, timeout=timeout)
        http_status = response.status_code
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("Invalid provider response")
        usage = encode(data.get("usage"))
        # Store returned content without private reasoning or response headers.
        if endpoint == SEARCH:
            blocks = []
            for block in data["content"]:
                if not isinstance(block, dict):
                    continue
                if block.get("type") in {"web_search_tool_result", "text"}:
                    blocks.append(block)
                elif block.get("type") in {"server_tool_use", "tool_use"} and isinstance(
                    block.get("input"), dict
                ):
                    query = block["input"].get("query")
                    if isinstance(query, str):
                        blocks.append(dict(type="search_query", query=query, id=block.get("id")))
            output = encode(blocks)
        else:
            output = data["choices"][0]["message"]["content"]
            if not isinstance(output, str):
                output = encode(output)
                raise ValueError("Invalid assistant content")
        yield data, call_id
        status = "success"
    except Exception as exc:
        error = type(exc).__name__
        raise
    finally:
        with db(write=True) as conn:
            conn.execute(
                """UPDATE model_calls SET finished=?,status=?,http_status=?,response=?,usage=?,error=?
                   WHERE id=?""",
                (timestamp(), status, http_status, output, usage, error, call_id),
            )


def unpack(row):
    item = dict(row)
    for key in ("sources", "usage", "request"):
        if item.get(key):
            item[key] = json.loads(item[key])
    return item


@router.get("/assessments/{assessment_id}/model-calls")
def history(assessment_id: str):
    with db() as conn:
        if not conn.execute("SELECT 1 FROM assessments WHERE id=?", (assessment_id,)).fetchone():
            raise HTTPException(404, "项目不存在")
        rows = conn.execute(
            """SELECT id,assessment,purpose,started,finished,model,endpoint,status,http_status,
               sources,usage,error FROM model_calls WHERE assessment=? ORDER BY id DESC""",
            (assessment_id,),
        )
        items = [unpack(row) for row in rows]
    return dict(
        attempted=sum(i["status"] != "skipped" for i in items),
        succeeded=sum(i["status"] == "success" for i in items),
        items=items,
    )


@router.get("/assessments/{assessment_id}/model-calls/{call_id}")
def detail(assessment_id: str, call_id: int):
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM model_calls WHERE assessment=? AND id=?", (assessment_id, call_id)
        ).fetchone()
        if not row:
            raise HTTPException(404, "未找到记录")
        return unpack(row)
