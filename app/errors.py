"""统一响应包与业务异常：所有出口都是 {code, message, data}。"""

from __future__ import annotations

from typing import Any


class ApiError(Exception):
    """带 HTTP 状态码的业务异常，由全局处理器渲染成统一响应包。"""

    def __init__(self, status_code: int, message: str, *, code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.code = status_code if code is None else code


def envelope(data: Any = None, *, code: int = 0, message: str = "ok") -> dict[str, Any]:
    """成功响应的统一形状；data 为 None 时 JSON 里就是 null。"""
    return {"code": code, "message": message, "data": data}


def describe_validation_error(error: dict[str, Any]) -> str:
    """把 pydantic 的定位信息压成一句人话，便于调用方定位参数。"""
    location = ".".join(
        str(part) for part in error.get("loc", ()) if part not in {"query", "body", "path"}
    )
    message = str(error.get("msg") or "取值不合法")
    return f"{location or '参数'}：{message}"
