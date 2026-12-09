"""班前雨量口径归一（毫米 / 厘米）。

部分船闸的班前简报改用厘米（``cm``）登记，其余仍用毫米（``mm``）。
同一物理雨量若按两种口径直接进入特征，标准化后的雨量尺度会相差十倍，
候闸等待量与备岗动作随之改变；按两种口径各导入一次还会产生两份内容
重复的数据版本。

本模块把所有读数换算到统一的物理毫米口径：

* 模型特征、回测与候选预测只使用换算后的 ``rain_mm``；
* 数据版本指纹基于换算后的规范行，同一物理批次无论按哪种口径登记都
  复用同一个版本；
* 导入快照保留提交时的原始读数与原口径，结果条目同时带回
  ``rain_mm``（统一口径）、``rain_raw``（简报原值）与 ``rain_unit``
  （原口径），原始简报读数始终可追溯。

换算使用 :class:`decimal.Decimal`，避免二进制浮点乘法在两种登记口径之间
留下末位差异（例如 ``1.6 cm`` 与 ``16 mm`` 必须得到完全相同的特征值）。
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import math

RAIN_UNIT_MM = 'mm'
RAIN_UNIT_CM = 'cm'

#: 各口径到毫米的精确换算因子
MM_FACTORS = {
    RAIN_UNIT_MM: Decimal('1'),
    RAIN_UNIT_CM: Decimal('10'),
}

#: 现场可能出现的写法别名（去除空白并小写后匹配）
UNIT_ALIASES = {
    'mm': RAIN_UNIT_MM,
    '毫米': RAIN_UNIT_MM,
    'millimeter': RAIN_UNIT_MM,
    'millimeters': RAIN_UNIT_MM,
    'millimetre': RAIN_UNIT_MM,
    'millimetres': RAIN_UNIT_MM,
    'cm': RAIN_UNIT_CM,
    '厘米': RAIN_UNIT_CM,
    'centimeter': RAIN_UNIT_CM,
    'centimeters': RAIN_UNIT_CM,
    'centimetre': RAIN_UNIT_CM,
    'centimetres': RAIN_UNIT_CM,
}

#: 换算后累计雨量的合理上限（毫米），用于拦截异常口径或脏数据
MAX_RAIN_MM = 1_000_000.0


class RainCalibrationError(ValueError):
    """雨量口径无法识别或换算失败。

    口径切换失败时新批次不得写入版本，也不得用未换算的原始值顶替；
    此前已保存的旧版本读数与基于旧版本产出的计算结果继续可用。
    """


def normalize_unit(unit):
    """把任意受支持的口径写法归一为 ``mm`` / ``cm`` 代码。"""
    if not isinstance(unit, str) or not unit.strip():
        raise RainCalibrationError('rain_unit 必须是文本口径代码（mm 或 cm）')
    canonical = UNIT_ALIASES.get(unit.strip().lower())
    if canonical is None:
        raise RainCalibrationError(f'不支持的雨量口径 {unit!r}，仅支持 mm（毫米）或 cm（厘米）')
    return canonical


def convert_rain_to_mm(value, unit):
    """把按 ``unit`` 口径登记的简报读数换算为毫米浮点值。"""
    caliber = normalize_unit(unit)
    if isinstance(value, bool) or type(value) not in (int, float) or not math.isfinite(value):
        raise RainCalibrationError('rain_mm 必须是有限数值')
    try:
        converted = Decimal(str(value)) * MM_FACTORS[caliber]
    except (InvalidOperation, ValueError) as exc:
        raise RainCalibrationError(f'雨量读数 {value!r} 按 {caliber} 口径换算失败') from exc
    result = float(converted)
    if not math.isfinite(result) or result < 0 or result > MAX_RAIN_MM:
        raise RainCalibrationError(f'雨量换算结果 {result} mm 超出合理范围')
    return result


@dataclass(frozen=True)
class RainReading:
    """一条班前雨量的两种形态。"""

    rain_mm: float
    """统一物理口径后的毫米数，供模型与版本指纹使用。"""

    raw_value: float
    """简报登记的原始数值（按原口径），供追溯。"""

    raw_unit: str
    """原始口径的规范代码（``mm`` / ``cm``）。"""


def read_rain(values) -> RainReading:
    """从一行 ``values`` 读取并换算雨量。"""
    raw_unit = normalize_unit(values.get('rain_unit', RAIN_UNIT_MM))
    raw_value = values.get('rain_mm')
    canonical_mm = convert_rain_to_mm(raw_value, raw_unit)
    if isinstance(raw_value, bool) or type(raw_value) not in (int, float):
        raw_number = raw_value
    else:
        raw_number = float(raw_value)
    return RainReading(rain_mm=canonical_mm, raw_value=raw_number, raw_unit=raw_unit)


def canonicalize_row(row):
    """返回该行的物理规范副本：雨量统一为毫米、口径标记为 ``mm``。

    不修改传入的原始行；版本指纹与计算管线共用这一规范形态，使同一物理
    雨量的两种登记收敛为同一规范行。
    """
    reading = read_rain(row['values'])
    values = dict(row['values'])
    values['rain_mm'] = reading.rain_mm
    values['rain_unit'] = RAIN_UNIT_MM
    return {'key': row['key'], 'group': row['group'], 'values': values}


def canonicalize_rows(rows):
    """把整批行归一为物理毫米口径，并按记录键排序（与导入清洗顺序一致）。"""
    normalized = [canonicalize_row(row) for row in rows]
    normalized.sort(key=lambda row: row['key'])
    return normalized


def rain_trace_map(rows):
    """以记录键索引的原始雨量读数，供结果条目保留追溯信息。"""
    return {row['key']: read_rain(row['values']) for row in rows}
