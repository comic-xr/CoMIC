"""The sidecar's HTTP endpoints: the health check that starts a session under `proactive`, the request each Help-Needed
Moment posts, and each of the agent's steps on an accepted offer."""

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Type

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError

from .conditions import CONDITIONS, Answer, Answering, proactive, proactive_step
from .model import ModelSettings, unreachable
from .moment import MomentRequest
from .recordings import RecordingsMount
from .request import form_error, rows_as_written
from .session import Session
from .step import StepRequest
from .strict import Strict
from .triggers_log import TriggersLog


class Health(Strict):
    """Unity's health check as a Space opens: the session's folder and condition."""

    session_folder: str
    condition: str


def utc_now() -> str:
    """Now in UTC as every session file writes it: ISO 8601, to the microsecond."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def refuse(status: int, error: str) -> JSONResponse:
    """A request the sidecar won't take, with the one sentence Unity shows."""
    return JSONResponse({"error": error}, status_code=status)


def invalid(error: str, nothing: Optional[Dict[str, Any]] = None) -> Answer:
    """No Card, or nothing else, for a request the sidecar can't read, with why, in its line and in the response."""
    return Answer(None, "invalid_trigger", log={"error": error, **(nothing or {})},
                  response={"error": error, **(nothing or {})})


def id_in(body: Any, key: str) -> Optional[str]:
    """The ID of what the request is about, its moment or step under `key`, if it has one."""
    about = body.get(key) if isinstance(body, dict) else None
    about_id = about.get("id") if isinstance(about, dict) else None
    return about_id if isinstance(about_id, str) else None


def given_in(body: Any, key: Optional[str]) -> Dict[str, Any]:
    """The request's field `key`, if any, as it gives it at its top level, null when it doesn't, or when it isn't an
    object; nothing with no `key`."""
    if key is None:
        return {}
    return {key: body.get(key) if isinstance(body, dict) else None}


def create_app(model: ModelSettings = ModelSettings(), recordings: Optional[RecordingsMount] = None) -> FastAPI:
    """The sidecar, calling `model` under `proactive`, and finding session folders through `recordings` when it runs in
    a container, or where Unity names them with none."""
    app = FastAPI(title="Proactive-VLM sidecar")
    current: dict = {"session": None}

    async def answer_post(request: Request, form: Type[BaseModel], answering: Answering, key: str,
                          card: bool = True, nothing: Optional[Dict[str, Any]] = None, given: Optional[str] = None):
        """Answers one request in `form`, about what's under `key`, with `answering`, and adds its line to
        triggers.jsonl, with the request's own field `given` names, if any, beside the model settings, null when the
        request leaves it out. Its answer has a Card, unless `card` is false, as for a step, whose answer to a request
        not in its form has `nothing` in it instead."""
        received = time.perf_counter()
        utc = utc_now()
        session: Optional[Session] = current["session"]
        if session is None:
            return refuse(409, "The sidecar has no session: Unity's health check starts one.")
        raw = (await request.body()).decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
            form.model_validate(body)
            status = 200
            # Logged as it came; answered with its rows as their CSV writes them.
            answer = await run_in_threadpool(answering, rows_as_written(body), session)
        except json.JSONDecodeError as e:
            # Logged as it came, since it can't be read.
            body, status, answer = raw, 422, invalid("The request isn't JSON: " + str(e) + ".", nothing)
        except ValidationError as e:
            status, answer = 422, invalid(form_error(e), nothing)
        about = id_in(body, key)
        cards = {"card": answer.card} if card else {}
        session.log.write({
            key: about,
            "utc": utc,
            "condition": session.condition,
            "image_set": session.model.image_set,
            "observe_structure": session.model.observe_structure,
            "give_pace_facts": session.model.give_pace_facts,
            "examples": session.model.examples,
            "row_findings": session.model.row_findings,
            **given_in(body, given),
            "trigger": body,
            **answer.log,
            **cards,
            "reason": answer.reason,
            "latency": round(time.perf_counter() - received, 6),
        })
        return JSONResponse({key: about, "condition": session.condition, **answer.response,
                             **cards, "reason": answer.reason}, status_code=status)

    @app.post("/health")
    def health(body: Health):
        if body.condition not in CONDITIONS:
            return refuse(422, "The sidecar can't answer under --condition \"" + body.condition + "\", only under " +
                          ", ".join(CONDITIONS) + ".")
        folder = Path(body.session_folder) if recordings is None else recordings.session_folder(body.session_folder)
        if folder is None:
            return refuse(503, recordings.outside(body.session_folder))
        # A session whose model can't be called would silently show no Card, so it never starts.
        error = unreachable(model)
        if error is not None:
            return refuse(503, error)
        current["session"] = Session(folder, body.condition, TriggersLog(folder), model)
        # Unity records the model and its settings in session.json.
        return {"status": "ok", "session_folder": body.session_folder, "condition": body.condition,
                "model": model.describe()}

    @app.post("/moment")
    async def moment(request: Request):
        # The Mark structure the offer eval may give the moment, logged so every sample says which fact it was given.
        return await answer_post(request, MomentRequest, proactive, "moment", given="mark_structure")

    @app.post("/step")
    async def step(request: Request):
        return await answer_post(request, StepRequest, proactive_step, "step", card=False,
                                 nothing={"action": None, "finding": None})

    return app
