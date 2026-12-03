import json
import time
from uuid import uuid4

from fastapi import Request


def log_event(operation: str, **fields):
    print(json.dumps({"operation": operation, **fields}, ensure_ascii=False, separators=(",", ":")), flush=True)


async def request_log(request: Request, call_next):
    request_id = uuid4().hex
    request.state.request_id = request_id
    started = time.monotonic()
    status = 500
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        status = response.status_code
        return response
    finally:
        log_event("http", request_id=request_id, method=request.method, path=request.url.path, status=status,
                  duration_ms=round((time.monotonic() - started) * 1000, 2))
