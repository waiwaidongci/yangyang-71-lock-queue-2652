from datetime import datetime, timedelta

import numpy as np


def demo() -> list[dict]:
    rng = np.random.default_rng(7118)
    start = datetime.fromisoformat("2026-10-10T00:00:00+08:00")
    stations = ("NH-01", "NH-02", "NH-03")
    companies = ("local-bulk", "express-feeder", "regional-convoy", "service-fleet")
    company_effect = (-0.24, 0.06, 0.30, -0.12)
    routes = ("lower-reach", "tributary", "canal-main")
    historical = []
    for index in range(120):
        shift = start + timedelta(hours=index * 8)
        for station_idx, station in enumerate(stations):
            carrier_idx = int(rng.integers(len(companies)))
            route_idx = int(rng.integers(len(routes)))
            waiting = int(rng.integers(1, 23))
            bookings = int(rng.integers(1, 19))
            slots = int(rng.integers(3, 17))
            rain = int(rng.integers(0, 18))
            log_mean = (
                0.62 + 0.080 * waiting + 0.049 * bookings - 0.065 * slots
                + 0.025 * rain + company_effect[carrier_idx] + 0.06 * route_idx
                + 0.05 * station_idx
            )
            values = {
                "shift_start": shift.isoformat(), "lock_id": station,
                "carrier_class": companies[carrier_idx], "route_band": routes[route_idx],
                "waiting_now": waiting, "booked_arrivals": bookings,
                "planned_slots": slots, "rain_mm": rain,
                "rain_unit": "mm",
                "observed_waiting": int(rng.poisson(np.exp(log_mean))),
            }
            historical.append({"key": f"{station}-{index:03}", "group": "reference", "values": values})

    target_shift = (start + timedelta(hours=120 * 8)).isoformat()
    cases = (
        ("NH-01", "local-bulk", "lower-reach", 2, 2, 15, 0),
        ("NH-02", "coastal-transfer", "canal-main", 22, 17, 3, 16),
        ("NH-03", "express-feeder", "tributary", 13, 7, 6, 4),
        ("NH-04", "regional-convoy", "canal-main", 14, 11, 4, 6),
    )
    candidates = []
    for station, carrier, route, waiting, bookings, slots, rain in cases:
        values = {
            "shift_start": target_shift, "lock_id": station,
            "carrier_class": carrier, "route_band": route,
            "waiting_now": waiting, "booked_arrivals": bookings,
            "planned_slots": slots, "rain_mm": rain,
            "rain_unit": "mm",
        }
        candidates.append({"key": f"{station}-NEXT", "group": "candidate", "values": values})
    return historical + candidates
