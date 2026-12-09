import warnings

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import PoissonRegressor

from .encoding import ShiftFeatures


class WaitingForecast:
    def __init__(self, width, regularization):
        self.features = ShiftFeatures(width)
        self.model = PoissonRegressor(alpha=regularization, max_iter=400, tol=1e-7)

    def fit(self, rows):
        records = [row["values"] for row in rows]
        wait_counts = np.asarray([record["observed_waiting"] for record in records], dtype=float)
        if np.unique(wait_counts).size < 2:
            raise ValueError("reference training rows need at least two distinct wait counts")
        matrix = self.features.fit(records).transform(records)
        with warnings.catch_warnings():
            warnings.simplefilter("error", ConvergenceWarning)
            try:
                self.model.fit(matrix, wait_counts)
            except ConvergenceWarning as exc:
                raise ValueError("Poisson model did not converge with these observations") from exc
        return self

    def predict(self, rows):
        records = [row["values"] for row in rows]
        expected = self.model.predict(self.features.transform(records))
        if not np.all(np.isfinite(expected)) or np.any(expected <= 0):
            raise ValueError("selected observations caused an invalid expected wait count")
        return expected
