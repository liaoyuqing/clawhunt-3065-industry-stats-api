"""响应模型：字段名即公开契约，多一个字段都算契约变更。"""

from __future__ import annotations

from datetime import date
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class IndustryItem(BaseModel):
    """一个产业方向的汇总计数，不含任何企业级信息。"""

    model_config = ConfigDict(extra="forbid")

    industry_code: str = Field(description="方向编码，如 C35；合并方向固定为 OTHER")
    industry_name: str = Field(description="方向名称；合并方向固定为「其他」")
    member_company_count: int = Field(description="该方向在籍会员企业数（整数）")
    share_bp: int = Field(description="万分比份额，全部分向合计 10000")
    is_merged: bool = Field(description="是否由若干少于 5 家的方向合并而来")


class IndustrySnapshotData(BaseModel):
    """最新一份已发布快照。"""

    model_config = ConfigDict(extra="forbid")

    snapshot_date: date = Field(description="快照日期（YYYY-MM-DD）")
    total_member_companies: int = Field(description="在籍会员企业合计")
    items: list[IndustryItem] = Field(description="方向计数，按企业数降序")
    methodology: str = Field(description="统计口径说明")


class HistoryPoint(BaseModel):
    """月度趋势上的一个点：该月最后一份已发布快照。"""

    model_config = ConfigDict(extra="forbid")

    month: str = Field(description="月份（YYYY-MM）")
    snapshot_date: date = Field(description="该月最后一份已发布快照的日期")
    total_member_companies: int = Field(description="该快照的在籍会员企业合计")
    items: list[IndustryItem] = Field(description="该快照的方向计数")


class ApiResponse(BaseModel, Generic[T]):
    """统一响应包：code=0 表示成功，data 为 null 表示当期没有可展示内容。"""

    model_config = ConfigDict(extra="forbid")

    code: int = Field(default=0, description="0 成功；非 0 为错误码，通常与 HTTP 状态一致")
    message: str = Field(default="ok", description="人可读的结果说明")
    data: T | None = Field(default=None, description="业务数据，无数据时为 null")
