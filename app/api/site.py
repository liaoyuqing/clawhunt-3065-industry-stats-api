"""官网公开路由：两个只读接口，统一 /api/site 前缀。

接口不声明任何企业级参数；未声明的查询参数按 OpenAPI/REST 惯例忽略，
既不会改变结果，也没有任何读取企业表的代码路径，因此无法下钻到企业级。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_session
from app.schemas import ApiResponse, HistoryPoint, IndustrySnapshotData
from app.services import industry_stats

router = APIRouter(prefix="/api/site", tags=["官网·产业方向统计"])


@router.get(
    "/industry-stats",
    response_model=ApiResponse[IndustrySnapshotData],
    summary="最新一份已发布产业方向快照",
    description=(
        "返回最近一份 published=true 的快照。没有任何已发布快照（含只有未发布快照、"
        "或快照已软删除）时 HTTP 200 且 data=null。"
    ),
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
