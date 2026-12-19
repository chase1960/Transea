"""Local capability and backlog inspection without provider calls."""
from importlib.util import find_spec
import os
from shutil import which
import time

from engineering.credentials import config_path
from .store import db


def snapshot(company):
    now = time.time()
    with db() as conn:
        rows = conn.execute("""
            SELECT kind, SUM(state='queued') AS queued, SUM(state='working') AS working,
                   SUM(CASE WHEN state='working' AND lease_until<=? THEN 1 ELSE 0 END) AS expired,
                   MIN(CASE WHEN state='queued' THEN created END) AS oldest_queued
            FROM jobs WHERE company=? AND state<>'done' GROUP BY kind
        """, (now, company))
        queue = {row["kind"]: {"queued": row["queued"], "working": row["working"], "expired": row["expired"],
                               "oldest_queued_seconds": int(max(0, now-row["oldest_queued"])) if row["oldest_queued"] else None}
                 for row in rows}
    def configured(*keys):
        return any(os.getenv(key) for key in keys)

    has_model = configured("OPENAI_API_KEY", "SILICONFLOW_API_KEY") or (os.name == "nt" and config_path().is_file())
    has_simulation = bool(has_model and find_spec("openai") and find_spec("scipy") and find_spec("llama_index"))
    has_image = find_spec("PIL") is not None
    return {"mode": "configuration_only",
            "worker_mode": "embedded" if os.getenv("TRANSEA_EMBEDDED_WORKERS", "1") == "1" else "external",
            "services": {"simulation": has_simulation,
                         "crm_model": configured("TRANSEA_CRM_API_KEY"),
                         "compliance_model": configured("DEEPSEEK_API_KEY"),
                         "lead_search": configured("TRANSEA_SEARCH_KEY"),
                         "message_gateway": configured("TRANSEA_MESSAGE_WEBHOOK"),
                         "message_lookup": configured("TRANSEA_MESSAGE_STATUS_URL"),
                         "real_supply": configured("TRANSEA_ORDER_SUPPLY_URL"),
                         "image": has_image,
                         "video": bool(has_image and (which("ffmpeg") or find_spec("imageio_ffmpeg")))},
            "queue": queue}
