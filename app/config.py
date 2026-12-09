"""运行期配置：只从环境变量读取，仓库里不保存连接串与任何凭据。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

DATABASE_URL_ENV = "DATABASE_URL"
SQL_ECHO_ENV = "SQL_ECHO"

API_TITLE = "会员空间平台 · 官网产业方向统计接口"
API_VERSION = "1.0.0"
API_DESCRIPTION = (
    "面向官网公开页面的只读聚合接口：最新一份已发布产业方向快照，以及近 N 个月的月度趋势。"
    "只提供方向级汇总计数，不接受任何企业级下钻参数，响应中不含企业名称或企业标识。"
)
DOCS_URL = "/docs"
OPENAPI_URL = "/openapi.json"


class ConfigError(RuntimeError):
    """环境变量缺失或取值非法。"""


def _as_bool(raw: str | None, *, default: bool = False) -> bool:
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """进程级配置。连接串与回显开关都只来自环境变量。"""

    database_url: str
    sql_echo: bool = False

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        values = os.environ if env is None else env
        url = (values.get(DATABASE_URL_ENV) or "").strip()
        if not url:
            raise ConfigError(
                "缺少环境变量 DATABASE_URL；连接串示例见仓库根目录 .env.example"
            )
        if "://" not in url:
            raise ConfigError("DATABASE_URL 必须是 SQLAlchemy 连接串（形如 driver://...）")
        return cls(database_url=url, sql_echo=_as_bool(values.get(SQL_ECHO_ENV)))
