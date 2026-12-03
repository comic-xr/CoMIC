"""Starts the sidecar: `python -m agent.sidecar [--port 8765] [model flags]` from the repo root.

It listens on 127.0.0.1 only, so nothing off this PC can reach it (ADR 0007). In its container (compose.yaml) it
listens on 0.0.0.0, which Docker publishes on 127.0.0.1 only, and finds session folders in the recordings folder
mounted there. Unity posts to it at `--sidecar http://127.0.0.1:<port>`, by default the port here. Under `proactive`
it calls the model the model flags name, by default Qwen3.5-9B on vLLM's OpenAI-compatible endpoint (ADR 0007)."""

import argparse
from typing import List, Optional

import uvicorn

from .app import create_app
from .model import ModelSettings
from .moment_prompt import EXAMPLE_SETTINGS, IMAGE_SETS
from .recordings import RecordingsMount

HOST = "127.0.0.1"
DEFAULT_PORT = 8765


def server(port: int, model: ModelSettings = ModelSettings(), host: str = HOST,
           recordings: Optional[RecordingsMount] = None) -> uvicorn.Server:
    """The sidecar's server on `host` at `port`, calling `model` under `proactive` and finding session folders through
    `recordings`, not yet running."""
    return uvicorn.Server(uvicorn.Config(create_app(model, recordings), host=host, port=port, log_level="info"))


def parser() -> argparse.ArgumentParser:
    default = ModelSettings()
    parse = argparse.ArgumentParser(prog="python -m agent.sidecar", description=__doc__.splitlines()[0])
    parse.add_argument("--port", type=int, default=DEFAULT_PORT,
                       help="the port to listen on (default %(default)s)")
    parse.add_argument("--host", default=HOST,
                       help="the interface to listen on (default %(default)s); 0.0.0.0 only in a container, which "
                            "Docker publishes on 127.0.0.1")
    mount = parse.add_argument_group("in a container, the recordings folder, given together")
    mount.add_argument("--recordings-host", help="the folder on the PC, as Unity names its session folders")
    mount.add_argument("--recordings-container", help="where the container has it mounted")
    model = parse.add_argument_group("the model, called under proactive through an OpenAI-compatible endpoint")
    model.add_argument("--model-url", default=default.base_url,
                       help="the endpoint's base URL, before /chat/completions (default %(default)s)")
    model.add_argument("--model", default=default.model,
                       help="the model's name as the endpoint serves it (default %(default)s)")
    model.add_argument("--model-timeout", type=float, default=default.timeout_seconds,
                       help="seconds each call may wait on the endpoint before its request gets no answer; a "
                            "Help-Needed Moment makes two (default %(default)s)")
    model.add_argument("--temperature", type=float, default=default.temperature, help="(default %(default)s)")
    model.add_argument("--top-p", type=float, default=default.top_p, help="(default %(default)s)")
    model.add_argument("--top-k", type=int, default=default.top_k, help="(default %(default)s)")
    model.add_argument("--max-tokens", type=int, default=default.max_tokens, help="(default %(default)s)")
    model.add_argument("--image-set", choices=sorted(IMAGE_SETS), default=default.image_set,
                       help="which images a Help-Needed Moment's prompt shows the model (default %(default)s)")
    model.add_argument("--no-observation", dest="observe", action="store_false",
                       help="judge a Help-Needed Moment in one call, without first asking the model for the "
                            "Observation of what the User did (asked for by default)")
    model.add_argument("--observe-structure", action=argparse.BooleanOptionalAction, default=default.observe_structure,
                       help="have the Observation also say where on the faced Chart the Marks the User's tooltip "
                            "showed stand among its other Marks (default %(default)s)")
    model.add_argument("--give-pace-facts", action=argparse.BooleanOptionalAction, default=default.give_pace_facts,
                       help="give both of a Help-Needed Moment's calls the Pace Facts, how the User has read in the "
                            "current Chart Visit (default %(default)s)")
    model.add_argument("--examples", choices=EXAMPLE_SETTINGS, default=default.examples,
                       help="which few-shot examples the system message shows: current, as before #176; reworded, "
                            "the same tasks with other readings of the User; attended, offers about the Marks the "
                            "User attended (default %(default)s)")
    model.add_argument("--row-findings", action=argparse.BooleanOptionalAction, default=default.row_findings,
                       help="give each of the agent's steps the Attention History, so its Finding may be about the "
                            "rows it cites, with their exact values, and check the Finding (default %(default)s)")
    return parse


def model_settings(args: List[str]) -> ModelSettings:
    """The model the command line `args` name, with ADR 0007's defaults for what they leave out."""
    parsed = parser().parse_args(args)
    return ModelSettings(base_url=parsed.model_url, model=parsed.model, timeout_seconds=parsed.model_timeout,
                         temperature=parsed.temperature, top_p=parsed.top_p, top_k=parsed.top_k,
                         max_tokens=parsed.max_tokens, observe=parsed.observe, image_set=parsed.image_set,
                         observe_structure=parsed.observe_structure, give_pace_facts=parsed.give_pace_facts,
                         examples=parsed.examples, row_findings=parsed.row_findings)


def recordings_mount(args: List[str]) -> Optional[RecordingsMount]:
    """The recordings folder the command line `args` say is mounted, or None when they name none."""
    parse = parser()
    parsed = parse.parse_args(args)
    if (parsed.recordings_host is None) != (parsed.recordings_container is None):
        parse.error("--recordings-host and --recordings-container go together")
    if parsed.recordings_host is None:
        return None
    return RecordingsMount(parsed.recordings_host, parsed.recordings_container)


def main(args: Optional[List[str]] = None) -> None:
    parsed = parser().parse_args(args)
    server(parsed.port, model_settings(args), parsed.host, recordings_mount(args)).run()


if __name__ == "__main__":
    main()
