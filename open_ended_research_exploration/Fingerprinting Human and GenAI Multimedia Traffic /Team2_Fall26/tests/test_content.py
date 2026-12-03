import json

import numpy as np
import pytest

from src.common.errors import ProjectError
from src.content.generator import generate_content_set
from src.content.scenes import build_scene
from src.calibration.generator import import_cv2


@pytest.fixture(scope="module")
def generated(tmp_path_factory, base_config):
    folder = tmp_path_factory.mktemp("e2")
    results, index = generate_content_set(base_config, output_dir=folder, resolution=[320, 180], fps=10, duration_seconds=2)
    return results, index


def test_manifest_fields_for_each_category(generated):
    results, _ = generated
    assert [m["content_category"] for _, m in results] == ["low_motion", "high_motion", "screen_content"]
    run_ids = set()
    for path, manifest in results:
        for key in ("run_id", "created_utc", "resolution", "fps", "duration_seconds", "video_file", "seed", "reproduce_command", "video_sha256"):
            assert key in manifest
        assert manifest["resolution"] == [320, 180]
        assert manifest["frame_count"] == 20
        assert json.loads(path.read_text())["run_id"] == manifest["run_id"]
        run_ids.add(manifest["run_id"])
    assert len(run_ids) == 3


def test_index_lists_all_clips(generated):
    _, index = generated
    data = json.loads(index.read_text())
    assert len(data["clips"]) == 3


def test_low_motion_has_far_less_source_change(generated):
    results, _ = generated
    diff = {m["content_category"]: m["source_mean_abs_frame_difference"] for _, m in results}
    assert diff["low_motion"] * 10 < diff["screen_content"]
    assert diff["low_motion"] * 10 < diff["high_motion"]


def test_scene_is_deterministic_for_seed():
    cv2 = import_cv2()
    first = build_scene(cv2, "high_motion", 320, 180, 10, 7).render(5)
    second = build_scene(cv2, "high_motion", 320, 180, 10, 7).render(5)
    other = build_scene(cv2, "high_motion", 320, 180, 10, 8).render(5)
    assert np.array_equal(first, second)
    assert not np.array_equal(first, other)


def test_unknown_category_rejected():
    with pytest.raises(ProjectError, match="Unknown content category"):
        build_scene(import_cv2(), "cartoon", 320, 180, 10, 1)


def test_content_package_does_not_import_network_code():
    import pathlib

    for path in pathlib.Path("src/content").glob("*.py"):
        assert "src.network" not in path.read_text()
