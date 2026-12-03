"""The model the sidecar calls under `proactive`, through an OpenAI-compatible chat completions endpoint only, so vLLM can
be swapped for llama.cpp with Gemma 4 by configuration (ADR 0007)."""

import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

import httpx


@dataclass(frozen=True)
class ModelSettings:
    """Where the model is served and how it is asked. The defaults are ADR 0007's: Qwen3.5-9B on vLLM's
    OpenAI-compatible endpoint in Docker, with the model card's non-thinking sampling settings; and the method
    settings' are the best method, ADR 0010's, which every way of starting the agent runs (#213)."""

    # The endpoint's base URL; chat completions are posted to <base_url>/chat/completions.
    base_url: str = "http://127.0.0.1:8000/v1"
    # The model's name as the endpoint serves it.
    model: str = "Qwen/Qwen3.5-9B"
    # How long each call may wait on the model server to connect, or between reads, before its request gets no Card.
    # Unity waits 60 s for the sidecar, and a Help-Needed Moment takes two calls, the Observation and the judgement.
    timeout_seconds: float = 25
    # One sample per call in this milestone.
    samples: int = 1
    # Thinking off, for latency, through the chat template (a vLLM extra).
    enable_thinking: bool = False
    temperature: float = 0.7
    top_p: float = 0.8
    # A vLLM extra, as the OpenAI API has no top_k.
    top_k: int = 20
    max_tokens: int = 900
    # Whether a Help-Needed Moment asks for the Observation before the judgement; off, a moment is the judgement alone,
    # one call, so a pilot can compare with and without it on the same code.
    observe: bool = True
    # The most tokens the Observation, in free text, may answer with: above the longest answer its question drew in a
    # probe, 573 tokens, yet short enough that one that repeats itself is cut short.
    observation_max_tokens: int = 600
    # Which images a Help-Needed Moment's prompt shows the model, and to which calls (IMAGE_SETS in moment_prompt.py):
    # A to F to both calls, D-obs to the Observation's only; C, the faced Chart's front and side, is the best method's
    # (ADR 0010).
    image_set: str = "C"
    # Whether the Observation's question also asks where on the faced Chart the Marks the User's tooltip showed stand
    # among its other Marks (OBSERVE_STRUCTURE in moment_prompt.py), whatever images are shown.
    observe_structure: bool = True
    # Whether both of a Help-Needed Moment's calls are given the Pace Facts (pace_facts in moment_prompt.py), right
    # after the totals; off, they are sent the messages as before the Pace Facts.
    give_pace_facts: bool = True
    # Which few-shot examples the system message shows (EXAMPLE_SETTINGS in moment_prompt.py): current, as before
    # #176; reworded, the same tasks with other readings of the User; attended, offers about the attended Marks.
    examples: str = "attended"
    # Whether each of the agent's steps is given the Attention History, so its Finding may be about the rows it cites,
    # stating their values exactly, and the Finding is checked before it is answered (step_prompt.py, FINDING_CHECKS
    # in checks.py); off, a step is sent the messages as before row Findings and nothing checks its Finding. On by
    # default, the researcher overriding the Finding eval's rule, which failed them on unfinished runs (#214, ADR 0009).
    row_findings: bool = True

    def describe(self) -> Dict[str, Any]:
        """The settings as session.json records them."""
        return asdict(self)


@dataclass
class Reply:
    """What one chat completion came to: the first choice's content and finish reason, and the token counts; or why
    there is none."""

    content: Optional[str] = None
    finish_reason: Optional[str] = None
    usage: Optional[Dict[str, Any]] = None
    # Seconds from posting the request to its answer or failure.
    latency: float = 0
    # model_timeout or model_error when there is no answer, with why.
    failure: Optional[str] = None
    error: Optional[str] = None


# How long the health check waits on the model server; Unity waits 5 s for the health check.
PROBE_TIMEOUT_SECONDS = 2


def unreachable(settings: ModelSettings) -> Optional[str]:
    """Why the model server can't be called, naming its URL, as one sentence; None when it answers. It is asked for
    its models (GET <base_url>/models), which every OpenAI-compatible endpoint serves."""
    url = settings.base_url.rstrip("/")
    advice = " Start it, or launch with --condition none."
    try:
        with httpx.Client(timeout=PROBE_TIMEOUT_SECONDS) as client:
            answer = client.get(url + "/models")
    except httpx.HTTPError as e:
        return "The model server at " + url + " can't be reached (" + (str(e) or type(e).__name__) + ")." + advice
    if not answer.is_success:
        return "The model server at " + url + " answered HTTP " + str(answer.status_code) + " for its models." + \
            advice
    return None


def complete(settings: ModelSettings, messages: List[Dict[str, Any]], response_format: Optional[Dict[str, Any]],
             max_tokens: Optional[int] = None) -> Reply:
    """Posts one chat completion to the model server, never raising: a failed call is a Reply with its failure. With no
    `response_format` the model answers in free text; `max_tokens` is the settings' unless given."""
    body: Dict[str, Any] = {
        "model": settings.model,
        "messages": messages,
        "n": settings.samples,
        "temperature": settings.temperature,
        "top_p": settings.top_p,
        "top_k": settings.top_k,
        "max_tokens": settings.max_tokens if max_tokens is None else max_tokens,
        "chat_template_kwargs": {"enable_thinking": settings.enable_thinking},
    }
    if response_format is not None:
        body["response_format"] = response_format
    url = settings.base_url.rstrip("/") + "/chat/completions"
    started = time.perf_counter()

    def failed(failure: str, error: str) -> Reply:
        return Reply(latency=round(time.perf_counter() - started, 6), failure=failure, error=error)

    try:
        with httpx.Client(timeout=settings.timeout_seconds) as client:
            answer = client.post(url, json=body)
    except httpx.TimeoutException:
        return failed("model_timeout", "The model server at " + url + " took longer than " +
                      format(settings.timeout_seconds, "g") + " s.")
    except httpx.HTTPError as e:
        return failed("model_error", "The model server at " + url + " can't be reached (" + str(e) + ").")
    if answer.status_code != 200:
        return failed("model_error", "The model server at " + url + " answered HTTP " + str(answer.status_code) +
                      ": " + answer.text[:500])
    try:
        data = answer.json()
        choice = data["choices"][0]
        return Reply(content=choice["message"]["content"], finish_reason=choice.get("finish_reason"),
                     usage=data.get("usage"), latency=round(time.perf_counter() - started, 6))
    except (ValueError, KeyError, IndexError, TypeError):
        return failed("model_error", "The model server at " + url + " answered with no chat completion: " +
                      answer.text[:500])
