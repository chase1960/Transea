"""Conversation intake and explainable customer follow-up."""
from datetime import datetime, timezone
import re
import time
from uuid import uuid4

from . import idempotency
from .store import db, get, listing, save, update


def extraction(messages):
    """Extract explicitly stated fields from customer turns only."""
    customer = [message.text for message in messages if message.role == "customer"]
    text = "\n".join(customer)
    patterns = {
        "quantity": r"(?:数量|quantity|qty)\s*[:：=]?\s*(\d+)|\b(\d+)\s*(?:units|pieces|pcs|台|件)",
        "budget": r"(?:预算|budget)\s*[:：=]?\s*((?:USD|EUR|GBP|\$|€|£)?\s*[\d,.]+(?:\s*(?:USD|EUR|GBP|元))?)",
        "deadline": r"(?:交付|交期|deadline|delivery)\s*[:：=]?\s*(?:by\s*)?(\d{4}-\d{2}-\d{2})",
        "destination": r"(?:目的地|destination|ship to)\s*[:：=]?\s*([^\n。,.，;；]{2,60})",
    }
    fields = {}
    for name, pattern in patterns.items():
        matches = list(re.finditer(pattern, text, re.IGNORECASE))
        if matches:
            match = matches[-1]
            value = next(group.strip() for group in match.groups() if group)
            fields[name] = {"value": value, "quote": match.group(0)}
    yes = re.compile(r"\b(?:want to buy|ready to order|like to place an order|please send (?:a|the) invoice)\b|确认下单|我要购买|请发(?:合同|发票)", re.I)
    no = re.compile(r"\b(?:not ready|not interested|do not want|don't want|cancel|no longer interested)\b|不考虑|暂不购买|取消订单|不想购买", re.I)
    evidence = next((turn for turn in reversed(customer) if yes.search(turn) or no.search(turn)), None)
    return {"fields": fields, "intent": "high" if evidence and yes.search(evidence) and not no.search(evidence)
            else "interest", "evidence": evidence, "method": "customer_turn_rules"}


def save_contact(company, contact, contact_id=None, request_key=None):
    key = contact_id or uuid4().hex
    with db(write=True) as conn:
        if contact_id is None:
            previous = idempotency.replay(conn, company, "contact", request_key, contact)
            if previous is not None:
                return previous
        existing = get(conn, key, company, "contact")
        if contact_id and not existing:
            return None
        data = contact.model_dump(mode="json")
        if data["lead_id"] and not get(conn, data["lead_id"], company, "lead"):
            return None
        values = {"id": key, **data, "requirements": extraction(contact.messages), "updated": time.time()}
        if existing:
            update(conn, key, values)
        else:
            save(conn, key, company, "contact", values, values["updated"])
            idempotency.remember(conn, company, "contact", request_key, contact, key)
    return values


def contacts(company, now=None):
    now = time.time() if now is None else now
    with db() as conn:
        rows = listing(conn, company, "contact")
    for row in rows:
        days = (datetime.fromtimestamp(now, timezone.utc) -
                datetime.fromisoformat(row["last_contact"])).total_seconds() / 86400
        high = row["requirements"]["intent"] == "high"
        row["segment"] = "high" if high else "heavy" if days >= 30 else "light" if days >= 7 else "recent"
        row["handoff"] = row["sales_owner"] if high else None
        row["touch_interval_days"] = {"high": None, "heavy": 30, "light": 7, "recent": 7}[row["segment"]]
    rank = {"high": 0, "heavy": 1, "light": 2, "recent": 3}
    return sorted(rows, key=lambda row: (rank[row["segment"]], -row["updated"]))
