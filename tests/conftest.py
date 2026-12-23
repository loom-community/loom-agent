"""Kernel tests stay offline and hermetic: no ambient real-model endpoint."""

import pytest

_MODEL_ENV = ("LOOM_MODEL_BASE_URL", "LOOM_MODEL_API_KEY", "LOOM_MODEL", "OPENAI_API_KEY")


@pytest.fixture(autouse=True)
def offline_model_env(monkeypatch):
    for name in _MODEL_ENV:
        monkeypatch.delenv(name, raising=False)
