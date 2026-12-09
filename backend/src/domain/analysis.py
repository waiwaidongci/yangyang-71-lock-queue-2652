from collections import Counter

from .backtest import assess
from .forecast import WaitingForecast
from .planning import assign
from .rain import canonicalize_rows, rain_trace_map
from .spec import SETTINGS
from .timing import separate_shifts


def compute(rows: list[dict], settings: dict) -> dict:
    params = {key: settings.get(key, limits[0]) for key, limits in SETTINGS.items()}
    for key in ("hash_width", "standby_count", "buffer_count"):
        if int(params[key]) != params[key]:
            raise ValueError(f"{key} must be an integer")
    if params["buffer_count"] <= params["standby_count"]:
        raise ValueError("buffer_count must exceed standby_count")
    width = int(params["hash_width"])
    regularization = params["regularization"]
    # 所有雨量先统一到物理毫米口径再分组、评估和拟合，保证同一物理雨量
    # 在 mm/cm 两种登记下得到相同的等待量与动作。
    normalized = canonicalize_rows(rows)
    traces = rain_trace_map(rows)
    historical, next_shifts = separate_shifts(normalized)
    metrics = assess(historical, width, regularization)
    forecast = WaitingForecast(width, regularization).fit([row for _, row in historical])
    candidates = [row for _, row in next_shifts]
    items = [
        assign(row, expected, forecast.features.unseen(row["values"]),
               params["standby_count"], params["buffer_count"], traces.get(row["key"]))
        for row, expected in zip(candidates, forecast.predict(candidates), strict=True)
    ]
    metrics.update(
        hash_width=width,
        reference_rows=len(historical),
        action_counts=dict(Counter(item["action"] for item in items)),
    )
    return {"metrics": metrics, "items": items}
