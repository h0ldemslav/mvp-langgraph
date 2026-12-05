from __future__ import annotations

from fastapi import Request, status, HTTPException
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.core.errors import ErrorCode, ProblemDetails

async def problem_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    status_code = exc.status_code
    detail = str(exc.detail)
    
    # Map status code or details to ErrorCode
    code = ErrorCode.VALIDATION_ERROR
    if status_code == 401:
        code = ErrorCode.UNAUTHENTICATED
    elif status_code == 403:
        code = ErrorCode.FORBIDDEN
    elif status_code == 404:
        code = ErrorCode.NOT_FOUND
    elif status_code == 409:
        code = ErrorCode.CONFLICT
    elif status_code == 422:
        code = ErrorCode.VALIDATION_ERROR

    problem = ProblemDetails(
        type="about:blank",
        title=detail,
        status=status_code,
        detail=detail,
        instance=request.url.path,
        code=code,
    )
    return JSONResponse(
        status_code=status_code,
        content=problem.model_dump(),
        media_type="application/problem+json",
    )

async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors_list = []
    for error in exc.errors():
        loc = ".".join(str(l) for l in error.get("loc", []))
        errors_list.append({
            "field": loc,
            "message": error.get("msg", "Invalid value"),
        })

    problem = ProblemDetails(
        type="about:blank",
        title="Validation Error",
        status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail="Request validation failed",
        instance=request.url.path,
        code=ErrorCode.VALIDATION_ERROR,
        errors=errors_list,
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=problem.model_dump(),
        media_type="application/problem+json",
    )
