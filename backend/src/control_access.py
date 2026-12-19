"""Local browser capability kept outside every execution workspace."""

import json
import os
import re
import secrets
from pathlib import Path

CONTROL_HEADER = "X-Learning-OS-Control"


def control_capability(data_dir: Path) -> str:
    path = data_dir / "control" / "browser-capability"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        value = path.read_text(encoding="ascii").strip()
    else:
        value = secrets.token_urlsafe(32)
        with os.fdopen(descriptor, "w", encoding="ascii") as output:
            output.write(value)
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", value):
        raise RuntimeError("The private browser capability is invalid; restore the local control file.")
    return value


def launch_document(data_dir: Path, port: int) -> Path:
    token = control_capability(data_dir)
    # Fragment never enters HTTP logs or Referer. Only the private launcher
    # exposes it; GET / must not bootstrap arbitrary sandbox clients.
    destination = f"http://127.0.0.1:{port}/#access={token}"
    path = data_dir / "control" / f"open-learning-os-{port}.html"
    path.write_text(
        '<!doctype html><meta charset="utf-8"><title>Learning OS</title>'
        + "<script>location.replace(" + json.dumps(destination) + ")</script>",
        encoding="utf-8",
    )
    return path.resolve()
