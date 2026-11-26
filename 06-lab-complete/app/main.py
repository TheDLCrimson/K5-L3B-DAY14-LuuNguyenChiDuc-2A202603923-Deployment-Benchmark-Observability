"""
Production AI Agent (Part 6).

POST /ask flows: API key (401) -> input validation (422) -> rate limit (429) -> budget (402) -> model.
Redis holds all shared state, so any instance can serve any request.
"""
import json
import logging
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import redis
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app import redis_client
from app.auth import verify_api_key
from app.config import settings
from app.cost_guard import check_budget, cost_usd, estimate_tokens, record_cost
from app.rate_limiter import check_rate_limit
from utils.mock_llm import ask as llm_ask


# ── Structured logging (criterion 10): one JSON object per line ──
class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "event": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            entry["traceback"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


# A dedicated logger, so no other library's logging setup can silence or reformat it.
logger = logging.getLogger("agent")
_handler = logging.StreamHandler(sys.stdout)
_handler.setFormatter(JsonFormatter())
logger.handlers = [_handler]
logger.setLevel(settings.log_level)
logger.propagate = False


def log(event: str, level: int = logging.INFO, **fields) -> None:
    logger.log(level, event, extra={"fields": fields})


# ── Startup and graceful shutdown (criterion 11) ──
@asynccontextmanager
async def lifespan(_: FastAPI):
    log("startup", environment=settings.environment, api_key_configured=bool(settings.agent_api_key),
        rate_limit_per_minute=settings.rate_limit_per_minute)
    yield
    # On SIGTERM uvicorn stops accepting connections and finishes the running requests,
    # and only then runs this part.
    redis_client.close()
    log("shutdown")


_production = settings.environment == "production"
app = FastAPI(
    title="Production AI Agent",
    lifespan=lifespan,
    docs_url=None if _production else "/docs",
    redoc_url=None if _production else "/redoc",
    openapi_url=None if _production else "/openapi.json",
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        # The traceback goes to the server log only; the client gets a plain message.
        logger.exception("unhandled_error", extra={"fields": {"path": request.url.path}})
        response = JSONResponse(status_code=500, content={"detail": "Internal server error"})
    # Path only: never the query string, the question or the API key.
    log("request", method=request.method, path=request.url.path, status=response.status_code,
        ms=round((time.perf_counter() - started) * 1000, 1))
    return response


@app.exception_handler(redis.RedisError)
def storage_unavailable(request: Request, error: redis.RedisError) -> JSONResponse:
    """Without Redis the limits cannot be checked, so refuse the request (fail closed)."""
    log("redis_error", logging.ERROR, path=request.url.path, error=type(error).__name__)
    return JSONResponse(status_code=503, content={"detail": "Storage unavailable, try again later"},
                        headers={"Retry-After": "5"})


class AskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(..., min_length=1, max_length=2000)
    user_id: str | None = Field(default=None, max_length=128)


@app.get("/health")
async def health():
    """Liveness (criterion 4): 200 while the process runs, whatever Redis does.

    It runs on the event loop, so it still answers when every worker thread is busy.
    """
    return {"status": "ok"}


@app.get("/ready")
def ready():
    """Readiness (criterion 5): 503 while Redis is unreachable, so no traffic is sent here."""
    if not redis_client.redis_healthy():
        return JSONResponse(status_code=503, content={"status": "not ready", "redis": "unreachable"})
    return {"status": "ready"}


# A plain "def": FastAPI runs it in a thread pool, so the blocking model call does not
# stall other requests, and running requests can all finish during shutdown.
@app.post("/ask")
def ask(body: AskRequest, api_key: str = Depends(verify_api_key)):
    check_rate_limit(api_key)
    input_tokens = estimate_tokens(body.question)
    reservation = check_budget(cost_usd(input_tokens, settings.max_output_tokens))
    try:
        answer = llm_ask(body.question)
    except Exception:
        record_cost(0, 0, reservation)  # the model failed: give the reservation back
        raise
    cost = record_cost(input_tokens, estimate_tokens(answer), reservation)
    return {"question": body.question, "answer": answer, "cost_usd": round(cost, 8)}
