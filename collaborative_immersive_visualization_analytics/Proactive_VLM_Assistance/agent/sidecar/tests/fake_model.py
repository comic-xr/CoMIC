"""A fake OpenAI-compatible model server, on 127.0.0.1 in a thread, that answers each chat completion with the next
scripted answer and keeps every request it was sent, so the tests reach the model only over HTTP, as the sidecar
does."""

import asyncio
import json
import socket
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


@dataclass
class Scripted:
    """One answer: the message's content, its finish reason, and how long to wait first; or an HTTP error."""

    content: Optional[str]
    finish_reason: str = "stop"
    delay: float = 0
    status: int = 200
    usage: Dict[str, int] = field(
        default_factory=lambda: {"prompt_tokens": 4321, "completion_tokens": 87, "total_tokens": 4408})


def answer(response: Dict[str, Any], **kwargs) -> Scripted:
    """A scripted answer whose content is `response`, as the model writes it: JSON text."""
    return Scripted(json.dumps(response), **kwargs)


class FakeModelServer:
    def __init__(self):
        self.answers: List[Scripted] = []
        self.requests: List[Dict[str, Any]] = []
        # Every request to its tokenizer, kept apart from the chat completions.
        self.tokenized: List[Dict[str, Any]] = []
        # The HTTP status its tokenizer answers with.
        self.tokenize_status = 200
        # How to answer each request, from the request, in place of the scripted answers in order: for calls that may
        # come in any order, as when several moments are in flight at once.
        self.answering: Optional[Callable[[Dict[str, Any]], Scripted]] = None
        # How many chat completions it is answering now, and the most it has answered at once.
        self.in_flight = 0
        self.most_in_flight = 0
        # The HTTP status its model list answers with, which the sidecar's health check asks for.
        self.models_status = 200
        # How many times it has been asked for its model list.
        self.models_asked = 0
        app = FastAPI()

        @app.get("/v1/models")
        async def models():
            self.models_asked += 1
            if self.models_status != 200:
                return JSONResponse({"error": {"message": "scripted failure", "type": "server_error"}},
                                    status_code=self.models_status)
            return {"object": "list", "data": [{"id": "fake/vlm", "object": "model", "owned_by": "fake"}]}

        # vLLM's tokenizer, at the server's root: here a message counts as its words and 3 more, its chat template's
        # wrapping (#163).
        @app.post("/tokenize")
        async def tokenize(request: Request):
            body = await request.json()
            self.tokenized.append(body)
            if self.tokenize_status != 200:
                return JSONResponse({"detail": "Not Found"}, status_code=self.tokenize_status)
            count = sum(len(message["content"].split()) + 3 for message in body["messages"])
            return {"count": count, "max_model_len": 32768, "tokens": list(range(count)), "token_strs": None}

        @app.post("/v1/chat/completions")
        async def chat_completions(request: Request):
            body = await request.json()
            self.requests.append(body)
            scripted = self.answers.pop(0) if self.answering is None else self.answering(body)
            self.in_flight += 1
            self.most_in_flight = max(self.most_in_flight, self.in_flight)
            try:
                if scripted.delay:
                    await asyncio.sleep(scripted.delay)
            finally:
                self.in_flight -= 1
            if scripted.status != 200:
                return JSONResponse({"error": {"message": "scripted failure", "type": "server_error"}},
                                    status_code=scripted.status)
            return {
                "id": "chatcmpl-fake", "object": "chat.completion", "created": 0, "model": body.get("model"),
                "choices": [{"index": 0, "message": {"role": "assistant", "content": scripted.content},
                             "finish_reason": scripted.finish_reason}],
                "usage": scripted.usage,
            }

        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.url = "http://127.0.0.1:" + str(port) + "/v1"
        self._server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
        self._thread = threading.Thread(target=self._server.run, daemon=True)

    def start(self) -> "FakeModelServer":
        self._thread.start()
        for _ in range(200):
            if self._server.started:
                return self
            time.sleep(0.025)
        raise RuntimeError("the fake model server didn't start")

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(5)

    def script(self, *answers: Scripted) -> None:
        """The next answers, in order, forgetting any earlier ones and every request so far, its tokenizer's too, how
        many were in flight and how many times its model list was asked for, with its model list answering again."""
        self.answers = list(answers)
        self.answering = None
        self.requests = []
        self.tokenized = []
        self.tokenize_status = 200
        self.in_flight = 0
        self.most_in_flight = 0
        self.models_status = 200
        self.models_asked = 0

    def answer_by(self, answering: Callable[[Dict[str, Any]], Scripted]) -> None:
        """Answers each request with what `answering` gives for it, however many come and in whatever order, after
        forgetting everything script() forgets."""
        self.script()
        self.answering = answering
