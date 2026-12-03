import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from src.common.errors import ProjectError


def project_root():
    return Path(__file__).resolve().parents[2]


def utc_now():
    return datetime.now(timezone.utc)


def utc_iso(moment=None):
    moment = moment or utc_now()
    return moment.isoformat(timespec="milliseconds")


def new_run_id(prefix):
    stamp = utc_now().strftime("%Y%m%dT%H%M%SZ")
    return "{}-{}-{}".format(prefix, stamp, uuid.uuid4().hex[:8])


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=False)
        handle.write("\n")
    return path


def read_json(path):
    path = Path(path)
    if not path.is_file():
        raise ProjectError("File not found: {}".format(path))
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except json.JSONDecodeError as error:
        raise ProjectError("File is not valid JSON: {} ({})".format(path, error))


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def relative_to_root(path):
    path = Path(path).resolve()
    try:
        return str(path.relative_to(project_root()))
    except ValueError:
        return str(path)
