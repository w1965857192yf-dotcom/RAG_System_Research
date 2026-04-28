from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

from backend.app.core.errors import AppError


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
