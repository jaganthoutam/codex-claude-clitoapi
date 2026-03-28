"""FastAPI application: OpenAI-compatible routes."""

from __future__ import annotations

import uuid
from typing import Any, List, Optional, Union

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from clitoapi.bridge import now_unix, run_chat_completion

security = HTTPBearer(auto_error=False)


class ChatMessage(BaseModel):
    role: str
    content: Optional[Union[str, List[dict[str, Any]]]] = None


class ChatCompletionRequest(BaseModel):
    model: str
    messages: List[ChatMessage]
    temperature: Optional[float] = Field(default=None, ge=0, le=2)
    stream: bool = False


def create_app(*, api_key: Optional[str] = None) -> FastAPI:
    app = FastAPI(title="ClitoAPI", version="0.1.0")
    # Browser chat demos (Vite/React) call this API from another origin on localhost.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def openai_error_response(status_code: int, message: Any, *, err_type: str) -> JSONResponse:
        if isinstance(message, dict):
            message = message.get("message") or str(message)
        return JSONResponse(
            status_code=status_code,
            content={
                "error": {
                    "message": str(message),
                    "type": err_type,
                    "param": None,
                    "code": None,
                }
            },
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
        if exc.status_code == 401:
            err_type = "authentication_error"
        elif exc.status_code >= 500:
            err_type = "server_error"
        else:
            err_type = "invalid_request_error"
        return openai_error_response(exc.status_code, exc.detail, err_type=err_type)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return openai_error_response(400, "invalid request body", err_type="invalid_request_error")

    def require_key(
        request: Request,
        creds: Optional[HTTPAuthorizationCredentials] = Depends(security),
    ) -> None:
        if api_key is None:
            return
        token = None
        if creds and creds.scheme.lower() == "bearer":
            token = creds.credentials
        if not token:
            auth = request.headers.get("authorization", "")
            if auth.lower().startswith("bearer "):
                token = auth[7:].strip()
        if token != api_key:
            raise HTTPException(status_code=401, detail="invalid API key")

    @app.get("/")
    def root() -> dict[str, str]:
        return {
            "service": "clitoapi",
            "health": "/health",
            "openai_compatible": "/v1/chat/completions",
            "models": "/v1/models",
        }

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/v1/models")
    def list_models(_: None = Depends(require_key)) -> dict[str, Any]:
        return {
            "object": "list",
            "data": [
                {
                    "id": "stub",
                    "object": "model",
                    "created": now_unix(),
                    "owned_by": "clitoapi",
                },
                {
                    "id": "codex-local",
                    "object": "model",
                    "created": now_unix(),
                    "owned_by": "clitoapi",
                },
                {
                    "id": "claude-local",
                    "object": "model",
                    "created": now_unix(),
                    "owned_by": "clitoapi",
                },
                {
                    "id": "clitoapi-balance",
                    "object": "model",
                    "created": now_unix(),
                    "owned_by": "clitoapi",
                },
            ],
        }

    @app.post("/v1/chat/completions")
    def chat_completions(
        body: ChatCompletionRequest,
        _: None = Depends(require_key),
    ) -> JSONResponse:
        if body.stream:
            raise HTTPException(
                status_code=400,
                detail={"message": "stream=true not yet supported; omit stream or set false"},
            )
        try:
            msgs = [m.model_dump() for m in body.messages]
            result = run_chat_completion(
                model=body.model,
                messages=msgs,
                temperature=body.temperature,
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
        except RuntimeError as e:
            raise HTTPException(status_code=502, detail=str(e)) from e

        cid = f"chatcmpl-{uuid.uuid4().hex[:24]}"
        created = now_unix()
        return JSONResponse(
            {
                "id": cid,
                "object": "chat.completion",
                "created": created,
                "model": body.model,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": result.content},
                        "finish_reason": result.finish_reason,
                    }
                ],
                "usage": {
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                },
            }
        )

    return app
