"""应用入口：装配路由与统一错误响应。"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.site import router as site_router
from app.config import API_DESCRIPTION, API_TITLE, API_VERSION, DOCS_URL, OPENAPI_URL
from app.errors import ApiError, describe_validation_error, envelope


def create_app() -> FastAPI:
    app = FastAPI(
        title=API_TITLE,
        version=API_VERSION,
        description=API_DESCRIPTION,
        docs_url=DOCS_URL,
        openapi_url=OPENAPI_URL,
    )
    app.include_router(site_router)

    @app.exception_handler(ApiError)
    async def _api_error_handler(_request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=envelope(None, code=exc.code, message=exc.message),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = exc.errors()
        first = describe_validation_error(details[0]) if details else "参数不合法"
        return JSONResponse(
            status_code=422,
            content=envelope(None, code=422, message=f"参数校验失败（{first}）"),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error_handler(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=envelope(None, code=exc.status_code, message=str(exc.detail)),
        )

    return app


app = create_app()
