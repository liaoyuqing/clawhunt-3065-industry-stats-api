"""官网公开路由：两个只读接口，统一 /api/site 前缀。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.db import get_session
from app.errors import ApiError
from app.schemas import ApiResponse, HistoryPoint, IndustrySnapshotData
from app.services import industry_stats

router = APIRouter(prefix="/api/site", tags=["官网·产业方向统计"])

_ALLOWED_LATEST: frozenset[str] = frozenset()
_ALLOWED_HISTORY: frozenset[str] = frozenset({"months"})


def _reject_unknown_params(request: Request, allowed: frozenset[str]) -> None:
    """公开接口只认白名单参数：任何企业级下钻参数一律 422，不静默忽略。"""
    unknown = sorted(set(request.query_params.keys()) - allowed)
    if unknown:
        raise ApiError(
            422,
            "接口只提供方向级汇总，不接受该查询参数：" + "、".join(unknown),
        )


def guard_latest(request: Request) -> None:
    _reject_unknown_params(request, _ALLOWED_LATEST)


def guard_history(request: Request) -> None:
    _reject_unknown_params(request, _ALLOWED_HISTORY)


@router.get(
    "/industry-stats",
    response_model=ApiResponse[IndustrySnapshotData],
    summary="最新一份已发布产业方向快照",
    description=(
        "返回最近一份 published=true 的快照。没有任何已发布快照（含只有未发布快照、"
        "或快照已软删除）时 HTTP 200 且 data=null。"
    ),
    dependencies=[Depends(guard_latest)],
)
def get_industry_stats(session: Session = Depends(get_session)):
    snapshot = industry_stats.latest_published_snapshot(session)
    if snapshot is None:
        return ApiResponse[IndustrySnapshotData](data=None)
    payload = industry_stats.snapshot_payload(session, snapshot)
    return ApiResponse[IndustrySnapshotData](data=IndustrySnapshotData(**payload))


@router.get(
    "/industry-stats/history",
    response_model=ApiResponse[list[HistoryPoint]],
    summary="近 N 个月产业方向趋势",
    description=(
        "以最新已发布快照所在月为最后一个月，回溯 months 个自然月，每月取该月最后一份"
        "已发布快照；没有数据的月份不出点。months 取值 1-24，越界返回 422。"
    ),
    dependencies=[Depends(guard_history)],
)
def get_industry_stats_history(
    months: int = Query(
        12,
        ge=industry_stats.MIN_MONTHS,
        le=industry_stats.MAX_MONTHS,
        description="回溯月份数，1-24",
    ),
    session: Session = Depends(get_session),
):
    rows = industry_stats.history_payload(session, months)
    return ApiResponse[list[HistoryPoint]](
        data=[HistoryPoint(**row) for row in rows]
    )
