def assign(row, expected, unseen, standby_count, buffer_count, rain=None):
    if "lock_id" in unseen:
        action = "manual_review"
    elif expected >= buffer_count:
        action = "open_buffer"
    elif expected >= standby_count:
        action = "standby"
    else:
        action = "routine"

    item = {
        "key": row["key"],
        "action": action,
        "lock_id": row["values"]["lock_id"],
        "shift_start": row["values"]["shift_start"],
        "expected_waiting": round(float(expected), 3),
        "unseen_categories": unseen,
        "waiting_at_handover": row["values"]["waiting_now"],
        "planned_slots": row["values"]["planned_slots"],
    }
    if rain is not None:
        # rain_mm 为统一口径后的物理雨量（与模型特征一致）；
        # rain_raw/rain_unit 保留班前简报的原始读数与口径，供复核追溯。
        item["rain_mm"] = rain.rain_mm
        item["rain_raw"] = rain.raw_value
        item["rain_unit"] = rain.raw_unit
    return item
