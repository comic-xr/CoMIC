"""The health check, which Unity makes as a Space opens under `proactive`, giving the session, and which answers with
the model the session will call, for Unity to record in session.json. The sidecar answers under no other condition."""

import pytest
from fastapi.testclient import TestClient

from sidecar.app import create_app
from sidecar.model import ModelSettings


def test_health_under_proactive_answers_with_the_model_and_its_settings(fake_model):
    settings = ModelSettings(base_url=fake_model.url, model="fake/vlm", timeout_seconds=12,
                             temperature=0.5, top_p=0.9, top_k=40, max_tokens=500, observe=False,
                             observe_structure=True, give_pace_facts=True, examples="reworded", row_findings=True)
    client = TestClient(create_app(settings))

    response = client.post("/health", json={"session_folder": "C:/Recordings/s", "condition": "proactive"})

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "session_folder": "C:/Recordings/s", "condition": "proactive",
                               "model": {"base_url": fake_model.url, "model": "fake/vlm", "timeout_seconds": 12,
                                         "samples": 1, "enable_thinking": False, "temperature": 0.5, "top_p": 0.9,
                                         "top_k": 40, "max_tokens": 500, "observe": False,
                                         "observation_max_tokens": 600, "image_set": "C",
                                         "observe_structure": True, "give_pace_facts": True,
                                         "examples": "reworded", "row_findings": True}}


def test_health_refuses_the_session_naming_the_model_url_when_the_model_server_cant_be_reached(tmp_path):
    # Nothing listens on the discard port.
    client = TestClient(create_app(ModelSettings(base_url="http://127.0.0.1:9/v1", model="fake/vlm")))

    response = client.post("/health", json={"session_folder": str(tmp_path), "condition": "proactive"})

    assert response.status_code == 503
    error = response.json()["error"]
    assert error.startswith("The model server at http://127.0.0.1:9/v1 can't be reached (")
    assert error.endswith("). Start it, or launch with --condition none.")
    # No session was started, so a moment is refused and nothing is written.
    assert client.post("/moment", json={}).status_code == 409
    assert list(tmp_path.iterdir()) == []


def test_health_refuses_the_session_when_the_model_server_answers_with_an_error(tmp_path, fake_model):
    fake_model.models_status = 500
    client = TestClient(create_app(ModelSettings(base_url=fake_model.url, model="fake/vlm")))

    response = client.post("/health", json={"session_folder": str(tmp_path), "condition": "proactive"})

    assert response.status_code == 503
    assert response.json()["error"].startswith("The model server at " + fake_model.url + " answered HTTP 500")


def test_by_default_the_model_is_qwen3_5_9b_on_vllms_openai_compatible_endpoint_with_thinking_off_and_the_best_method():
    model = ModelSettings().describe()

    # ADR 0007, and the model card's non-thinking sampling defaults; each of a moment's two calls, the Observation
    # and the judgement, may wait 25 s, so both answer inside the Space's 60 s. The method is ADR 0010's best (#213).
    assert model == {"base_url": "http://127.0.0.1:8000/v1", "model": "Qwen/Qwen3.5-9B", "timeout_seconds": 25,
                     "samples": 1, "enable_thinking": False, "temperature": 0.7, "top_p": 0.8, "top_k": 20,
                     "max_tokens": 900, "observe": True, "observation_max_tokens": 600, "image_set": "C",
                     "observe_structure": True, "give_pace_facts": True, "examples": "attended",
                     "row_findings": True}


# `template` and `linker` were the old design's, tagged `pre-proactive`; `none` posts nothing.
@pytest.mark.parametrize("condition", ["template", "linker", "none"])
def test_health_refuses_a_condition_it_cannot_answer_under_saying_which_it_can_and_starts_no_session(
        tmp_path, condition):
    # Even with no model server to reach.
    client = TestClient(create_app(ModelSettings(base_url="http://127.0.0.1:9/v1")))

    response = client.post("/health", json={"session_folder": str(tmp_path), "condition": condition})

    assert response.status_code == 422
    assert response.json() == {
        "error": "The sidecar can't answer under --condition \"" + condition + "\", only under proactive."}
    assert client.post("/moment", json={}).status_code == 409
    assert list(tmp_path.iterdir()) == []
