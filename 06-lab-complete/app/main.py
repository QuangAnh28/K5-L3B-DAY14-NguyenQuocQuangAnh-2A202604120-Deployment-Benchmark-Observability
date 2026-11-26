import json
import logging
from contextlib import asynccontextmanager
from time import perf_counter

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from redis.exceptions import RedisError
from utils.mock_llm import ask as llm_ask

from .auth import verify_api_key
from .config import settings
from .cost_guard import INPUT_NANO_USD, OUTPUT_NANO_USD, reserve_budget, settle_budget
from .rate_limiter import check_rate_limit
from .redis_client import r, redis_healthy


logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("agent")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(json.dumps({"event": "startup", "environment": settings.environment}))
    try:
        yield
    finally:
        # Uvicorn drains in-flight requests before invoking lifespan shutdown.
        r.close()
        logger.info(json.dumps({"event": "shutdown"}))


app = FastAPI(title="Production AI Agent", lifespan=lifespan)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)


@app.middleware("http")
async def log_request(request: Request, call_next):
    started = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        logger.info(json.dumps({"event": "request", "method": request.method,
                                "path": request.url.path, "status": status,
                                "ms": round((perf_counter() - started) * 1000, 2)}))


@app.exception_handler(RedisError)
async def redis_error(request: Request, exc: RedisError):
    return JSONResponse(status_code=503, content={"detail": "State store unavailable"})


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    if not redis_healthy():
        raise HTTPException(status_code=503, detail="Redis unavailable")
    return {"status": "ready"}


@app.post("/ask")
def ask(body: AskRequest, key: str = Depends(verify_api_key)):
    check_rate_limit(key)
    budget_key, reserved = reserve_budget(body.question)
    actual = 0
    try:
        answer = llm_ask(body.question)
        actual = len(body.question.split()) * INPUT_NANO_USD + len(answer.split()) * OUTPUT_NANO_USD
    finally:
        settle_budget(budget_key, reserved, actual)
    return {"question": body.question, "answer": answer}
