import json
import os

import pytest

from engineering.credentials import config_path, load_local_config, store_config


@pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI integration")
def test_encrypted_local_storage_and_explicit_environment_precedence(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    for name in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "SIM_MODEL", "SIM_JSON_MODE"):
        monkeypatch.delenv(name, raising=False)
    store_config("unit-test-only-placeholder", "https://example.invalid/v1", "test-model")
    saved = config_path().read_text(encoding="utf-8")
    assert "unit-test-only-placeholder" not in saved
    assert json.loads(saved)["api_key_dpapi"]
    load_local_config()
    assert os.environ["OPENAI_API_KEY"] == "unit-test-only-placeholder"
    assert os.environ["OPENAI_BASE_URL"] == "https://example.invalid/v1"
    assert os.environ["SIM_MODEL"] == "test-model"
    monkeypatch.setenv("OPENAI_API_KEY", "explicit-test-value")
    load_local_config()
    assert os.environ["OPENAI_API_KEY"] == "explicit-test-value"
