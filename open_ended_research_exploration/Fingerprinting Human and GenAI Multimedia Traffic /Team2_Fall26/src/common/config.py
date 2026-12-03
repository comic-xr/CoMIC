import json
from pathlib import Path

from src.common.errors import ConfigError
from src.common.fsutil import project_root

KNOWN_CONTENT_CATEGORIES = ("low_motion", "high_motion", "screen_content")
E3_CONTENT_CATEGORIES = ("moving_video", "low_motion", "high_motion")
PROFILE_KINDS = ("baseline", "steady_restriction", "step_restriction", "dip_restriction")


def default_config_path():
    return project_root() / "config" / "experiments.json"


def load_config(path=None):
    path = Path(path) if path else default_config_path()
    if not path.is_file():
        raise ConfigError("Configuration file not found: {}".format(path))
    try:
        with open(path, "r", encoding="utf-8") as handle:
            config = json.load(handle)
    except json.JSONDecodeError as error:
        raise ConfigError("Configuration file is not valid JSON: {} ({})".format(path, error))
    validate_config(config)
    return config


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_resolution(value, label, problems, min_width=1, min_height=1):
    if (
        not isinstance(value, list)
        or len(value) != 2
        or not all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in value)
    ):
        problems.append("{} must be [width, height] with positive integers".format(label))
        return
    if value[0] < min_width or value[1] < min_height:
        problems.append("{} must be at least {}x{}".format(label, min_width, min_height))


def _check_positive(section, key, label, problems):
    value = section.get(key)
    if not _is_number(value) or value <= 0:
        problems.append("{}.{} must be a positive number".format(label, key))
        return None
    return value


def _check_integral_frames(fps, duration, label, problems):
    if fps is None or duration is None:
        return
    frames = fps * duration
    if abs(frames - round(frames)) > 1e-6:
        problems.append("{}: fps * duration_seconds must be a whole number of frames".format(label))


def validate_profile(profile, problems):
    label = "e3.profiles[{}]".format(profile.get("id", "?"))
    if not isinstance(profile.get("id"), str) or not profile["id"]:
        problems.append("{}: id must be a non-empty string".format(label))
    kind = profile.get("kind")
    if kind not in PROFILE_KINDS:
        problems.append("{}: kind must be one of {}".format(label, ", ".join(PROFILE_KINDS)))
    epochs = profile.get("epochs")
    if not isinstance(epochs, list) or not epochs:
        problems.append("{}: epochs must be a non-empty list".format(label))
        return
    for index, epoch in enumerate(epochs):
        duration = epoch.get("duration_seconds") if isinstance(epoch, dict) else None
        if not _is_number(duration) or duration <= 0:
            problems.append("{}: epoch {} duration_seconds must be positive".format(label, index))
        bandwidth = epoch.get("bandwidth_mbps") if isinstance(epoch, dict) else None
        if bandwidth is not None and (not _is_number(bandwidth) or bandwidth <= 0):
            problems.append("{}: epoch {} bandwidth_mbps must be null or positive".format(label, index))
        loss = epoch.get("loss_percent") if isinstance(epoch, dict) else None
        if loss is not None and (not _is_number(loss) or loss <= 0 or loss > 100):
            problems.append("{}: epoch {} loss_percent must be null or in (0, 100]".format(label, index))
    bandwidths = [e.get("bandwidth_mbps") for e in epochs if isinstance(e, dict)]
    losses = [e.get("loss_percent") for e in epochs if isinstance(e, dict)]
    restricted = [b is not None or l is not None for b, l in zip(bandwidths, losses)]
    if kind == "baseline" and any(restricted):
        problems.append("{}: baseline epochs must have bandwidth_mbps and loss_percent null".format(label))
    if kind in ("steady_restriction", "step_restriction") and any(l is not None for l in losses):
        problems.append("{}: loss_percent is only supported in dip_restriction profiles".format(label))
    if kind == "steady_restriction" and (len(epochs) != 1 or bandwidths[0] is None):
        problems.append("{}: steady_restriction needs exactly one epoch with a bandwidth".format(label))
    if kind == "step_restriction":
        if len(epochs) < 2 or any(b is None for b in bandwidths):
            problems.append("{}: step_restriction needs two or more epochs, all with a bandwidth".format(label))
        elif len(set(bandwidths)) < 2:
            problems.append("{}: step_restriction epochs must change bandwidth".format(label))
    if kind == "dip_restriction":
        if len(epochs) < 3 or restricted[0] or restricted[-1]:
            problems.append("{}: dip_restriction must start and end with an unrestricted epoch (bandwidth_mbps and loss_percent null)".format(label))
        if not any(restricted):
            problems.append("{}: dip_restriction needs at least one restricted epoch (a bandwidth_mbps or a loss_percent)".format(label))


def validate_batch(batch, profiles, problems):
    if not isinstance(batch, dict):
        problems.append("e3.session_batch must be an object")
        return
    if not isinstance(batch.get("name"), str) or not batch["name"]:
        problems.append("e3.session_batch.name must be a non-empty string")
    per = batch.get("sessions_per_profile")
    if not isinstance(per, int) or isinstance(per, bool) or per <= 0:
        problems.append("e3.session_batch.sessions_per_profile must be a positive integer")
    warmup = batch.get("warmup_seconds")
    if not _is_number(warmup) or warmup < 0:
        problems.append("e3.session_batch.warmup_seconds must be zero or positive")
    ids = batch.get("profile_ids")
    if not isinstance(ids, list) or not ids:
        problems.append("e3.session_batch.profile_ids must be a non-empty list")
        return
    known = {p.get("id"): p for p in profiles if isinstance(p, dict)}
    for profile_id in ids:
        if profile_id not in known:
            problems.append("e3.session_batch.profile_ids refers to unknown profile '{}'".format(profile_id))
    if len(ids) != len(set(ids)):
        problems.append("e3.session_batch.profile_ids must be unique")


def validate_recovery(recovery, problems):
    if not isinstance(recovery, dict):
        problems.append("e3.recovery must be an object")
        return
    _check_positive(recovery, "stable_window_seconds", "e3.recovery", problems)
    fraction = recovery.get("recovery_fraction")
    if not _is_number(fraction) or not 0 < fraction <= 1:
        problems.append("e3.recovery.recovery_fraction must be in (0, 1]")
    sustain = recovery.get("sustain_windows")
    if not isinstance(sustain, int) or isinstance(sustain, bool) or sustain <= 0:
        problems.append("e3.recovery.sustain_windows must be a positive integer")


def validate_config(config):
    problems = []
    if not isinstance(config, dict):
        raise ConfigError("Invalid configuration: top level must be an object")
    for section in ("paths", "e1", "e2", "e3"):
        if not isinstance(config.get(section), dict):
            problems.append("missing section: {}".format(section))
    if problems:
        raise ConfigError("Invalid configuration:\n - " + "\n - ".join(problems))

    for key in ("generated", "captures", "results", "reports"):
        if not isinstance(config["paths"].get(key), str) or not config["paths"][key]:
            problems.append("paths.{} must be a non-empty string".format(key))

    e1 = config["e1"]
    fps_values = e1.get("fps_values")
    duration = _check_positive(e1, "duration_seconds", "e1", problems)
    if not isinstance(fps_values, list) or not fps_values:
        problems.append("e1.fps_values must be a non-empty list")
    else:
        for fps in fps_values:
            if not _is_number(fps) or fps <= 0 or fps > 120:
                problems.append("e1.fps_values entries must be numbers in (0, 120]")
            else:
                _check_integral_frames(fps, duration, "e1 fps={}".format(fps), problems)
    _check_resolution(e1.get("resolution"), "e1.resolution", problems, 520, 200)
    flash_interval = _check_positive(e1, "flash_interval_seconds", "e1", problems)
    flash_duration = _check_positive(e1, "flash_duration_seconds", "e1", problems)
    chirp_interval = _check_positive(e1, "chirp_interval_seconds", "e1", problems)
    chirp_duration = _check_positive(e1, "chirp_duration_seconds", "e1", problems)
    for key in (
        "chirp_start_hz",
        "chirp_end_hz",
        "audio_sample_rate",
        "timestamp_tolerance_ms",
        "container_interval_tolerance_ms",
        "marker_interval_tolerance_ms",
        "audio_onset_tolerance_ms",
    ):
        _check_positive(e1, key, "e1", problems)
    if flash_interval and flash_duration and flash_duration >= flash_interval:
        problems.append("e1.flash_duration_seconds must be shorter than flash_interval_seconds")
    if chirp_interval and chirp_duration and chirp_duration >= chirp_interval:
        problems.append("e1.chirp_duration_seconds must be shorter than chirp_interval_seconds")
    rate = e1.get("audio_sample_rate")
    if _is_number(rate):
        for key in ("chirp_start_hz", "chirp_end_hz"):
            if _is_number(e1.get(key)) and e1[key] >= rate / 2:
                problems.append("e1.{} must be below half of audio_sample_rate".format(key))

    e2 = config["e2"]
    categories = e2.get("categories")
    if not isinstance(categories, list) or not categories:
        problems.append("e2.categories must be a non-empty list")
    else:
        for category in categories:
            if category not in KNOWN_CONTENT_CATEGORIES:
                problems.append("e2.categories contains unknown category: {}".format(category))
    _check_resolution(e2.get("resolution"), "e2.resolution", problems, 160, 120)
    e2_fps = _check_positive(e2, "fps", "e2", problems)
    e2_duration = _check_positive(e2, "duration_seconds", "e2", problems)
    _check_integral_frames(e2_fps, e2_duration, "e2", problems)
    if not isinstance(e2.get("seed"), int):
        problems.append("e2.seed must be an integer")

    e3 = config["e3"]
    _check_positive(e3, "window_seconds", "e3", problems)
    clip_categories = e3.get("clip_categories")
    if not isinstance(clip_categories, list) or not clip_categories:
        problems.append("e3.clip_categories must be a non-empty list")
    else:
        for category in clip_categories:
            if category not in E3_CONTENT_CATEGORIES:
                problems.append("e3.clip_categories must be one of {}, got {}".format(", ".join(E3_CONTENT_CATEGORIES), category))
    if not isinstance(e3.get("pf_anchor"), str) or not e3["pf_anchor"]:
        problems.append("e3.pf_anchor must be a non-empty string")
    pipe = e3.get("dummynet_pipe_number")
    if not isinstance(pipe, int) or pipe <= 0:
        problems.append("e3.dummynet_pipe_number must be a positive integer")
    profiles = e3.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        problems.append("e3.profiles must be a non-empty list")
    else:
        ids = [p.get("id") for p in profiles if isinstance(p, dict)]
        if len(ids) != len(set(ids)):
            problems.append("e3.profiles ids must be unique")
        for profile in profiles:
            if not isinstance(profile, dict):
                problems.append("e3.profiles entries must be objects")
            else:
                validate_profile(profile, problems)
        if not any(isinstance(p, dict) and p.get("kind") == "baseline" for p in profiles):
            problems.append("e3.profiles must include a baseline profile")
        validate_batch(e3.get("session_batch"), profiles, problems)
    validate_recovery(e3.get("recovery"), problems)

    if problems:
        raise ConfigError("Invalid configuration:\n - " + "\n - ".join(problems))
    return config


def resolve_path(config, key):
    return project_root() / config["paths"][key]


def get_profile(config, profile_id):
    for profile in config["e3"]["profiles"]:
        if profile["id"] == profile_id:
            return profile
    known = ", ".join(p["id"] for p in config["e3"]["profiles"])
    raise ConfigError("Unknown E3 profile '{}'. Known profiles: {}".format(profile_id, known))


def get_batch(config):
    return config["e3"]["session_batch"]
