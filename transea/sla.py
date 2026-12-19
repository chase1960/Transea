"""Working hours and due dates for workflow service-level checks."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

OPEN = time(9)
CLOSE = time(17)
ONE_DAY = timedelta(days=1)


def windows(start, zone_name):
    zone = ZoneInfo(zone_name)
    date = datetime.fromtimestamp(start, zone).date()
    while True:
        if date.weekday() < 5:
            yield (datetime.combine(date, OPEN, zone).timestamp(),
                   datetime.combine(date, CLOSE, zone).timestamp())
        date += ONE_DAY


def seconds(start, finish, clock, zone):
    if finish <= start:
        return 0
    if clock == "elapsed":
        return finish - start
    total = 0
    for opening, closing in windows(start, zone):
        if opening >= finish:
            break
        total += max(0, min(closing, finish) - max(opening, start))
        if closing >= finish:
            break
    return total


def deadline(start, remaining, clock, zone):
    if remaining <= 0 or clock == "elapsed":
        return start + max(0, remaining)
    for opening, closing in windows(start, zone):
        at = max(start, opening)
        available = closing - at
        if available <= 0:
            continue
        if remaining <= available:
            return at + remaining
        remaining -= available
    raise RuntimeError("Work calendar range exhausted")
