from datetime import datetime, timedelta


def parse_shift_start(value):
    try:
        instant = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("shift_start must be an ISO 8601 timestamp with +08:00") from exc
    if instant.utcoffset() != timedelta(hours=8):
        raise ValueError("shift_start must use the local +08:00 offset")
    if instant.hour not in (0, 8, 16) or instant.minute or instant.second or instant.microsecond:
        raise ValueError("shift_start must begin at 00:00, 08:00, or 16:00")
    return instant


def separate_shifts(rows):
    historical = []
    candidates = []
    occupied = set()
    for row in rows:
        group = row["group"]
        values = row["values"]
        start = parse_shift_start(values["shift_start"])
        station_shift = (values["lock_id"], start)
        if station_shift in occupied:
            raise ValueError(f"{row['key']}: duplicate lock and shift")
        occupied.add(station_shift)
        outcome = values.get("observed_waiting")
        if group == "reference" and outcome is not None:
            historical.append((start, row))
        elif group == "candidate" and outcome is None:
            candidates.append((start, row))
        else:
            raise ValueError(f"{row['key']}: only reference rows may carry observed_waiting")

    if not historical or not candidates:
        raise ValueError("reference and candidate rows are required")
    historical.sort(key=lambda pair: (pair[0], pair[1]["key"]))
    candidates.sort(key=lambda pair: (pair[0], pair[1]["key"]))
    if candidates[0][0] < historical[-1][0] + timedelta(hours=8):
        raise ValueError("candidate shifts must start after the final reference shift ends")
    return historical, candidates
