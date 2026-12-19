"""Translate the rescue workspace's scenarios to the frePPLe C++ model."""
import json
import sys
from datetime import datetime, timedelta

import frepple


DAY = 86400


def to_date(value):
    return datetime.fromisoformat(value)


def date_string(value):
    return value.strftime("%Y-%m-%d")


def number(value):
    return round(float(value), 8)


def plan(payload):
    frepple.settings.current = to_date(payload["asOf"])
    models = {}

    for scenario in payload["scenarios"]:
        prefix = scenario["id"] + ":"
        location = frepple.location(name=prefix + "FACTORY")
        wood = frepple.item(name=prefix + "WOOD-01")
        frepple.buffer(name=wood.name + " @ " + location.name,
                       item=wood, location=location, onhand=0)
        references = {}
        demands = {}

        for supply in scenario["supplies"]:
            if supply["qty"] <= 0:
                continue
            name = prefix + "SUPPLY:" + supply["id"]
            op = frepple.operation_fixed_time(name=name, duration=0,
                                             priority=0, location=location)
            frepple.flow(operation=op, item=wood, quantity=1, type="flow_end")
            arrival = to_date(supply["date"])
            reference = prefix + supply["id"]
            frepple.operationplan(operation=op, quantity=supply["qty"],
                                  start=arrival, end=arrival,
                                  reference=reference, status="confirmed")
            references[name] = supply

        for rank, order in enumerate(payload["orders"], 1):
            order_prefix = prefix + order["id"] + ":"
            products = {}
            operations = {}
            for definition in payload["operations"]:
                opid = definition["id"]
                products[opid] = frepple.item(name=order_prefix + opid + "-OUTPUT")
                operation = frepple.operation_fixed_time(
                    name=order_prefix + opid, duration=definition["duration"] * DAY,
                    location=location, item=products[opid],
                    size_minimum=order["qty"], size_multiple=order["qty"],
                )
                frepple.flow(operation=operation, item=products[opid],
                             quantity=1, type="flow_end")
                # The demo explicitly reserves the independent leg-processing
                # window from the current day. Keep that commitment in the plan.
                if opid == "OP-02":
                    start = to_date(payload["asOf"])
                    operation.priority = 0
                    frepple.operationplan(operation=operation, quantity=order["qty"],
                                          start=start, end=start + timedelta(days=definition["duration"]),
                                          reference=order_prefix + "LEG-WINDOW", status="confirmed")
                if definition.get("material"):
                    frepple.flow(operation=operation, item=wood,
                                 quantity=-1, type="flow_start")
                for predecessor in definition["deps"]:
                    frepple.flow(operation=operation, item=products[predecessor],
                                 quantity=-1, type="flow_start")
                operations[opid] = operation.name

            demand = frepple.demand(
                name=order_prefix + "DEMAND", item=products["OP-04"],
                location=location, quantity=order["qty"], priority=rank,
                due=to_date(payload["asOf"]), maxlateness=60 * DAY,
                minshipment=order["qty"],
            )
            demands[order["id"]] = (demand, operations)

        models[scenario["id"]] = (demands, references)

    # Native, fully constrained MRP. No procurement beyond supplied confirmed lots.
    frepple.solver_mrp(plantype=1, constraints=15, loglevel=0).solve()

    native_plans = {}
    for opplan in frepple.operationplans():
        native_plans.setdefault(opplan.operation.name, []).append(opplan)

    result = {}
    for scenario_id, (demands, references) in models.items():
        results = []
        for order_id, (demand, operation_names) in demands.items():
            deliveries = list(demand.operationplans)
            delivered = sum(p.quantity for p in deliveries)
            dates = {}
            allocations = []
            for opid, name in operation_names.items():
                plans = native_plans.get(name, [])
                dates[opid] = {
                    "start": date_string(min(p.start for p in plans)) if plans else None,
                    "finish": date_string(max(p.end for p in plans)) if plans else None,
                }
                if opid == "OP-01":
                    for surface in plans:
                        for peg in surface.pegging_upstream_first_level:
                            supply = references.get(peg.operationplan.operation.name)
                            if supply:
                                allocations.append({"id": supply["id"], "qty": number(peg.quantity), "date": supply["date"]})
            delivery = date_string(max(p.end for p in deliveries)) if delivered >= demand.quantity else None
            constraints = [str(problem) for problem in demand.constraints]
            results.append({"id": order_id, "delivery": delivery,
                            "delivered": number(delivered), "operations": dates,
                            "allocations": allocations, "constraints": constraints})
        result[scenario_id] = results

    return {"engine": "frepple-native-cpp", "plans": result}


try:
    result = plan(json.load(sys.stdin))
    print("RESCUE_RESULT=" + json.dumps(result, separators=(",", ":")))
except Exception as error:
    import traceback
    traceback.print_exc()
    print("RESCUE_RESULT=" + json.dumps({"error": str(error)}))
    sys.exit(1)
