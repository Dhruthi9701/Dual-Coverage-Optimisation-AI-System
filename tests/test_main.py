import pytest
import main as cli


def test_check_env_exits_when_key_missing(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(SystemExit) as exc:
        cli.check_env()
    assert exc.value.code == 1
