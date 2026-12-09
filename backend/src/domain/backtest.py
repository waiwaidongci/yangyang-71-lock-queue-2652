import numpy as np
from sklearn.metrics import mean_absolute_error, mean_poisson_deviance

from .forecast import WaitingForecast


def assess(historical, width, regularization):
    shift_times = sorted({start for start, _ in historical})
    if len(shift_times) < 15:
        raise ValueError("at least 15 completed shifts are required for chronological evaluation")
    test_start = shift_times[len(shift_times) * 4 // 5]
    train_rows = [row for start, row in historical if start < test_start]
    test_rows = [row for start, row in historical if start >= test_start]
    forecast = WaitingForecast(width, regularization).fit(train_rows)
    expected = forecast.predict(test_rows)
    observed = [row["values"]["observed_waiting"] for row in test_rows]
    training_mean = np.mean([row["values"]["observed_waiting"] for row in train_rows])
    baseline = np.full(len(test_rows), training_mean)
    return {
        "training_rows": len(train_rows),
        "holdout_rows": len(test_rows),
        "holdout_begins": test_start.isoformat(),
        "poisson_deviance": round(float(mean_poisson_deviance(observed, expected)), 4),
        "baseline_poisson_deviance": round(float(mean_poisson_deviance(observed, baseline)), 4),
        "mean_absolute_error": round(float(mean_absolute_error(observed, expected)), 4),
    }
