import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from tunnel import named_tunnel_command  # noqa: E402

CLOUDFLARED = os.environ.get("REAL_CLOUDFLARED")


@pytest.mark.skipif(not CLOUDFLARED, reason="REAL_CLOUDFLARED not set")
def test_real_cloudflared_accepts_named_tunnel_command(tmp_path):
    """Contract: the corrected flag order must be accepted by real cloudflared.

    Without credentials the tunnel cannot start (returncode != 0), but the
    command must be recognized — no `flag provided but not defined` error.
    """
    config = tmp_path / "config.yml"
    config.write_text("ingress:\n  - service: http_status:404\n", encoding="utf-8")
    result = subprocess.run(
        named_tunnel_command(CLOUDFLARED, config, "pc"),
        capture_output=True,
        text=True,
        timeout=60,
    )
    output = result.stdout + result.stderr
    assert "flag provided but not defined" not in output
    assert result.returncode != 0  # command recognized; no credentials -> no tunnel
