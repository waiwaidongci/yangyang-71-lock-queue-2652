from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction import FeatureHasher
from sklearn.preprocessing import StandardScaler

CATEGORICAL_FIELDS = ("lock_id", "carrier_class", "route_band")
NUMERIC_FIELDS = ("waiting_now", "booked_arrivals", "planned_slots", "rain_mm")


class ShiftFeatures:
    def __init__(self, width):
        self.hasher = FeatureHasher(n_features=width, input_type="string", alternate_sign=True)
        self.scaler = StandardScaler()
        self.known_values = {}

    def fit(self, records):
        self.scaler.fit(self._numeric(records))
        self.known_values = {
            field: {row[field] for row in records} for field in CATEGORICAL_FIELDS
        }
        return self

    def transform(self, records):
        categories = (
            [f"{field}={record[field]}" for field in CATEGORICAL_FIELDS]
            for record in records
        )
        hashed = self.hasher.transform(categories)
        scaled = csr_matrix(self.scaler.transform(self._numeric(records)))
        return hstack((scaled, hashed), format="csr")

    def unseen(self, record):
        return [field for field in CATEGORICAL_FIELDS if record[field] not in self.known_values[field]]

    @staticmethod
    def _numeric(records):
        return [[row[field] for field in NUMERIC_FIELDS] for row in records]
