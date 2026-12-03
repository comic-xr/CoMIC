"""Finding session folders in a container (compose.yaml): Unity names each as a Windows path, and the sidecar reads and
writes it in the one recordings folder mounted there, or refuses the session when it isn't in that folder."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sidecar.app import create_app
from sidecar.model import ModelSettings
from sidecar.recordings import RecordingsMount

HOST = r"C:\Users\Owner\Proactive-VLM\Recordings"
MOUNT = RecordingsMount(HOST, "/recordings")


def test_a_session_folder_in_the_recordings_folder_is_found_under_the_mount():
    assert MOUNT.session_folder(HOST + r"\2026-10-23T20-46-05Z_Iris") == Path("/recordings/2026-10-23T20-46-05Z_Iris")


def test_a_session_folder_is_found_whatever_its_slashes_and_case_as_windows_reads_them():
    given = "c:/users/owner/proactive-vlm/recordings/test-runs/s"

    assert MOUNT.session_folder(given) == Path("/recordings/test-runs/s")


@pytest.mark.parametrize("given", [r"D:\Study\Sessions\s", r"C:\Users\Owner\Proactive-VLM\Recordings-old\s",
                                   HOST + r"\..\elsewhere"])
def test_a_session_folder_outside_the_recordings_folder_isnt_found(given):
    assert MOUNT.session_folder(given) is None


def test_the_health_check_starts_the_session_in_the_folder_under_the_mount(tmp_path, fake_model):
    client = TestClient(create_app(ModelSettings(base_url=fake_model.url, model="fake/vlm"),
                                   RecordingsMount(HOST, str(tmp_path))))
    (tmp_path / "s").mkdir()

    response = client.post("/health", json={"session_folder": HOST + r"\s", "condition": "proactive"})

    # Unity is answered with the folder it gave.
    assert response.status_code == 200
    assert response.json()["session_folder"] == HOST + r"\s"
    # A request not in its form is still written, in the folder as the container sees it.
    assert client.post("/moment", json={}).status_code == 422
    assert (tmp_path / "s" / "triggers.jsonl").exists()


def test_the_health_check_refuses_a_session_outside_the_recordings_folder_saying_how_to_mount_it(tmp_path):
    # Refused before the model server is asked, as nothing listens on the discard port.
    client = TestClient(create_app(ModelSettings(base_url="http://127.0.0.1:9/v1"), RecordingsMount(HOST, str(tmp_path))))

    response = client.post("/health", json={"session_folder": r"D:\Study\Sessions\s", "condition": "proactive"})

    assert response.status_code == 503
    assert response.json() == {"error": r"The session folder D:\Study\Sessions\s isn't in " + HOST + ", the "
                                        "recordings folder the sidecar's container has mounted. Set RECORDINGS in "
                                        ".env to the folder it's in, and run docker compose up again."}
    assert client.post("/moment", json={}).status_code == 409
    assert list(tmp_path.iterdir()) == []
