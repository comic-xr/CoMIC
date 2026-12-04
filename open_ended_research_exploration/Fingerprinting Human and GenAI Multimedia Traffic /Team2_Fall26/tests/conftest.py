import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.common.config import load_config


@pytest.fixture(scope="session")
def base_config():
    return load_config()


@pytest.fixture()
def config(base_config):
    return copy.deepcopy(base_config)
