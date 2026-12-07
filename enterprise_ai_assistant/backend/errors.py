import logging

from fastapi import Request
from fastapi.responses import JSONResponse

logger = logging.getLogger("enterprise.errors")

async def handle_unexpected_exception(
    request: Request,
    exc: Exception
):
    """
    Handle unexpected application errors without
    exposing internal technical details to clients.
    """

    request_id = getattr(
        request.state,
        "request_id",
        "unknown"
    )

    logger.error(
        "unhandled_application_error",
        exc_info=(
            type(exc),
            exc,
            exc.__traceback__
        ),
        extra={
            "request_id": request_id,
            "method": request.method,
            "route": getattr(
                request.scope.get("route"),
                "path",
                "unmatched"
            ),
            "status_code": 500,
            "error_type": type(exc).__name__
        }
    )

    return JSONResponse(
        status_code=500,

        content={
            "detail": "An unexpected server error occurred.",
            "request_id": request_id
        },

        headers={
            "X-Request-ID": request_id
        }
    )