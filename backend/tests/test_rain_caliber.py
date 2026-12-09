"""雨量口径归一的回归验收测试。

这些用例只依赖领域层与导入校验，不需要数据库、Redis 或网络，覆盖任务
要求的核心性质：

* mm/cm 两种登记的同一物理雨量得到相同等待量与动作；
* 物理规范内容指纹一致，跨口径批次复用同一版本身份；
* 原始简报读数与原口径保留在清洗行和结果条目中；
* 口径切换失败在写入前被拒绝，旧批次仍可计算；
* 5000 行批次在 90 秒内完成、进程峰值内存低于 512 MB，且重算确定。
"""

import copy
import os
import random
import resource
import sys
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from src.domain.analysis import compute  # noqa: E402
from src.domain.rain import (  # noqa: E402
    RainCalibrationError,
    canonicalize_rows,
    convert_rain_to_mm,
)
from src.domain.seed import demo  # noqa: E402
from src.services.errors import BusinessError  # noqa: E402
from src.services.validation import checked_rows  # noqa: E402
from src.utils.content import digest  # noqa: E402


def _models(rows):
    return [SimpleNamespace(key=r['key'], group=r['group'], values=r['values']) for r in rows]


def test_cm_conversion_is_exact_and_aliases_supported():
    assert convert_rain_to_mm(1.6, 'cm') == 16.0
    assert convert_rain_to_mm(0.5, 'cm') == 5.0
    assert convert_rain_to_mm(12, 'cm') == 120.0
    assert convert_rain_to_mm(16, 'mm') == 16.0
    assert convert_rain_to_mm(1.6, '厘米') == 16.0
    assert convert_rain_to_mm(1.6, 'CM') == 16.0  # 大小写不敏感


@pytest.mark.parametrize('unit', ['in', 'furlong', '', None])
def test_unknown_caliber_rejected(unit):
    with pytest.raises(RainCalibrationError):
        convert_rain_to_mm(1.0, unit)


def test_non_finite_rain_rejected():
    with pytest.raises(RainCalibrationError):
        convert_rain_to_mm(float('nan'), 'mm')
    with pytest.raises(RainCalibrationError):
        convert_rain_to_mm(float('inf'), 'cm')


def test_demo_cm_registration_yields_same_forecast_and_action():
    mm_rows = demo()
    cm_rows = copy.deepcopy(mm_rows)
    for row in cm_rows:
        if row['key'] == 'NH-02-NEXT':
            row['values']['rain_mm'] = 1.6  # 1.6 cm == 16 mm
            row['values']['rain_unit'] = 'cm'

    base = {item['key']: item for item in compute(mm_rows, {})['items']}
    switched = {item['key']: item for item in compute(cm_rows, {})['items']}

    assert set(base) == set(switched)
    for key in base:
        assert switched[key]['action'] == base[key]['action']
        assert switched[key]['expected_waiting'] == base[key]['expected_waiting']

    assert base['NH-01-NEXT']['action'] == 'routine'
    assert base['NH-02-NEXT']['action'] == 'open_buffer'
    assert base['NH-02-NEXT']['expected_waiting'] == 30.151
    assert base['NH-03-NEXT']['action'] == 'standby'
    assert base['NH-04-NEXT']['action'] == 'manual_review'


def test_result_items_carry_raw_and_canonical_rain_trace():
    cm_rows = copy.deepcopy(demo())
    for row in cm_rows:
        if row['key'] == 'NH-02-NEXT':
            row['values']['rain_mm'] = 1.6
            row['values']['rain_unit'] = 'cm'
    item = next(i for i in compute(cm_rows, {})['items'] if i['key'] == 'NH-02-NEXT')
    assert item['rain_mm'] == 16.0
    assert item['rain_raw'] == 1.6
    assert item['rain_unit'] == 'cm'

    mm_item = next(i for i in compute(demo(), {})['items'] if i['key'] == 'NH-02-NEXT')
    assert (mm_item['rain_mm'], mm_item['rain_raw'], mm_item['rain_unit']) == (16.0, 16.0, 'mm')


def test_cross_caliber_batches_share_canonical_digest():
    mm_rows = demo()
    cm_twin = []
    for row in mm_rows:
        values = dict(row['values'])
        values['rain_mm'] = values['rain_mm'] / 10.0
        values['rain_unit'] = 'cm'
        cm_twin.append({'key': row['key'], 'group': row['group'], 'values': values})

    fp_mm = digest(canonicalize_rows(checked_rows(_models(mm_rows))))
    fp_cm = digest(canonicalize_rows(checked_rows(_models(cm_twin))))
    assert fp_mm == fp_cm


def test_checked_rows_rejects_bad_caliber_before_persist_and_keeps_raw():
    bad = copy.deepcopy(demo())
    bad[10]['values']['rain_unit'] = 'parsec'
    with pytest.raises(BusinessError) as excinfo:
        checked_rows(_models(bad))
    assert '口径切换失败' in str(excinfo.value)

    cm_batch = copy.deepcopy(demo())
    for row in cm_batch:
        if row['key'] == 'NH-02-NEXT':
            row['values']['rain_mm'] = 1.6
            row['values']['rain_unit'] = 'cm'
    cleaned = checked_rows(_models(cm_batch))
    nh02 = next(row for row in cleaned if row['key'] == 'NH-02-NEXT')
    # 导入快照保留原始简报读数，不被换算改写
    assert nh02['values']['rain_mm'] == 1.6
    assert nh02['values']['rain_unit'] == 'cm'


def _build_five_thousand(mixed_units):
    rng = random.Random(20261209)
    start = datetime.fromisoformat('2026-01-05T00:00:00+08:00')
    locks = [f'LK-{i:02d}' for i in range(20)]
    companies = ('local-bulk', 'express-feeder', 'regional-convoy', 'service-fleet', 'coastal-transfer')
    routes = ('lower-reach', 'tributary', 'canal-main')
    rows = []
    idx = 0
    for shift_i in range(249):
        shift = start + timedelta(hours=shift_i * 8)
        for li, lock in enumerate(locks):
            waiting = rng.randint(1, 22)
            bookings = rng.randint(1, 18)
            slots = rng.randint(3, 16)
            rain = rng.randint(0, 40)
            carrier = rng.choice(companies)
            route = rng.choice(routes)
            observed = rng.randint(1, 24)
            is_cm = mixed_units and li % 5 == 0
            rows.append({'key': f'B{idx:05d}', 'group': 'reference', 'values': {
                'shift_start': shift.isoformat(), 'lock_id': lock,
                'carrier_class': carrier, 'route_band': route,
                'waiting_now': waiting, 'booked_arrivals': bookings,
                'planned_slots': slots,
                'rain_mm': rain / 10.0 if is_cm else rain,
                'rain_unit': 'cm' if is_cm else 'mm',
                'observed_waiting': observed}})
            idx += 1
    target = start + timedelta(hours=249 * 8)
    for li, lock in enumerate(locks):
        waiting = rng.randint(1, 22)
        bookings = rng.randint(1, 18)
        slots = rng.randint(3, 16)
        rain = rng.randint(0, 40)
        carrier = rng.choice(companies)
        route = rng.choice(routes)
        is_cm = mixed_units and li % 5 == 0
        rows.append({'key': f'{lock}-NEXT', 'group': 'candidate', 'values': {
            'shift_start': target.isoformat(), 'lock_id': lock,
            'carrier_class': carrier, 'route_band': route,
            'waiting_now': waiting, 'booked_arrivals': bookings,
            'planned_slots': slots,
            'rain_mm': rain / 10.0 if is_cm else rain,
            'rain_unit': 'cm' if is_cm else 'mm'}})
    return rows


def test_five_thousand_rows_equivalent_fast_and_within_memory():
    mm_twin = _build_five_thousand(False)
    mixed = _build_five_thousand(True)
    assert len(mm_twin) == len(mixed) == 5000

    assert digest(canonicalize_rows(checked_rows(_models(mm_twin)))) == \
        digest(canonicalize_rows(checked_rows(_models(mixed))))

    started = time.perf_counter()
    result_mm = compute(mm_twin, {})
    result_mix = compute(mixed, {})
    elapsed = time.perf_counter() - started
    assert elapsed < 90, f'5000 行两批计算耗时 {elapsed:.1f}s 超过 90s'

    seq_mm = [(i['key'], i['action'], i['expected_waiting']) for i in result_mm['items']]
    seq_mix = [(i['key'], i['action'], i['expected_waiting']) for i in result_mix['items']]
    assert seq_mm == seq_mix
    assert len(seq_mm) == 20

    again = compute(mixed, {})
    assert [(i['key'], i['action'], i['expected_waiting']) for i in again['items']] == seq_mix

    peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    assert peak_mb < 512, f'进程峰值内存 {peak_mb:.0f}MB 超过 512MB'
