"""ASGI-level request tracing without buffering uploads or streamed answers."""
import json
import logging
from time import perf_counter
from uuid import uuid4

from starlette.responses import JSONResponse

logger = logging.getLogger("learnmate.requests")


class RequestObservabilityMiddleware:
  def __init__(self, app):
    self.app = app

  async def __call__(self, scope, receive, send):
    if scope["type"] != "http":
      await self.app(scope, receive, send)
      return
    request_id = uuid4().hex
    scope.setdefault("state", {})["request_id"] = request_id
    started = perf_counter()
    response_started = False
    status_code = 500
    error_type = None

    async def traced_send(message):
      nonlocal response_started, status_code
      if message["type"] == "http.response.start":
        response_started = True
        status_code = message["status"]
        headers = [(key, value) for key, value in message.get("headers", []) if key.lower() != b"x-request-id"]
        message = {**message, "headers": [*headers, (b"x-request-id", request_id.encode("ascii"))]}
      await send(message)

    try:
      await self.app(scope, receive, traced_send)
    except Exception as exc:
      error_type = type(exc).__name__
      if response_started:
        # Never turn an interrupted stream into a successful second response.
        raise
      response = JSONResponse(status_code=500, content={
        "detail": "服务暂时出现问题，请稍后重试", "request_id": request_id,
      })
      await response(scope, receive, traced_send)
    finally:
      route = scope.get("route")
      # Route templates only: no URLs with personal identifiers, queries, tokens or body text.
      record = {"request_id": request_id, "method": scope["method"],
        "route": getattr(route, "path", "unmatched"), "status": status_code,
        "duration_ms": round((perf_counter() - started) * 1000, 2), "error_type": error_type}
      logger.log(logging.ERROR if error_type else logging.INFO, json.dumps(record, ensure_ascii=False))
