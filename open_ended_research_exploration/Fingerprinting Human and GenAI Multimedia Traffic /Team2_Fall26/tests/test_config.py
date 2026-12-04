import copy
import json

import pytest

from src.common.config import get_profile, load_config, validate_config
from src.common.errors import ConfigError


def test_default_config_is_valid(config):
    validate_config(config)


def test_missing_file_gives_helpful_error(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.json")


def test_invalid_json_gives_helpful_error(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json")
    with pytest.raises(ConfigError, match="not valid JSON"):
        load_config(path)


def test_missing_section_is_reported(config):
    del config["e2"]
    with pytest.raises(ConfigError, match="missing section: e2"):
        validate_config(config)


def test_fractional_frame_count_is_rejected(config):
    config["e1"]["fps_values"] = [15]
    config["e1"]["duration_seconds"] = 1.01
    with pytest.raises(ConfigError, match="whole number of frames"):
        validate_config(config)


def test_unknown_content_category_is_rejected(config):
    config["e2"]["categories"].append("cartoon")
    with pytest.raises(ConfigError, match="unknown category"):
        validate_config(config)


def test_step_profile_must_change_bandwidth(config):
    for profile in config["e3"]["profiles"]:
        if profile["kind"] == "step_restriction":
            for epoch in profile["epochs"]:
                epoch["bandwidth_mbps"] = 1.0
    with pytest.raises(ConfigError, match="must change bandwidth"):
        validate_config(config)


def test_baseline_with_cap_is_rejected(config):
    get_profile(config, "baseline")["epochs"][0]["bandwidth_mbps"] = 1.0
    with pytest.raises(ConfigError, match="baseline"):
        validate_config(config)


def test_negative_bandwidth_is_rejected(config):
    config["e3"]["profiles"][1]["epochs"][0]["bandwidth_mbps"] = -1
    with pytest.raises(ConfigError):
        validate_config(config)


def test_unknown_profile_lookup(config):
    with pytest.raises(ConfigError, match="Unknown E3 profile"):
        get_profile(config, "nope")


def test_load_roundtrip(tmp_path, config):
    path = tmp_path / "c.json"
    path.write_text(json.dumps(config))
    assert load_config(path)["e1"]["fps_values"] == [10, 15, 30]


def test_dip_profile_must_start_and_end_unrestricted(config):
    profile = get_profile(config, "strong_500kbps")
    profile["epochs"][-1]["bandwidth_mbps"] = 0.5
    with pytest.raises(ConfigError, match="dip_restriction"):
        validate_config(config)


def test_dip_profile_needs_a_restricted_epoch(config):
    profile = get_profile(config, "strong_500kbps")
    for epoch in profile["epochs"]:
        epoch["bandwidth_mbps"] = None
    with pytest.raises(ConfigError, match="dip_restriction"):
        validate_config(config)


def test_batch_profile_ids_must_exist(config):
    config["e3"]["session_batch"]["profile_ids"].append("ghost")
    with pytest.raises(ConfigError, match="ghost"):
        validate_config(config)


def test_batch_without_a_baseline_profile_is_allowed(config):
    config["e3"]["session_batch"]["profile_ids"] = ["strong_500kbps"]
    validate_config(config)


def test_loss_percent_must_be_a_percentage(config):
    get_profile(config, "c4_loss_3pct")["epochs"][1]["loss_percent"] = 150
    with pytest.raises(ConfigError, match="loss_percent"):
        validate_config(config)


def test_loss_profile_must_end_unrestricted(config):
    get_profile(config, "c4_loss_3pct")["epochs"][-1]["loss_percent"] = 3
    with pytest.raises(ConfigError, match="dip_restriction"):
        validate_config(config)


def test_get_batch_returns_session_batch(config):
    from src.common.config import get_batch

    batch = get_batch(config)
    assert batch["sessions_per_profile"] == 2
    assert batch["warmup_seconds"] == 30
