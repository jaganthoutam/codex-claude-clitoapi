"""Minimal OpenAI-style client for the ClitoAPI gateway."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

import httpx


@dataclass
class _Message:
    role: str
    content: Optional[str]


@dataclass
class _Choice:
    index: int
    message: _Message
    finish_reason: Optional[str]


@dataclass
class ChatCompletion:
    id: str
    object: str
    created: int
    model: str
    choices: list[_Choice]


class _ChatCompletions:
    def __init__(self, client: "ClitoAPI") -> None:
        self._c = client

    def create(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        temperature: Optional[float] = None,
        stream: bool = False,
        **kwargs: Any,
    ) -> ChatCompletion:
        _ = kwargs
        url = f"{self._c.base_url.rstrip('/')}/v1/chat/completions"
        payload: dict[str, Any] = {"model": model, "messages": messages, "stream": stream}
        if temperature is not None:
            payload["temperature"] = temperature
        r = self._c._request("POST", url, json=payload)
        data = r.json()
        choices = []
        for ch in data.get("choices", []):
            msg = ch.get("message") or {}
            choices.append(
                _Choice(
                    index=ch.get("index", 0),
                    message=_Message(role=msg.get("role", "assistant"), content=msg.get("content")),
                    finish_reason=ch.get("finish_reason"),
                )
            )
        return ChatCompletion(
            id=data["id"],
            object=data.get("object", "chat.completion"),
            created=data.get("created", 0),
            model=data.get("model", model),
            choices=choices,
        )


class _Chat:
    def __init__(self, client: "ClitoAPI") -> None:
        self.completions = _ChatCompletions(client)


class ClitoAPI:
    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:8765",
        api_key: Optional[str] = None,
        timeout_s: float = 120.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout_s
        self.chat = _Chat(self)

    def _headers(self) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        if self._api_key:
            h["Authorization"] = f"Bearer {self._api_key}"
        return h

    def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        with httpx.Client(timeout=self._timeout) as client:
            r = client.request(method, url, headers=self._headers(), **kwargs)
        r.raise_for_status()
        return r
