"""Policy for monetary ranges returned by the model, in whole CNY."""

MAX_SPREAD_PERCENT = 10
RANGE_INSTRUCTION = (
    "每个费用区间均以人民币整数元表示，0 ≤ 下限 ≤ 上限，"
    f"上限与下限的差值不得超过下限的 {MAX_SPREAD_PERCENT}%，不足一元向下取整。"
    "例如下限 10000 元时上限最多 11000 元。下限为 0 时上限必须为 0，"
    "仅在确实无费用时填两个 0。逐项检查，不能通过抬高下限或压低上限掩盖不确定性。"
)


def within_spread(low: int, high: int) -> bool:
    return 0 <= low <= high and (high - low) * 100 <= low * MAX_SPREAD_PERCENT
