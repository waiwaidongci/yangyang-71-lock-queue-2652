def assign(row, expected, unseen, standby_count, buffer_count):
    if "lock_id" in unseen:
        action = "manual_review"
    elif expected >= buffer_count:
        action = "open_buffer"
    elif expected >= standby_count:
        action = "standby"
    else:
        action = "routine"

    return {
        "key": row["key"],
        "action": action,
        "lock_id": row["values"]["lock_id"],
        "shift_start": row["values"]["shift_start"],
        "expected_waiting": round(float(expected), 3),
        "unseen_categories": unseen,
        "waiting_at_handover": row["values"]["waiting_now"],
        "planned_slots": row["values"]["planned_slots"],
    }
