import pytest
import main as cli


def test_check_env_exits_when_key_missing(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(SystemExit) as exc:
        cli.check_env()
    assert exc.value.code == 1


def test_check_env_passes_when_key_set(monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-12345678")
    cli.check_env()
    out = capsys.readouterr().out
    assert "test-key" in out


def test_check_inputs_exits_when_files_missing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as exc:
        cli.check_inputs()
    assert exc.value.code == 1


def test_print_final_summary_noop_when_state_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    cli.print_final_summary()
    assert capsys.readouterr().out == ""
