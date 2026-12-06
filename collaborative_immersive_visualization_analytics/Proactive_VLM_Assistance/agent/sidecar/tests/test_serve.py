"""Running the sidecar: on 127.0.0.1 only, so nothing off the PC can reach it (ADR 0007)."""

import dataclasses
import socket
import threading
import time

import httpx

import pytest

from sidecar.__main__ import DEFAULT_PORT, model_settings, parser, recordings_mount, server
from sidecar.model import ModelSettings
from sidecar.moment_prompt import DIAGNOSTIC_SETTINGS
from sidecar.recordings import RecordingsMount


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_the_default_port_is_the_one_unity_posts_to_by_default():
    assert DEFAULT_PORT == 8765


def test_the_model_and_its_settings_come_from_the_command_line():
    settings = model_settings(["--model-url", "http://127.0.0.1:8080/v1", "--model", "google/gemma-4-e4b-it",
                               "--model-timeout", "45", "--temperature", "1", "--top-p", "0.95", "--top-k", "64",
                               "--max-tokens", "1200", "--image-set", "F"])

    assert settings == ModelSettings(base_url="http://127.0.0.1:8080/v1", model="google/gemma-4-e4b-it",
                                     timeout_seconds=45, temperature=1, top_p=0.95, top_k=64, max_tokens=1200, image_set="F")


def test_the_observation_only_image_set_d_obs_can_be_chosen_on_the_command_line():
    assert model_settings(["--image-set", "D-obs"]) == ModelSettings(image_set="D-obs")


@pytest.mark.parametrize("image_set", ["G", "d", "", "d-obs", "A-obs"])
def test_an_image_set_there_isnt_is_refused(image_set):
    with pytest.raises(SystemExit):
        model_settings(["--image-set", image_set])


def test_with_no_model_flags_the_model_is_adr_0007s():
    assert model_settings([]) == ModelSettings()


# The best method, ADR 0010's: image set C, the attended examples, the Pace Facts, the Observation and its structure
# question, and row Findings, on at the researcher's word though the Finding eval failed them (#200, #213, #214). Written out here, not read from ModelSettings, so a drift between the
# sidecar's defaults and the ADR fails.
BEST_METHOD = dict(image_set="C", examples="attended", give_pace_facts=True, observe=True, observe_structure=True,
                   row_findings=True)


def test_with_no_method_flags_the_sidecar_runs_the_best_method_as_compose_starts_it():
    for name, value in BEST_METHOD.items():
        assert getattr(ModelSettings(), name) == value, name
        assert getattr(model_settings([]), name) == value, name


@pytest.mark.parametrize("flag, name, value", [
    ("--no-observation", "observe", False),
    ("--no-observe-structure", "observe_structure", False),
    ("--observe-structure", "observe_structure", True),
    ("--no-give-pace-facts", "give_pace_facts", False),
    ("--give-pace-facts", "give_pace_facts", True),
    ("--no-row-findings", "row_findings", False),
    ("--row-findings", "row_findings", True),
])
def test_each_on_or_off_flag_still_turns_its_part_off_or_on(flag, name, value):
    assert model_settings([flag]) == dataclasses.replace(ModelSettings(), **{name: value})


@pytest.mark.parametrize("examples", ["current", "reworded", "attended"])
def test_the_examples_setting_comes_from_the_command_line(examples):
    assert model_settings(["--examples", examples]) == ModelSettings(examples=examples)


@pytest.mark.parametrize("examples", ["Current", "", "new", "reworded,attended", *DIAGNOSTIC_SETTINGS])
def test_an_examples_setting_there_isnt_stops_the_sidecar(examples):
    with pytest.raises(SystemExit):
        model_settings(["--examples", examples])


def test_by_default_each_model_call_may_wait_25_s_so_a_moments_two_calls_answer_inside_the_spaces_60_s():
    assert parser().parse_args([]).model_timeout == 25
    assert model_settings([]).timeout_seconds == 25


def test_it_listens_on_127_0_0_1_unless_given_another_host_as_in_its_container():
    assert parser().parse_args([]).host == "127.0.0.1"
    assert parser().parse_args(["--host", "0.0.0.0"]).host == "0.0.0.0"


def test_the_recordings_folder_mounted_comes_from_the_command_line_and_with_none_session_folders_are_unity_s():
    assert recordings_mount(["--recordings-host", r"C:\Recordings", "--recordings-container", "/recordings"]) == \
        RecordingsMount(r"C:\Recordings", "/recordings")
    assert recordings_mount([]) is None


@pytest.mark.parametrize("args", [["--recordings-host", r"C:\Recordings"], ["--recordings-container", "/recordings"]])
def test_the_recordings_folder_and_its_mount_are_given_together(args):
    with pytest.raises(SystemExit):
        recordings_mount(args)


def test_the_sidecar_listens_on_127_0_0_1_only_and_answers_there(tmp_path, fake_model):
    port = free_port()
    running = server(port, ModelSettings(base_url=fake_model.url, model="fake/vlm"))
    thread = threading.Thread(target=running.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if running.started:
                break
            time.sleep(0.05)

        response = httpx.post("http://127.0.0.1:" + str(port) + "/health",
                              json={"session_folder": str(tmp_path), "condition": "proactive"})

        assert response.status_code == 200
        assert running.config.host == "127.0.0.1"
    finally:
        running.should_exit = True
        thread.join(5)
