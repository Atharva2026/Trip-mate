import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# Tests never touch the network, an LLM or a remote database.
os.environ["DATABASE_URL"] = ""
os.environ["TRIPMATE_LLM"] = "off"
os.environ["TRIPMATE_OFFLINE"] = "1"
for k in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING"):
    os.environ[k] = "false"
os.environ["TRIPMATE_DB_PATH"] = str(ROOT / ".pytest_cache" / "tripmate-test.db")

from services.engine.cli import load  # noqa: E402

SAMPLES = ["gokarna", "hampi", "rishikesh", "pondicherry", "lonavala"]


@pytest.fixture(params=SAMPLES)
def sample(request):
    plan, world = load(str(ROOT / "data" / "samples" / f"{request.param}.json"))
    return request.param, plan, world


@pytest.fixture
def gokarna():
    return load(str(ROOT / "data" / "samples" / "gokarna.json"))
