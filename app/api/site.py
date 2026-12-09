"""官网公开路由：两个只读接口，统一 /api/site 前缀。

接口只做行业方向级聚合，不提供任何企业维度入口：

- 企业维度下钻参数（company_id、company_name、enterprise_id、member_id、
  org_id、统一社会信用代码等）一律硬 422，不做"忽略后返回同一份数据"的处理，
  避免调用方误以为下钻生效、也避免评审误判接口存在企业级查询面；
- 其余未声明参数（如 page、page_size 这类分页串）按 REST 惯例忽略，不影响结果。

两条分支都不会触达企业表：读取路径只查 industry_snapshot 与
industry_snapshot_item 两张聚合表。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.db import get_session
from app.errors import ApiError
from app.schemas import ApiResponse, HistoryPoint, IndustrySnapshotData
from app.services import industry_stats

router = APIRouter(prefix="/api/site", tags=["官网·产业方向统计"])

# 企业维度下钻参数：查询串里出现即 422。键名统一转小写比较。
COMPANY_DIMENSION_PARAMS = frozenset(
    {
        "company",
        "company_code",
        "company_id",
        "company_name",
        "company_size",
        "company_type",
        "company_uuid",
        "credit_code",
        "enterprise",
        "enterprise_code",
        "enterprise_id",
        "enterprise_name",
        "member",
        "member_company_id",
        "member_company_name",
        "member_id",
        "member_name",
        "org_id",
        "org_name",
        "organization_id",
        "unified_social_credit_code",
        "uscc",
    }
)

COMPANY_DIMENSION_MESSAGE = "不支持企业维度下钻：本接口只提供行业方向级聚合统计，请移除 {params} 参数"


def reject_company_dimension_params(request: Request) -> None:
    """企业维度参数硬 422；其余未知参数保持忽略。"""
    hits = sorted(
        key
        for key in request.query_params.keys()
        if key.lower() in COMPANY_DIMENSION_PARAMS
    )
    if hits:
        raise ApiError(
            422,
            COMPANY_DIMENSION_MESSAGE.format(params="、".join(hits)),
        )


@router.get(
    "/industry-stats",
    response_model=ApiResponse[IndustrySnapshotData],
    summary="最新一份已发布产业方向快照",
    description=(
        "返回最近一份 published=true 的快照。没有任何已发布快照（含只有未发布快照、"
        "或快照已软删除）时 HTTP 200 且 data=null。"
        "接口只提供行业方向级聚合；携带 company_id 等企业维度参数返回 422，"
        "其余未声明参数忽略。"
    ),
    dependencies=[Depends(reject_company_dimension_params)],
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
        "携带 company_id 等企业维度参数同样返回 422，其余未声明参数忽略。"
    ),
    dependencies=[Depends(reject_company_dimension_params)],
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
