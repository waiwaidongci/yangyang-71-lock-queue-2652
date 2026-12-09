TITLE = "北泓航运·船闸下一班等待量预报"
SUMMARY = "利用交班登记与过闸预约估计下一班等待船数，为值班员准备候闸泊位与人手。"
ALG = "带符号分类哈希与泊松回归"

FIELDS = {
    "shift_start": "text",
    "lock_id": "text",
    "carrier_class": "text",
    "route_band": "text",
    "waiting_now": "count",
    "booked_arrivals": "count",
    "planned_slots": "count",
    "rain_mm": "nonnegative",
    "rain_unit": "text",
    "observed_waiting": "?count",
}
SETTINGS = {
    "hash_width": (64, 16, 256),
    "regularization": (0.07, 0.001, 5.0),
    "standby_count": (5, 1, 100),
    "buffer_count": (10, 2, 150),
}
REQUIRED_GROUPS = ("reference", "candidate")
ACTIONS = ("routine", "standby", "open_buffer", "manual_review")
