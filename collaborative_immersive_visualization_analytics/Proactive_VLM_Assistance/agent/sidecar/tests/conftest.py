import dataclasses
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sidecar.app import create_app
from sidecar.model import ModelSettings

from .fake_model import FakeModelServer

# The golden moment requests the C# EditMode tests write (WriteMomentRequestsTests), for the same reason.
GOLDEN_MOMENTS = Path(__file__).resolve().parents[3] / "tests" / "contract" / "moments"


def golden_moment(name: str):
    """The golden moment request in `name`.json."""
    return json.loads((GOLDEN_MOMENTS / (name + ".json")).read_text(encoding="utf-8"))


def golden_moments():
    """Each golden moment request file, by name, with its request."""
    files = sorted(GOLDEN_MOMENTS.glob("*.json"))
    assert files, "no golden moment requests in " + str(GOLDEN_MOMENTS)
    return [pytest.param(json.loads(f.read_text(encoding="utf-8")), id=f.stem) for f in files]


# The golden steps the C# EditMode tests write (RunTheAgentsStepsTests), for the same reason.
GOLDEN_STEPS = Path(__file__).resolve().parents[3] / "tests" / "contract" / "steps"


def golden_step(name: str):
    """The golden step in `name`.json."""
    return json.loads((GOLDEN_STEPS / (name + ".json")).read_text(encoding="utf-8"))


def golden_steps():
    """Each golden step file, by name, with its step."""
    files = sorted(GOLDEN_STEPS.glob("*.json"))
    assert files, "no golden steps in " + str(GOLDEN_STEPS)
    return [pytest.param(json.loads(f.read_text(encoding="utf-8")), id=f.stem) for f in files]


def triggers_jsonl(session_folder: Path):
    """Each line of the session's triggers.jsonl, read back."""
    text = (session_folder / "triggers.jsonl").read_text(encoding="utf-8")
    assert text.endswith("\n"), "the last line isn't finished"
    return [json.loads(line) for line in text.splitlines()]


def moment_prompt_sent(fake_model: FakeModelServer):
    """The messages both of one moment's calls were sent, as `[system, user]`: under an image set both calls see, A
    to F, the Observation's and the judgement's are the same, but for the last part of the User's message, the
    Observation's question in the first and the Observation in the second, which this leaves out."""
    observing, judging = (request["messages"] for request in fake_model.requests)
    assert observing[0] == judging[0]
    assert observing[1]["content"][:-1] == judging[1]["content"][:-1]
    return [observing[0], dict(observing[1], content=observing[1]["content"][:-1])]


# The method settings, each moved to a value other than its default before #206, in two directions, so a setting an
# eval leaves to ModelSettings's defaults differs from what it measured under one of them, whatever it measured (#207).
MOVED_METHODS = [
    dict(image_set="C", examples="attended", give_pace_facts=True, observe=False, observe_structure=True,
         row_findings=True),
    dict(image_set="A", examples="reworded", give_pace_facts=False, observe=True, observe_structure=False,
         row_findings=False),
]


# The method settings as the sidecar's defaults were before #206: image set D, the current examples, and every part off
# but the Observation. The tests of the prompts are written against them, each turning on the part it tests, so making
# the sidecar's defaults the best method (#213) changes nothing they test.
BEFORE_206 = dict(image_set="D", examples="current", give_pace_facts=False, observe_structure=False, row_findings=False)


@pytest.fixture(params=MOVED_METHODS, ids=["moved-on", "moved-off"])
def moved_defaults(request, monkeypatch):
    """ModelSettings's defaults with the method settings moved to MOVED_METHODS', for as long as the test runs."""
    names = [f.name for f in dataclasses.fields(ModelSettings)]
    defaults = dict(zip(names, ModelSettings.__init__.__defaults__), **request.param)
    monkeypatch.setattr(ModelSettings.__init__, "__defaults__", tuple(defaults[name] for name in names))
    assert ModelSettings().image_set == request.param["image_set"]


@pytest.fixture
def session_folder(tmp_path):
    folder = tmp_path / "2026-10-23T20-46-05Z_Iris"
    folder.mkdir()
    return folder


@pytest.fixture(scope="session")
def model_server():
    server = FakeModelServer().start()
    yield server
    server.stop()


@pytest.fixture
def fake_model(model_server):
    """The fake model server, with nothing scripted and no requests yet."""
    model_server.script()
    return model_server


def begin_proactive(session_folder: Path, fake_model: FakeModelServer, timeout_seconds: float = 5,
                    observe: bool = True, **settings) -> TestClient:
    """A sidecar calling the fake model, that has had the health check for a `proactive` session in `session_folder`,
    asking for the Observation at each moment unless `observe` is False, with BEFORE_206's method but for any other
    model `settings` given."""
    client = TestClient(create_app(ModelSettings(**dict(BEFORE_206, base_url=fake_model.url, model="fake/vlm",
                                                        timeout_seconds=timeout_seconds, observe=observe,
                                                        **settings))))
    response = client.post("/health", json={"session_folder": str(session_folder), "condition": "proactive"})
    assert response.status_code == 200, response.text
    return client
