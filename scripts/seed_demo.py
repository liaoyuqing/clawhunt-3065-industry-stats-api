"""造一套虚构演示数据：13 个月快照、一个同月更早的快照、一个更新的未发布快照。

先执行 alembic upgrade head，再写入；重复执行默认不重复灌数据（--force 可强制追加）。
"""

from __future__ import annotations

import argparse
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

from app.models import IndustrySnapshot, IndustrySnapshotItem  # noqa: E402
from app.services.merging import DirectionCount  # noqa: E402
from app.services.snapshot_writer import build_snapshot  # noqa: E402
from scripts._db import build_engine, database_url  # noqa: E402

ORG_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
SITE_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")
UTC = timezone.utc

# 虚构方向：编码沿用行业门类写法，名称与计数全部虚构。
CATALOG = [
    ("C35", "装备制造"),
    ("I65", "软件与信息服务"),
    ("M73", "研发设计"),
    ("F51", "批发贸易"),
    ("L72", "商务服务"),
    ("R90", "文化创意"),
    ("G54", "仓储物流"),
    ("E50", "建筑安装"),
]


def month_start(anchor: date, delta: int) -> date:
    index = anchor.year * 12 + (anchor.month - 1) + delta
    return date(index // 12, index % 12 + 1, 1)


def directions(counts: list[int]) -> list[DirectionCount]:
    return [
        DirectionCount(industry_code=code, industry_name=name, member_company_count=count)
        for (code, name), count in zip(CATALOG, counts)
    ]


def ensure_schema() -> None:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(config, "head")


def main() -> int:
    parser = argparse.ArgumentParser(description="灌入虚构的产业方向快照演示数据")
    parser.add_argument("--force", action="store_true", help="已有数据时仍然追加")
    args = parser.parse_args()

    engine = build_engine(database_url())
    ensure_schema()
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    session: Session = factory()

    existing = session.scalar(select(func.count()).select_from(IndustrySnapshot))
    if existing and not args.force:
        print(f"skip: 已有 {existing} 份快照，未写入新数据（需要追加请加 --force）")
        session.close()
        engine.dispose()
        return 0

    anchor = date(2026, 11, 30)
    created = 0
    for offset in range(13):
        point = month_start(anchor, -offset)
        snapshot_date = point + timedelta(days=27)
        base_count = 30 + offset * 2
        counts = [base_count + 12, base_count, 9 + offset % 3, 7, 6, 4, 2, 1]
        build_snapshot(
            session,
            org_id=ORG_ID,
            site_id=SITE_ID,
            snapshot_date=snapshot_date,
            directions=directions(counts),
            published=True,
        )
        created += 1

    # 同月更早的一份：验证「每月最后一份」而不是随便一份。
    build_snapshot(
        session,
        org_id=ORG_ID,
        site_id=SITE_ID,
        snapshot_date=date(2026, 11, 10),
        directions=directions([20, 18, 9, 7, 6, 3, 2, 1]),
        published=True,
    )
    # 更新但未发布的：读接口应当忽略它。
    build_snapshot(
        session,
        org_id=ORG_ID,
        site_id=SITE_ID,
        snapshot_date=date(2026, 12, 31),
        directions=directions([99, 88, 77, 66, 55, 44, 33, 22]),
        published=False,
    )
    session.commit()
    created += 2

    snapshots = session.scalar(select(func.count()).select_from(IndustrySnapshot))
    items = session.scalar(select(func.count()).select_from(IndustrySnapshotItem))
    print(f"created_snapshots={created}")
    print(f"total_snapshots={snapshots}")
    print(f"total_items={items}")
    print("published_months=13")
    print("extra_published_in_same_month=2026-11-10")
    print("unpublished_snapshot_date=2026-12-31")
    print("seeded_at=" + datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
    session.close()
    engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
