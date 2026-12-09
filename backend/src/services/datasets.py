from collections import Counter

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.domain.rain import canonicalize_rows
from src.models.datasets import Dataset
from src.services.audit import record
from src.services.errors import BusinessError
from src.services.validation import checked_rows
from src.utils.content import digest


def save(db, body, actor):
    rows = checked_rows(body.rows)
    # 版本身份按物理口径（统一毫米）的规范内容计算：同一场雨以 mm 或 cm
    # 两种口径登记会得到同一指纹，从而复用同一数据版本，复核席不再看到
    # 两份相同版本。保存的 rows 仍为提交时的原始读数快照，可追溯。
    fingerprint = digest(canonicalize_rows(rows))
    lookup = select(Dataset).where(Dataset.digest == fingerprint)
    existing = db.scalar(lookup)
    if existing:
        return existing, False
    try:
        with db.begin_nested():
            entry = Dataset(name=body.name, digest=fingerprint, rows=rows)
            db.add(entry)
            db.flush()
    except IntegrityError:
        existing = db.scalar(lookup.with_for_update())
        if existing is None:
            raise
        return existing, False
    record(db, actor, 'dataset.created', entry.id)
    return entry, True


def get(db, dataset_id):
    item = db.get(Dataset, dataset_id)
    if item is None:
        raise BusinessError('数据版本不存在', 404)
    return item


def list_recent(db):
    return db.scalars(select(Dataset).order_by(Dataset.id.desc()).limit(100))


def describe(item, omit_rows=True):
    groups = Counter(row['group'] for row in item.rows)
    result = {'id': item.id, 'name': item.name, 'sha256': item.digest, 'row_count': len(item.rows), 'groups': dict(groups)}
    if not omit_rows:
        result['rows'] = item.rows
    return result
