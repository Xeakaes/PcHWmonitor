import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cli import load_or_create_token  # noqa: E402


def test_token_persists_across_calls(tmp_path):
    first = load_or_create_token(tmp_path)
    second = load_or_create_token(tmp_path)

    assert first == second
    assert (tmp_path / "token").read_text(encoding="utf-8").strip() == first


def test_token_file_mode_is_0600(tmp_path):
    load_or_create_token(tmp_path)

    mode = (tmp_path / "token").stat().st_mode & 0o777
    assert mode == 0o600


def test_explicit_token_argument_still_wins():
    import cli

    touched = []
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(cli, "load_or_create_token", lambda d: touched.append(d))

    captured = {}
    monkeypatch.setattr(cli, "build_app", lambda **kw: captured.update(kw) or object())
    monkeypatch.setattr(cli.asyncio, "run", lambda func, *a, **k: None)

    class _Manager:
        url = None
        last_error = None

        def stop(self):
            pass

    monkeypatch.setattr(cli, "TunnelManager", lambda **kw: _Manager())
    monkeypatch.setattr(sys, "argv", ["pchw", "--token", "explicit-secret-123"])

    try:
        cli.main()
    finally:
        monkeypatch.undo()

    assert touched == [], "load_or_create_token must not run when --token is given"
    assert captured.get("token") == "explicit-secret-123"
