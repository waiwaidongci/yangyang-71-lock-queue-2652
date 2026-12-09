from collections import Counter

from .backtest import assess
from .forecast import WaitingForecast
from .planning import assign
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
    historical, next_shifts = separate_shifts(rows)
    metrics = assess(historical, width, regularization)
    forecast = WaitingForecast(width, regularization).fit([row for _, row in historical])
    candidates = [row for _, row in next_shifts]
    items = [
        assign(row, expected, forecast.features.unseen(row["values"]),
               params["standby_count"], params["buffer_count"])
        for row, expected in zip(candidates, forecast.predict(candidates), strict=True)
    ]
    metrics.update(
        hash_width=width,
        reference_rows=len(historical),
        action_counts=dict(Counter(item["action"] for item in items)),
    )
    return {"metrics": metrics, "items": items}
