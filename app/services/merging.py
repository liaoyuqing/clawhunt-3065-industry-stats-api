"""方向合并口径与万分比份额分配，都是纯函数，可单独测。

业务口径：统计对象是在籍会员企业；一个方向（行业）的在籍会员企业少于 5 家时，
不再单独展示，统一并入「其他」，并置 is_merged=True。
合并发生在快照写入阶段，所以库里不保留少于阈值的原始方向，读接口也无从泄漏。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

MERGE_THRESHOLD = 5
OTHER_CODE = "OTHER"
OTHER_NAME = "其他"
BASIS_POINTS = 10_000


class MergeError(ValueError):
    """方向数据不满足合并前提。"""


@dataclass(frozen=True)
class DirectionCount:
    """写入前的一个方向计数（原始明细）。"""

    industry_code: str
    industry_name: str
    member_company_count: int


@dataclass(frozen=True)
class MergedDirection:
    """合并后的一个展示方向。"""

    industry_code: str
    industry_name: str
    member_company_count: int
    is_merged: bool


def merge_small_directions(
    rows: Iterable[DirectionCount], threshold: int = MERGE_THRESHOLD
) -> list[MergedDirection]:
    """把计数小于 threshold 的方向并成一条 other；other 的计数是这些小方向之和。"""
    if threshold < 1:
        raise MergeError("合并阈值必须是不小于 1 的整数")

    kept: list[MergedDirection] = []
    small_total = 0
    small_codes: list[str] = []
    seen_codes: set[str] = set()

    for row in rows:
        if row.member_company_count < 0:
            raise MergeError(f"方向 {row.industry_code} 的计数不能为负")
        if not row.industry_code or row.industry_code == OTHER_CODE:
            raise MergeError(f"{OTHER_CODE} 是保留方向编码，不能出现在原始明细里")
        if row.industry_code in seen_codes:
            raise MergeError(f"方向编码重复：{row.industry_code}")
        seen_codes.add(row.industry_code)
        if row.member_company_count < threshold:
            small_total += row.member_company_count
            small_codes.append(row.industry_code)
        else:
            kept.append(
                MergedDirection(
                    industry_code=row.industry_code,
                    industry_name=row.industry_name,
                    member_company_count=row.member_company_count,
                    is_merged=False,
                )
            )

    if small_codes:
        kept.append(
            MergedDirection(
                industry_code=OTHER_CODE,
                industry_name=OTHER_NAME,
                member_company_count=small_total,
                is_merged=True,
            )
        )
    return kept


def apportion_share_bp(
    counts: Sequence[int], *, denominator: int | None = None, total_bp: int = BASIS_POINTS
) -> list[int]:
    """按最大余数法把计数换算成万分比，合计不超过 total_bp。

    普通四舍五入会让合计在 9998~10002 之间漂移，饼图与趋势图都会对不上；
    这里把差额按余数从大到小逐个补 1，余数相同按出现顺序，结果确定可复现。
    当分母等于计数合计时合计恰好是 total_bp；当分母更大（例如按快照总数做历史对比）
    时，多出来的份额不硬凑给某个方向，合计会小于 total_bp。
    """
    if total_bp <= 0:
        raise ValueError("total_bp 必须为正整数")
    values = list(counts)
    if any(value < 0 for value in values):
        raise ValueError("计数不能为负")
    denom = sum(values) if denominator is None else denominator
    if denom <= 0:
        return [0 for _ in values]

    base: list[int] = []
    remainders: list[tuple[int, int]] = []
    for index, value in enumerate(values):
        quotient, remainder = divmod(value * total_bp, denom)
        base.append(quotient)
        remainders.append((remainder, index))

    missing = total_bp - sum(base)
    candidates = [(remainder, index) for remainder, index in remainders if remainder > 0]
    for _remainder, index in sorted(candidates, key=lambda pair: (-pair[0], pair[1]))[
        : max(missing, 0)
    ]:
        base[index] += 1
    return base
