from datetime import timedelta


def schedule(tasks, product, caps=None):
    """Tasks are in topological order. Cap is the latest finish day from project start."""
    caps = caps or {}
    start = product.planning_date
    earliest, chains = {}, {}
    for t in tasks:
        pred = max(t["depends_on"], key=earliest.get, default=None)
        earliest[t["id"]] = earliest.get(pred, 0) + t["days"]
        chains[t["id"]] = chains.get(pred, []) + [t["id"]]
    latest = {
        t["id"]: min(product.launch_period_days, caps.get(t["id"], product.launch_period_days))
        for t in tasks
    }
    for t in reversed(tasks):
        key = t["id"]
        begin = latest[key] - t["days"]
        t["suggested_start"] = (start + timedelta(days=begin)).isoformat()
        t["suggested_finish"] = (start + timedelta(days=latest[key])).isoformat()
        t["schedule_shortfall_days"] = max(0, earliest[key] - latest[key])
        for pred in t["depends_on"]:
            latest[pred] = min(latest[pred], begin)
    last = max(earliest, key=earliest.get, default=None)
    days = earliest.get(last, 0)
    pending = any(
        t["min_cny"] is None
        or t["max_cny"] is None
        or any(a["extra_cny"] is None for a in t.get("risk_actions", []))
        for t in tasks
    )
    return dict(
        tasks=tasks,
        critical_path=chains.get(last, []),
        duration_days=days,
        launch_shortfall_days=max(0, days - product.launch_period_days),
        first_actions=[
            t["id"] for t in sorted(tasks, key=lambda t: (t["priority"], t["suggested_start"]))[:3]
        ],
        cost=dict(
            currency="CNY",
            one_time=(
                None if pending else [sum(t[k] for t in tasks) for k in ("min_cny", "max_cny")]
            ),
            recurring=None,
            recurring_note="年度回收及申报费用待询价",
            source="AI 估算，待询价核实",
            estimated_on=start.isoformat(),
            scope="任务内列明的一次性整改、检测与注册",
        ),
    )
